import hashlib
import json
from pathlib import Path

from alphalens_api.documents.service import DocumentService
from alphalens_api.main import create_app
from alphalens_api.settings import Settings
from alphalens_core.documents import (
    DocumentManifestCatalog,
    LocalDocumentObjectStore,
    build_source_object_key,
)
from fastapi.testclient import TestClient

DOCUMENT_ID = "document_api_fixture"


def test_document_metadata_reports_discovered_content_without_leaking_paths(
    tmp_path: Path,
) -> None:
    client, _payload = _create_client(tmp_path, store_content=False)

    metadata_response = client.get(f"/api/v1/documents/{DOCUMENT_ID}")
    content_response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/content")

    assert metadata_response.status_code == 200
    metadata = metadata_response.json()
    assert metadata["documentId"] == DOCUMENT_ID
    assert metadata["ingestionStatus"] == "DISCOVERED"
    assert metadata["contentAvailable"] is False
    assert metadata["contentLength"] is None
    assert metadata["sourceHash"].startswith("sha256:")
    assert metadata["contentUrl"] == f"/api/v1/documents/{DOCUMENT_ID}/content"
    assert str(tmp_path) not in metadata_response.text

    assert content_response.status_code == 409
    assert (
        content_response.json()["detail"]["code"]
        == "document_content_unavailable"
    )


def test_document_content_serves_full_and_single_byte_ranges(tmp_path: Path) -> None:
    client, payload = _create_client(tmp_path, store_content=True)

    full_response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/content")
    range_response = client.get(
        f"/api/v1/documents/{DOCUMENT_ID}/content",
        headers={"Range": "bytes=5-15"},
    )
    suffix_response = client.get(
        f"/api/v1/documents/{DOCUMENT_ID}/content",
        headers={"Range": "bytes=-7"},
    )

    assert full_response.status_code == 200
    assert full_response.content == payload
    assert full_response.headers["content-type"] == "application/pdf"
    assert full_response.headers["content-length"] == str(len(payload))
    assert full_response.headers["accept-ranges"] == "bytes"
    assert full_response.headers["cache-control"].endswith("immutable")
    assert full_response.headers["etag"].startswith('"sha256-')
    assert "apple-fixture.pdf" in full_response.headers["content-disposition"]

    assert range_response.status_code == 206
    assert range_response.content == payload[5:16]
    assert range_response.headers["content-range"] == (
        f"bytes 5-15/{len(payload)}"
    )
    assert range_response.headers["content-length"] == "11"

    assert suffix_response.status_code == 206
    assert suffix_response.content == payload[-7:]
    assert suffix_response.headers["content-range"] == (
        f"bytes {len(payload) - 7}-{len(payload) - 1}/{len(payload)}"
    )


def test_document_content_rejects_unknown_documents_and_invalid_ranges(
    tmp_path: Path,
) -> None:
    client, payload = _create_client(tmp_path, store_content=True)

    missing_response = client.get("/api/v1/documents/document_missing")
    multiple_response = client.get(
        f"/api/v1/documents/{DOCUMENT_ID}/content",
        headers={"Range": "bytes=0-1,4-5"},
    )
    unsatisfiable_response = client.get(
        f"/api/v1/documents/{DOCUMENT_ID}/content",
        headers={"Range": f"bytes={len(payload)}-"},
    )

    assert missing_response.status_code == 404
    assert missing_response.json()["detail"]["code"] == "document_not_found"

    assert multiple_response.status_code == 416
    assert multiple_response.json()["detail"]["code"] == (
        "document_range_multiple_not_supported"
    )
    assert multiple_response.headers["content-range"] == f"bytes */{len(payload)}"

    assert unsatisfiable_response.status_code == 416
    assert (
        unsatisfiable_response.json()["detail"]["code"]
        == "document_range_unsatisfiable"
    )


def _create_client(
    tmp_path: Path,
    *,
    store_content: bool,
) -> tuple[TestClient, bytes]:
    payload = b"%PDF-1.7\nAlphaLens API content fixture\n%%EOF\n"
    sha256 = hashlib.sha256(payload).hexdigest()
    manifest_directory = tmp_path / "manifests"
    manifest_directory.mkdir()
    (manifest_directory / "api-fixture.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "manifest_id": "api.fixture",
                "verified_at": "2026-07-31",
                "document": {
                    "document_id": DOCUMENT_ID,
                    "company_code": "AAPL",
                    "company_name": "Apple Inc.",
                    "title": "API Fixture Filing",
                    "document_type": "10-K",
                    "published_date": "2024-11-01",
                    "source": {
                        "name": "Apple Investor Relations",
                        "url": "https://example.com/apple-fixture.pdf",
                        "allowed_host": "example.com",
                        "media_type": "application/pdf",
                        "expected_sha256": sha256,
                        "expected_size_bytes": len(payload),
                        "file_name": "apple-fixture.pdf",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    object_store = LocalDocumentObjectStore(tmp_path / "objects")
    if store_content:
        source_path = tmp_path / "source.pdf"
        source_path.write_bytes(payload)
        object_store.put_file(
            object_key=build_source_object_key(DOCUMENT_ID, sha256),
            source_path=source_path,
            document_id=DOCUMENT_ID,
            sha256=sha256,
            size_bytes=len(payload),
            content_type="application/pdf",
        )

    settings = Settings(
        environment="test",
        manifest_directory=manifest_directory,
        local_object_store_root=tmp_path / "objects",
    )
    document_service = DocumentService(
        catalog=DocumentManifestCatalog(manifest_directory),
        object_store=object_store,
        api_prefix=settings.api_prefix,
    )
    return (
        TestClient(
            create_app(
                settings=settings,
                document_service=document_service,
            )
        ),
        payload,
    )
