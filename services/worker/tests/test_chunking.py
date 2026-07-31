# ruff: noqa: RUF001
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from alphalens_core.chunks import (
    LocalChunkSetStore,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    load_chunk_config,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentIRStoreIntegrityError,
    DocumentManifestCatalog,
    DocumentManifestEntry,
    DocumentPreflight,
    DocumentSource,
    LocalDocumentIRStore,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    ParserQualityWeights,
    build_block_id,
    build_document_ir_object_key,
    canonical_document_ir_bytes,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)
from alphalens_worker.chunking import (
    ChunkBuildError,
    DocumentChunkingService,
    ParentChildChunkBuilder,
)

APPLE_DOCUMENT_ID = "document_apple_2024_10k"
APPLE_SOURCE_SHA256 = "319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4"
APPLE_DOCUMENT_IR_SHA256 = "27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d"
APPLE_QUOTE = (
    "the Company was authorized by the Board to purchase up to $110 billion "
    "of the Company’s common stock"
)


def test_parent_child_builder_is_deterministic_and_preserves_boundaries() -> None:
    config = _small_chunk_config()
    document_ir = _synthetic_document_ir()
    document = _manifest_entry(
        document_id=document_ir.document_id,
        source_sha256=document_ir.source_hash,
    )
    document_ir_payload = canonical_document_ir_bytes(document_ir)
    document_ir_hash = hashlib.sha256(document_ir_payload).hexdigest()
    builder = ParentChildChunkBuilder(config)

    first = builder.build(
        document_ir,
        document_ir_sha256=document_ir_hash,
        document=document,
    )
    second = builder.build(
        document_ir,
        document_ir_sha256=document_ir_hash,
        document=document,
    )

    assert canonical_chunk_set_bytes(first) == canonical_chunk_set_bytes(second)
    assert first.metrics.excluded_boilerplate_block_count == 3
    assert first.metrics.represented_source_character_ratio == 1
    assert first.metrics.recursive_split_count > 0
    assert first.metrics.forced_overlap_child_count > 0
    assert first.metrics.maximum_parent_units <= config.parent.maximum_units
    assert first.metrics.maximum_child_units <= config.child.maximum_units
    assert any(not child.forced_split for child in first.children)
    assert any(child.section_path == ("Parser supplied section",) for child in first.children)

    for child in first.children:
        assert all(
            span.page_index == child.page_index and span.page_number == child.page_number
            for span in child.source_spans
        )
        if any(span.overlap_from_previous for span in child.source_spans):
            assert child.forced_split is True

    child_ids_by_parent = {
        parent.parent_chunk_id: tuple(
            child.chunk_id
            for child in first.children
            if child.parent_chunk_id == parent.parent_chunk_id
        )
        for parent in first.parents
    }
    assert all(
        parent.child_chunk_ids == child_ids_by_parent[parent.parent_chunk_id]
        for parent in first.parents
    )


def test_chunking_service_stores_once_and_rejects_conflicting_ir(
    tmp_path: Path,
) -> None:
    document_ir = _synthetic_document_ir()
    manifest_directory = tmp_path / "manifests"
    manifest_name = _write_manifest(
        manifest_directory,
        document_id=document_ir.document_id,
        source_sha256=document_ir.source_hash,
    )
    parser_config = _parser_config()
    document_ir_store = LocalDocumentIRStore(tmp_path / "objects")
    document_ir_object_key = build_document_ir_object_key(
        document_ir.document_id,
        document_ir.source_hash,
        parser_config.fingerprint,
    )
    document_ir_store.put_bytes(
        object_key=document_ir_object_key,
        payload=canonical_document_ir_bytes(document_ir),
        document_id=document_ir.document_id,
        source_sha256=document_ir.source_hash,
        parser_fingerprint=parser_config.fingerprint,
    )
    chunk_set_store = LocalChunkSetStore(tmp_path / "objects")
    service = DocumentChunkingService(
        catalog=DocumentManifestCatalog(manifest_directory),
        document_ir_store=document_ir_store,
        chunk_set_store=chunk_set_store,
        parser_config=parser_config,
        chunk_config=_small_chunk_config(),
    )

    first = service.chunk(manifest_name)
    second = service.chunk(manifest_name)

    assert first.artifact_status == "STORED"
    assert second.artifact_status == "ALREADY_PRESENT"
    assert first.chunk_set_hash == second.chunk_set_hash
    assert first.object_key == second.object_key
    assert first.exact_model_tokens is False
    stored = parse_chunk_set_bytes(chunk_set_store.read_bytes(first.object_key))
    assert stored.metrics.represented_source_character_ratio == 1

    stored_ir_path = document_ir_store.root / Path(*document_ir_object_key.split("/"))
    stored_ir_path.write_bytes(b"{}\n")
    with pytest.raises(DocumentIRStoreIntegrityError):
        service.chunk(manifest_name)


def test_chunking_service_requires_canonical_document_ir(
    tmp_path: Path,
) -> None:
    document_ir = _synthetic_document_ir()
    manifest_directory = tmp_path / "manifests"
    manifest_name = _write_manifest(
        manifest_directory,
        document_id=document_ir.document_id,
        source_sha256=document_ir.source_hash,
    )
    service = DocumentChunkingService(
        catalog=DocumentManifestCatalog(manifest_directory),
        document_ir_store=LocalDocumentIRStore(tmp_path / "objects"),
        chunk_set_store=LocalChunkSetStore(tmp_path / "objects"),
        parser_config=_parser_config(),
        chunk_config=_small_chunk_config(),
    )

    with pytest.raises(ChunkBuildError) as raised:
        service.chunk(manifest_name)

    assert raised.value.code == "document_ir_unavailable"


def test_real_apple_chunk_regression_preserves_quote_and_footer_filter() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    document_ir_path = (
        repository_root
        / "data"
        / "raw"
        / "documents"
        / APPLE_DOCUMENT_ID
        / "derived"
        / "document-ir"
        / APPLE_SOURCE_SHA256
        / f"{_parser_config().fingerprint}.json"
    )
    if not document_ir_path.is_file():
        pytest.skip("ignored Apple DocumentIR is not available")

    document_ir = parse_document_ir_bytes(document_ir_path.read_bytes())
    manifest = DocumentManifestCatalog(repository_root / "data" / "manifests").load_manifest(
        "apple-2024-10k.fixture.json"
    )
    builder = ParentChildChunkBuilder(_chunk_config())

    first = builder.build(
        document_ir,
        document_ir_sha256=APPLE_DOCUMENT_IR_SHA256,
        document=manifest.document,
    )
    second = builder.build(
        document_ir,
        document_ir_sha256=APPLE_DOCUMENT_IR_SHA256,
        document=manifest.document,
    )

    payload = canonical_chunk_set_bytes(first)
    assert payload == canonical_chunk_set_bytes(second)
    assert first.metrics.source_text_block_count == 2139
    assert first.metrics.excluded_boilerplate_block_count == 57
    assert first.metrics.parent_count == 238
    assert first.metrics.child_count == 394
    assert first.metrics.maximum_child_units == 698
    assert first.metrics.maximum_contextualized_child_units == 751
    assert first.metrics.represented_source_character_ratio == 1
    assert first.exact_model_tokens is False

    comparable_quote = " ".join(APPLE_QUOTE.split())
    matches = [
        child for child in first.children if comparable_quote in " ".join(child.content.split())
    ]
    assert len(matches) == 1
    child = matches[0]
    assert child.page_index == 21
    assert child.page_number == 22
    assert "block_document_apple_2024_10k_p0022_b0027" in child.source_block_ids
    parent = next(item for item in first.parents if item.parent_chunk_id == child.parent_chunk_id)
    assert child.chunk_id in parent.child_chunk_ids
    assert child.context_prefix.startswith("公司：Apple Inc.\n文档：Apple Inc. 2024 Form 10-K\n")
    assert (
        chunk_set_sha256(payload)
        == "bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c"
    )


def _small_chunk_config():
    config = _chunk_config()
    return config.model_copy(
        update={
            "child": config.child.model_copy(
                update={
                    "minimum_units": 8,
                    "target_units": 14,
                    "maximum_units": 18,
                    "forced_split_overlap_units": 4,
                }
            ),
            "parent": config.parent.model_copy(
                update={
                    "minimum_units": 20,
                    "target_units": 36,
                    "maximum_units": 48,
                }
            ),
            "structure": config.structure.model_copy(update={"following_text_minimum_units": 5}),
        }
    )


def _chunk_config():
    repository_root = Path(__file__).resolve().parents[3]
    return load_chunk_config(repository_root / "configs" / "chunking" / "parent-child-v1.json")


def _parser_config():
    repository_root = Path(__file__).resolve().parents[3]
    return load_pdf_parser_config(repository_root / "configs" / "parser" / "pymupdf-v1.json")


def _synthetic_document_ir() -> DocumentIR:
    document_id = "document_chunking_fixture"
    source_sha256 = "c" * 64
    parser_config = _parser_config()
    page_blocks = (
        (
            ("PART I", (), 0.08, 0.11),
            ("Item 1. Business", (), 0.12, 0.15),
            ("Company Background", (), 0.18, 0.21),
            (_long_text("alpha", 28), (), 0.24, 0.72),
            ("AlphaLens | 2024 Form 10-K | 1", (), 0.96, 0.98),
        ),
        (
            ("Operations", (), 0.08, 0.11),
            (_long_text("beta", 36), (), 0.14, 0.78),
            ("AlphaLens | 2024 Form 10-K | 2", (), 0.96, 0.98),
        ),
        (
            (
                "Parser supplied heading",
                ("Parser supplied section",),
                0.08,
                0.11,
            ),
            (_long_text("gamma", 24), (), 0.14, 0.78),
            ("AlphaLens | 2024 Form 10-K | 3", (), 0.96, 0.98),
        ),
    )
    pages: list[PageIR] = []
    text_character_count = 0
    text_block_count = 0
    for page_index, raw_blocks in enumerate(page_blocks):
        blocks: list[BlockIR] = []
        page_character_count = 0
        for source_block_number, (
            text,
            section_path,
            y0,
            y1,
        ) in enumerate(raw_blocks):
            page_character_count += sum(not character.isspace() for character in text)
            blocks.append(
                BlockIR(
                    block_id=build_block_id(
                        document_id=document_id,
                        page_index=page_index,
                        source_block_number=source_block_number,
                    ),
                    block_type="text",
                    text=text,
                    section_path=section_path,
                    bbox=NormalizedRect(x0=0.08, y0=y0, x1=0.92, y1=y1),
                    reading_order=source_block_number,
                    source_block_number=source_block_number,
                )
            )
        text_character_count += page_character_count
        text_block_count += len(blocks)
        pages.append(
            PageIR(
                page_index=page_index,
                page_number=page_index + 1,
                page_label=None,
                width=612,
                height=792,
                source_rotation=0,
                blocks=tuple(blocks),
                quality=PageQuality(
                    extraction_succeeded=True,
                    failure_code=None,
                    text_character_count=page_character_count,
                    text_block_count=len(blocks),
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=False,
                ),
            )
        )

    weights = ParserQualityWeights(
        page_success=0.5,
        text_coverage=0.3,
        bbox_validity=0.2,
    )
    return DocumentIR(
        schema_version="1.0",
        document_id=document_id,
        source_hash=source_sha256,
        parser_name=parser_config.parser_name,
        parser_version=parser_config.parser_version,
        parser_config_version=parser_config.config_version,
        parser_fingerprint=parser_config.fingerprint,
        coordinate_system="normalized_top_left",
        parse_status="PARSED",
        preflight=DocumentPreflight(
            page_count=len(pages),
            needs_password=False,
            pdf_page_label_rule_count=0,
            has_pdf_page_labels=False,
        ),
        pages=tuple(pages),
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
            total_text_characters=text_character_count,
            text_block_count=text_block_count,
            image_block_count=0,
            invalid_bbox_count=0,
            unsupported_block_count=0,
        ),
    )


def _long_text(prefix: str, count: int) -> str:
    return " ".join(f"{prefix} evidence sentence {index}." for index in range(count))


def _manifest_entry(
    *,
    document_id: str,
    source_sha256: str,
) -> DocumentManifestEntry:
    return DocumentManifestEntry(
        document_id=document_id,
        company_code="TEST",
        company_name="Test Company",
        title="Chunking Fixture",
        document_type="10-K",
        event_type=None,
        published_date=date(2026, 1, 1),
        report_period="2025-FY",
        event_date=None,
        source=DocumentSource(
            name="Local Fixture",
            url="https://example.com/chunking-fixture.pdf",
            allowed_host="example.com",
            media_type="application/pdf",
            expected_sha256=source_sha256,
            expected_size_bytes=128,
            file_name="chunking-fixture.pdf",
        ),
    )


def _write_manifest(
    directory: Path,
    *,
    document_id: str,
    source_sha256: str,
) -> str:
    directory.mkdir()
    manifest_name = "chunking-fixture.json"
    entry = _manifest_entry(
        document_id=document_id,
        source_sha256=source_sha256,
    )
    (directory / manifest_name).write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "chunking.fixture",
                "verified_at": "2026-07-31",
                "document": entry.model_dump(mode="json"),
            }
        ),
        encoding="utf-8",
    )
    return manifest_name
