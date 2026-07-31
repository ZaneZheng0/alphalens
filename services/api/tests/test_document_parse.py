import hashlib
import json
from pathlib import Path

from alphalens_api.documents.parsing import DocumentParseService
from alphalens_api.documents.service import DocumentService
from alphalens_api.main import create_app
from alphalens_api.settings import Settings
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
    load_pdf_parser_config,
)
from fastapi.testclient import TestClient

DOCUMENT_ID = "document_parse_api_fixture"


def test_parse_api_reports_not_started_before_artifact_exists(
    tmp_path: Path,
) -> None:
    client, _ir_store, _object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=False,
    )

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/parse")

    assert response.status_code == 200
    detail = response.json()
    assert detail["documentId"] == DOCUMENT_ID
    assert detail["sourceAvailable"] is True
    assert detail["artifactAvailable"] is False
    assert detail["status"] == "NOT_STARTED"
    assert detail["parser"]["name"] == "PyMuPDF"
    assert detail["parser"]["version"] == "1.28.0"
    assert detail["pageCount"] is None
    assert detail["semanticAccuracyEvaluated"] is False


def test_parse_api_projects_compact_verified_document_ir(tmp_path: Path) -> None:
    client, _ir_store, _object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=True,
    )

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/parse")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "PARSED"
    assert detail["artifactAvailable"] is True
    assert detail["coordinateSystem"] == "normalized_top_left"
    assert detail["pageCount"] == 1
    assert detail["textBlockCount"] == 1
    assert detail["imageBlockCount"] == 0
    assert detail["parseQuality"] == 1
    assert detail["documentIrHash"].startswith("sha256:")


def test_parse_api_returns_structured_integrity_error_for_tampering(
    tmp_path: Path,
) -> None:
    client, ir_store, object_key = _create_client(
        tmp_path,
        store_source=True,
        store_parse=True,
    )
    stored_path = ir_store.root / Path(*object_key.split("/"))
    stored_path.write_bytes(b"{}\n")

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/parse")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "document_parse_integrity_error"
    )


def test_parse_api_rejects_unknown_document() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    settings = Settings(
        environment="test",
        manifest_directory=repository_root / "data" / "manifests",
        parser_config_path=(
            repository_root / "configs" / "parser" / "pymupdf-v1.json"
        ),
    )
    client = TestClient(create_app(settings=settings))

    response = client.get("/api/v1/documents/document_missing/parse")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "document_not_found"


def _create_client(
    tmp_path: Path,
    *,
    store_source: bool,
    store_parse: bool,
) -> tuple[TestClient, LocalDocumentIRStore, str]:
    repository_root = Path(__file__).resolve().parents[3]
    parser_config_path = (
        repository_root / "configs" / "parser" / "pymupdf-v1.json"
    )
    parser_config = load_pdf_parser_config(parser_config_path)
    source_payload = b"%PDF-1.7\nAlphaLens parse API fixture\n%%EOF\n"
    source_sha256 = hashlib.sha256(source_payload).hexdigest()
    manifest_directory = tmp_path / "manifests"
    manifest_directory.mkdir()
    (manifest_directory / "parse-api.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "parse.api.fixture",
                "verified_at": "2026-07-31",
                "document": {
                    "document_id": DOCUMENT_ID,
                    "company_code": "TEST",
                    "company_name": "Test Company",
                    "title": "Parse API Fixture",
                    "document_type": "10-K",
                    "published_date": "2026-01-01",
                    "source": {
                        "name": "Local Fixture",
                        "url": "https://example.com/parse-api.pdf",
                        "allowed_host": "example.com",
                        "media_type": "application/pdf",
                        "expected_sha256": source_sha256,
                        "expected_size_bytes": len(source_payload),
                        "file_name": "parse-api.pdf",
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

    ir_store = LocalDocumentIRStore(object_root)
    object_key = build_document_ir_object_key(
        DOCUMENT_ID,
        source_sha256,
        parser_config.fingerprint,
    )
    if store_parse:
        document_ir = _document_ir(
            source_sha256=source_sha256,
            parser_fingerprint=parser_config.fingerprint,
        )
        ir_store.put_bytes(
            object_key=object_key,
            payload=canonical_document_ir_bytes(document_ir),
            document_id=DOCUMENT_ID,
            source_sha256=source_sha256,
            parser_fingerprint=parser_config.fingerprint,
        )

    settings = Settings(
        environment="test",
        manifest_directory=manifest_directory,
        parser_config_path=parser_config_path,
        local_object_store_root=object_root,
    )
    document_service = DocumentService(
        catalog=DocumentManifestCatalog(manifest_directory),
        object_store=source_store,
        api_prefix=settings.api_prefix,
    )
    parse_service = DocumentParseService(
        document_service=document_service,
        document_ir_store=ir_store,
        parser_config=parser_config,
    )
    client = TestClient(
        create_app(
            settings=settings,
            document_service=document_service,
            document_parse_service=parse_service,
        )
    )
    return client, ir_store, object_key


def _document_ir(
    *,
    source_sha256: str,
    parser_fingerprint: str,
) -> DocumentIR:
    text = "AlphaLens compact parse API block"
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
                        section_path=(),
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
