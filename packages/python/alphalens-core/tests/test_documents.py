import hashlib
import json
from pathlib import Path

import pytest
from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    DocumentObjectIntegrityError,
    DocumentSource,
    LocalDocumentObjectStore,
    ManifestCatalogError,
    build_source_object_key,
)
from pydantic import ValidationError


def test_versioned_apple_manifest_has_verified_source_identity() -> None:
    repository_root = Path(__file__).resolve().parents[4]
    catalog = DocumentManifestCatalog(repository_root / "data" / "manifests")

    manifest = catalog.load_manifest("apple-2024-10k.fixture.json")

    assert manifest.document.document_id == "document_apple_2024_10k"
    assert manifest.document.source.allowed_host == "s2.q4cdn.com"
    assert (
        manifest.document.source.expected_sha256
        == "319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4"
    )
    assert manifest.document.source.expected_size_bytes == 963_934
    assert manifest.scope.source_pdf_committed_to_git is False


def test_manifest_catalog_rejects_paths_and_duplicate_document_ids(
    tmp_path: Path,
) -> None:
    catalog = DocumentManifestCatalog(tmp_path)

    with pytest.raises(ManifestCatalogError):
        catalog.load_manifest("../outside.json")

    payload = _manifest_payload()
    (tmp_path / "one.json").write_text(json.dumps(payload), encoding="utf-8")
    payload["manifest_id"] = "fixture.two"
    (tmp_path / "two.json").write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ManifestCatalogError, match="Duplicate document_id"):
        catalog.list_manifests()


def test_document_source_rejects_non_https_and_pathful_file_names() -> None:
    with pytest.raises(ValidationError, match="HTTPS"):
        DocumentSource(
            name="Example",
            url="http://example.com/report.pdf",
            allowed_host="example.com",
            expected_sha256="a" * 64,
            expected_size_bytes=10,
            file_name="report.pdf",
        )

    with pytest.raises(ValidationError, match="path-free"):
        DocumentSource(
            name="Example",
            url="https://example.com/report.pdf",
            allowed_host="example.com",
            expected_sha256="a" * 64,
            expected_size_bytes=10,
            file_name="../report.pdf",
        )


def test_local_object_store_writes_once_and_streams_ranges(tmp_path: Path) -> None:
    source_bytes = b"%PDF-1.7\nAlphaLens immutable fixture\n"
    source_path = tmp_path / "source.pdf"
    source_path.write_bytes(source_bytes)
    digest = hashlib.sha256(source_bytes).hexdigest()
    document_id = "document_fixture_pdf"
    object_key = build_source_object_key(document_id, digest)
    store = LocalDocumentObjectStore(tmp_path / "objects")

    first = store.put_file(
        object_key=object_key,
        source_path=source_path,
        document_id=document_id,
        sha256=digest,
        size_bytes=len(source_bytes),
        content_type="application/pdf",
    )
    second = store.put_file(
        object_key=object_key,
        source_path=source_path,
        document_id=document_id,
        sha256=digest,
        size_bytes=len(source_bytes),
        content_type="application/pdf",
    )

    assert first.created is True
    assert second.created is False
    assert first.stored_object.sha256 == digest
    assert b"".join(store.iter_bytes(object_key)) == source_bytes
    assert b"".join(store.iter_bytes(object_key, offset=5, length=7)) == source_bytes[5:12]


def test_local_object_store_rejects_unsafe_keys_and_detects_tampering(
    tmp_path: Path,
) -> None:
    store = LocalDocumentObjectStore(tmp_path / "objects")

    with pytest.raises(DocumentObjectIntegrityError, match="Unsafe"):
        store.stat("../outside.pdf")

    source_bytes = b"%PDF-1.7\ntrusted"
    source_path = tmp_path / "source.pdf"
    source_path.write_bytes(source_bytes)
    digest = hashlib.sha256(source_bytes).hexdigest()
    document_id = "document_tamper_fixture"
    object_key = build_source_object_key(document_id, digest)
    store.put_file(
        object_key=object_key,
        source_path=source_path,
        document_id=document_id,
        sha256=digest,
        size_bytes=len(source_bytes),
        content_type="application/pdf",
    )

    stored_path = store.root / Path(*object_key.split("/"))
    stored_path.write_bytes(b"%PDF-1.7\nchanged")

    with pytest.raises(DocumentObjectIntegrityError, match="do not match"):
        store.stat(object_key)


def _manifest_payload() -> dict[str, object]:
    return DocumentManifest(
        schema_version="1.0",
        manifest_id="fixture.one",
        verified_at="2026-07-31",
        document={
            "document_id": "document_fixture_pdf",
            "company_code": "TEST",
            "company_name": "Test Company",
            "title": "Fixture Filing",
            "document_type": "10-K",
            "published_date": "2026-01-01",
            "source": {
                "name": "Example",
                "url": "https://example.com/report.pdf",
                "allowed_host": "example.com",
                "expected_sha256": "a" * 64,
                "expected_size_bytes": 10,
                "file_name": "report.pdf",
            },
        },
    ).model_dump(mode="json")
