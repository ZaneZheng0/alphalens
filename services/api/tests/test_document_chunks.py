# ruff: noqa: RUF001
import hashlib
import json
from pathlib import Path

from alphalens_api.documents.chunking import DocumentChunkService
from alphalens_api.documents.parsing import DocumentParseService
from alphalens_api.documents.service import DocumentService
from alphalens_api.main import create_app
from alphalens_api.settings import Settings
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    LocalChunkSetStore,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_chunk_set_object_key,
    build_parent_chunk_id,
    canonical_chunk_set_bytes,
    load_chunk_config,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentManifestCatalog,
    DocumentPreflight,
    LocalDocumentIRStore,
    LocalDocumentObjectStore,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    ParserQualityWeights,
    build_block_id,
    build_document_ir_object_key,
    build_source_object_key,
    canonical_document_ir_bytes,
    document_ir_sha256,
    load_pdf_parser_config,
)
from fastapi.testclient import TestClient

DOCUMENT_ID = "document_chunk_api_fixture"


def test_chunk_api_reports_parse_and_chunk_availability_separately(
    tmp_path: Path,
) -> None:
    client, _chunk_store, _object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=True,
        store_chunks=False,
    )

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/chunks")

    assert response.status_code == 200
    detail = response.json()
    assert detail["documentId"] == DOCUMENT_ID
    assert detail["sourceAvailable"] is True
    assert detail["parseAvailable"] is True
    assert detail["artifactAvailable"] is False
    assert detail["status"] == "NOT_STARTED"
    assert detail["documentIrHash"].startswith("sha256:")
    assert detail["chunking"]["configVersion"] == "parent-child-v1"
    assert detail["chunking"]["exactModelTokens"] is False
    assert detail["parentCount"] is None


def test_chunk_api_projects_compact_verified_chunk_set(tmp_path: Path) -> None:
    client, _chunk_store, _object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=True,
        store_chunks=True,
    )

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/chunks")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "CHUNKED"
    assert detail["artifactAvailable"] is True
    assert detail["parentCount"] == 1
    assert detail["childCount"] == 1
    assert detail["maximumChildUnits"] > 0
    assert detail["representedSourceCharacterRatio"] == 1
    assert detail["chunkSetHash"].startswith("sha256:")
    assert "objectKey" not in detail


def test_chunk_api_returns_structured_integrity_error_for_tampering(
    tmp_path: Path,
) -> None:
    client, chunk_store, object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=True,
        store_chunks=True,
    )
    stored_path = chunk_store.root / Path(*object_key.split("/"))
    stored_path.write_bytes(b"{}\n")

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/chunks")

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "document_chunk_integrity_error"


def test_chunk_api_rejects_unknown_document() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    settings = Settings(
        environment="test",
        manifest_directory=repository_root / "data" / "manifests",
        parser_config_path=(repository_root / "configs" / "parser" / "pymupdf-v1.json"),
        chunk_config_path=(repository_root / "configs" / "chunking" / "parent-child-v1.json"),
    )
    client = TestClient(create_app(settings=settings))

    response = client.get("/api/v1/documents/document_missing/chunks")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "document_not_found"


def _create_client(
    tmp_path: Path,
    *,
    store_source: bool,
    store_parse: bool,
    store_chunks: bool,
) -> tuple[TestClient, LocalChunkSetStore, str]:
    repository_root = Path(__file__).resolve().parents[3]
    parser_config_path = repository_root / "configs" / "parser" / "pymupdf-v1.json"
    chunk_config_path = repository_root / "configs" / "chunking" / "parent-child-v1.json"
    parser_config = load_pdf_parser_config(parser_config_path)
    chunk_config = load_chunk_config(chunk_config_path)
    source_payload = b"%PDF-1.7\nAlphaLens chunk API fixture\n%%EOF\n"
    source_sha256 = hashlib.sha256(source_payload).hexdigest()
    manifest_directory = tmp_path / "manifests"
    manifest_directory.mkdir()
    (manifest_directory / "chunk-api.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "chunk.api.fixture",
                "verified_at": "2026-07-31",
                "document": {
                    "document_id": DOCUMENT_ID,
                    "company_code": "TEST",
                    "company_name": "Test Company",
                    "title": "Chunk API Fixture",
                    "document_type": "10-K",
                    "published_date": "2026-01-01",
                    "source": {
                        "name": "Local Fixture",
                        "url": "https://example.com/chunk-api.pdf",
                        "allowed_host": "example.com",
                        "media_type": "application/pdf",
                        "expected_sha256": source_sha256,
                        "expected_size_bytes": len(source_payload),
                        "file_name": "chunk-api.pdf",
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    object_root = tmp_path / "objects"
    source_store = LocalDocumentObjectStore(object_root)
    if store_source:
        source_path = tmp_path / "source.pdf"
        source_path.write_bytes(source_payload)
        source_store.put_file(
            object_key=build_source_object_key(DOCUMENT_ID, source_sha256),
            source_path=source_path,
            document_id=DOCUMENT_ID,
            sha256=source_sha256,
            size_bytes=len(source_payload),
            content_type="application/pdf",
        )

    document_ir_store = LocalDocumentIRStore(object_root)
    document_ir = _document_ir(
        source_sha256=source_sha256,
        parser_fingerprint=parser_config.fingerprint,
    )
    document_ir_payload = canonical_document_ir_bytes(document_ir)
    document_ir_hash = document_ir_sha256(document_ir_payload)
    document_ir_object_key = build_document_ir_object_key(
        DOCUMENT_ID,
        source_sha256,
        parser_config.fingerprint,
    )
    if store_parse:
        document_ir_store.put_bytes(
            object_key=document_ir_object_key,
            payload=document_ir_payload,
            document_id=DOCUMENT_ID,
            source_sha256=source_sha256,
            parser_fingerprint=parser_config.fingerprint,
        )

    chunk_store = LocalChunkSetStore(object_root)
    chunk_object_key = build_chunk_set_object_key(
        DOCUMENT_ID,
        document_ir_hash,
        chunk_config.fingerprint,
    )
    if store_chunks:
        chunk_store.put_bytes(
            object_key=chunk_object_key,
            payload=canonical_chunk_set_bytes(
                _chunk_set(
                    source_sha256=source_sha256,
                    document_ir_hash=document_ir_hash,
                )
            ),
            document_id=DOCUMENT_ID,
            document_ir_sha256=document_ir_hash,
            chunk_config_fingerprint=chunk_config.fingerprint,
        )

    settings = Settings(
        environment="test",
        manifest_directory=manifest_directory,
        parser_config_path=parser_config_path,
        chunk_config_path=chunk_config_path,
        local_object_store_root=object_root,
    )
    document_service = DocumentService(
        catalog=DocumentManifestCatalog(manifest_directory),
        object_store=source_store,
        api_prefix=settings.api_prefix,
    )
    parse_service = DocumentParseService(
        document_service=document_service,
        document_ir_store=document_ir_store,
        parser_config=parser_config,
    )
    chunk_service = DocumentChunkService(
        document_service=document_service,
        document_ir_store=document_ir_store,
        chunk_set_store=chunk_store,
        parser_config=parser_config,
        chunk_config=chunk_config,
    )
    client = TestClient(
        create_app(
            settings=settings,
            document_service=document_service,
            document_parse_service=parse_service,
            document_chunk_service=chunk_service,
        )
    )
    return client, chunk_store, chunk_object_key


def _document_ir(
    *,
    source_sha256: str,
    parser_fingerprint: str,
) -> DocumentIR:
    text = "AlphaLens compact chunk API block"
    weights = ParserQualityWeights(
        page_success=0.5,
        text_coverage=0.3,
        bbox_validity=0.2,
    )
    return DocumentIR(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=source_sha256,
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint=parser_fingerprint,
        coordinate_system="normalized_top_left",
        parse_status="PARSED",
        preflight=DocumentPreflight(
            page_count=1,
            needs_password=False,
            pdf_page_label_rule_count=0,
            has_pdf_page_labels=False,
        ),
        pages=(
            PageIR(
                page_index=0,
                page_number=1,
                page_label=None,
                width=612,
                height=792,
                source_rotation=0,
                blocks=(
                    BlockIR(
                        block_id=build_block_id(
                            document_id=DOCUMENT_ID,
                            page_index=0,
                            source_block_number=0,
                        ),
                        block_type="text",
                        text=text,
                        section_path=("Fixture",),
                        bbox=NormalizedRect(
                            x0=0.1,
                            y0=0.1,
                            x1=0.9,
                            y1=0.2,
                        ),
                        reading_order=0,
                        source_block_number=0,
                    ),
                ),
                quality=PageQuality(
                    extraction_succeeded=True,
                    failure_code=None,
                    text_character_count=len(text.replace(" ", "")),
                    text_block_count=1,
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=False,
                ),
            ),
        ),
        artifacts=(),
        parse_quality=1,
        quality_weights=weights,
        quality_metrics=ParseQualityMetrics(
            semantic_accuracy_evaluated=False,
            page_success_ratio=1,
            text_coverage_ratio=1,
            bbox_validity_ratio=1,
            failed_page_count=0,
            low_text_page_count=0,
            total_text_characters=len(text.replace(" ", "")),
            text_block_count=1,
            image_block_count=0,
            invalid_bbox_count=0,
            unsupported_block_count=0,
        ),
    )


def _chunk_set(
    *,
    source_sha256: str,
    document_ir_hash: str,
) -> ChunkSet:
    repository_root = Path(__file__).resolve().parents[3]
    config = load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")
    content = "AlphaLens compact chunk API block"
    span = ChunkSourceSpan(
        block_id=build_block_id(
            document_id=DOCUMENT_ID,
            page_index=0,
            source_block_number=0,
        ),
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(content),
        bbox=NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2),
        overlap_from_previous=False,
    )
    content_hash = text_sha256(content)
    source_identity = source_spans_identity((span,))
    parent_id = build_parent_chunk_id(
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    child_id = build_child_chunk_id(
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    prefix = (
        "公司：Test Company\n文档：Chunk API Fixture\n发布日期：2026-01-01\n章节：Fixture\n内容："
    )
    tokenizer = UnicodeBudgetTokenizer(config.tokenizer)
    content_units = tokenizer.count(content)
    contextualized_units = tokenizer.count(f"{prefix}\n{content}")
    child = ChildChunk(
        chunk_id=child_id,
        ordinal=0,
        parent_chunk_id=parent_id,
        section_path=("Fixture",),
        page_index=0,
        page_number=1,
        content_type="paragraph",
        content=content,
        content_hash=content_hash,
        context_prefix=prefix,
        context_prefix_version=config.contextual_prefix.version,
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=content_units,
        contextualized_token_count=contextualized_units,
        token_count_exact=False,
        primary_block_id=span.block_id,
        source_block_ids=(span.block_id,),
        source_spans=(span,),
        rects=(span.bbox,),
        forced_split=False,
    )
    parent = ParentChunk(
        parent_chunk_id=parent_id,
        ordinal=0,
        section_path=("Fixture",),
        content_type="section",
        content=content,
        content_hash=content_hash,
        token_count=content_units,
        token_count_exact=False,
        page_start=1,
        page_end=1,
        source_spans=(span,),
        child_chunk_ids=(child_id,),
    )
    non_whitespace = len(content.replace(" ", ""))
    return ChunkSet(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=source_sha256,
        document_ir_hash=document_ir_hash,
        chunk_config_version=config.config_version,
        chunk_config_fingerprint=config.fingerprint,
        strategy=config.strategy,
        tokenizer_name=config.tokenizer.name,
        tokenizer_version=config.tokenizer.version,
        exact_model_tokens=False,
        context_prefix_version=config.contextual_prefix.version,
        excluded_boilerplate_block_ids=(),
        parents=(parent,),
        children=(child,),
        metrics=ChunkSetMetrics(
            source_text_block_count=1,
            included_text_block_count=1,
            excluded_boilerplate_block_count=0,
            ignored_image_block_count=0,
            parent_count=1,
            child_count=1,
            recursive_split_count=0,
            forced_overlap_child_count=0,
            undersized_child_count=1,
            minimum_parent_units=content_units,
            average_parent_units=content_units,
            maximum_parent_units=content_units,
            minimum_child_units=content_units,
            average_child_units=content_units,
            maximum_child_units=content_units,
            maximum_contextualized_child_units=contextualized_units,
            source_non_whitespace_characters=non_whitespace,
            represented_non_whitespace_characters=non_whitespace,
            represented_source_character_ratio=1,
            exact_model_tokens=False,
        ),
    )
