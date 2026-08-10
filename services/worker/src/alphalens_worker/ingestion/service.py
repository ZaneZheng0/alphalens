"""Orchestrate idempotent manifest-to-object document acquisition."""

from pathlib import Path
from typing import Literal

from alphalens_core.documents import (
    DocumentManifestCatalog,
    DocumentObjectIntegrityError,
    DocumentObjectStore,
    StoredDocumentObject,
    build_source_object_key,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.ingestion.source import ControlledDocumentDownloader


class DocumentIngestionResult(BaseModel):
    """Machine-readable result printed by the ingestion CLI."""

    model_config = ConfigDict(frozen=True)

    status: Literal["STORED", "ALREADY_PRESENT"]
    manifest_id: str
    document_id: str
    object_key: str
    source_hash: str
    size_bytes: int
    content_type: str


class DocumentIngestionService:
    """Acquire one configured manifest and preserve an immutable source object."""

    def __init__(
        self,
        *,
        catalog: DocumentManifestCatalog,
        object_store: DocumentObjectStore,
        downloader: ControlledDocumentDownloader,
        staging_directory: Path,
    ) -> None:
        self._catalog = catalog
        self._object_store = object_store
        self._downloader = downloader
        self._staging_directory = staging_directory

    def acquire(self, manifest_file_name: str) -> DocumentIngestionResult:
        """Download only when the expected immutable object is not already present."""

        manifest = self._catalog.load_manifest(manifest_file_name)
        document = manifest.document
        source = document.source
        object_key = build_source_object_key(
            document.document_id,
            source.expected_sha256,
        )
        self._object_store.ensure_ready()

        existing = self._object_store.stat(object_key)
        if existing is not None:
            self._validate_expected_object(existing, manifest_file_name)
            return self._build_result(
                status="ALREADY_PRESENT",
                manifest_id=manifest.manifest_id,
                stored=existing,
            )

        downloaded = self._downloader.download(
            source,
            staging_directory=self._staging_directory,
        )
        try:
            write_result = self._object_store.put_file(
                object_key=object_key,
                source_path=downloaded.path,
                document_id=document.document_id,
                sha256=downloaded.sha256,
                size_bytes=downloaded.size_bytes,
                content_type=downloaded.content_type,
            )
        finally:
            downloaded.path.unlink(missing_ok=True)

        status: Literal["STORED", "ALREADY_PRESENT"] = (
            "STORED" if write_result.created else "ALREADY_PRESENT"
        )
        return self._build_result(
            status=status,
            manifest_id=manifest.manifest_id,
            stored=write_result.stored_object,
        )

    def _validate_expected_object(
        self,
        stored: StoredDocumentObject,
        manifest_file_name: str,
    ) -> None:
        manifest = self._catalog.load_manifest(manifest_file_name)
        expected = manifest.document.source
        if (
            stored.document_id != manifest.document.document_id
            or stored.sha256 != expected.expected_sha256
            or stored.size_bytes != expected.expected_size_bytes
            or stored.content_type != expected.media_type
        ):
            raise DocumentObjectIntegrityError(
                "Stored object conflicts with the versioned document manifest."
            )

    @staticmethod
    def _build_result(
        *,
        status: Literal["STORED", "ALREADY_PRESENT"],
        manifest_id: str,
        stored: StoredDocumentObject,
    ) -> DocumentIngestionResult:
        return DocumentIngestionResult(
            status=status,
            manifest_id=manifest_id,
            document_id=stored.document_id,
            object_key=stored.object_key,
            source_hash=f"sha256:{stored.sha256}",
            size_bytes=stored.size_bytes,
            content_type=stored.content_type,
        )
