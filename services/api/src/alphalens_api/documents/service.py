"""Manifest-backed document lookup and byte-range content resolution."""

from collections.abc import Iterator
from dataclasses import dataclass

from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    DocumentObjectStore,
    ManifestNotFoundError,
    StoredDocumentObject,
    build_source_object_key,
)

from alphalens_api.documents.schemas import DocumentDetail


class DocumentNotFoundError(LookupError):
    """Raised when a server-owned document ID is not in the catalog."""


class DocumentContentUnavailableError(LookupError):
    """Raised when metadata exists but the immutable object has not been acquired."""


class DocumentRangeError(ValueError):
    """Raised when a requested byte range cannot be served."""

    def __init__(self, code: str, message: str, *, total_size: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.total_size = total_size


@dataclass(frozen=True)
class DocumentContentStream:
    """Resolved response metadata and lazy object byte iterator."""

    status_code: int
    body: Iterator[bytes]
    content_length: int
    total_size: int
    range_start: int
    range_end: int
    source_hash: str
    file_name: str


class DocumentService:
    """Expose manifest identity without leaking URLs, keys, or local paths."""

    def __init__(
        self,
        *,
        catalog: DocumentManifestCatalog,
        object_store: DocumentObjectStore,
        api_prefix: str,
    ) -> None:
        self._catalog = catalog
        self._object_store = object_store
        self._api_prefix = api_prefix.rstrip("/")

    @property
    def catalog(self) -> DocumentManifestCatalog:
        return self._catalog

    def get_manifest(self, document_id: str) -> DocumentManifest:
        try:
            return self._catalog.get_by_document_id(document_id)
        except ManifestNotFoundError as error:
            raise DocumentNotFoundError(
                f"Document {document_id!r} is not available."
            ) from error

    def get_document(self, document_id: str) -> DocumentDetail:
        """Return provenance and derive runtime availability from object storage."""

        manifest = self.get_manifest(document_id)
        stored = self._stat_expected_object(manifest)
        document = manifest.document
        source = document.source
        source_hash = f"sha256:{source.expected_sha256}"

        return DocumentDetail(
            manifest_id=manifest.manifest_id,
            manifest_verified_at=manifest.verified_at,
            document_id=document.document_id,
            company_code=document.company_code,
            company_name=document.company_name,
            title=document.title,
            document_type=document.document_type,
            event_type=document.event_type,
            published_date=document.published_date,
            report_period=document.report_period,
            event_date=document.event_date,
            source_name=source.name,
            source_url=source.url,
            source_hash=source_hash,
            ingestion_status="VALIDATED" if stored is not None else "DISCOVERED",
            content_available=stored is not None,
            content_type="application/pdf",
            content_length=stored.size_bytes if stored is not None else None,
            ingested_at=stored.stored_at if stored is not None else None,
            content_url=f"{self._api_prefix}/documents/{document.document_id}/content",
            file_name=source.file_name,
        )

    def open_content(
        self,
        document_id: str,
        range_header: str | None,
    ) -> DocumentContentStream:
        """Resolve one full or single-range immutable PDF response."""

        manifest = self.get_manifest(document_id)
        stored = self._stat_expected_object(manifest)
        if stored is None:
            raise DocumentContentUnavailableError(
                f"Document {document_id!r} has not been acquired."
            )

        requested_range = _parse_single_byte_range(
            range_header,
            total_size=stored.size_bytes,
        )
        if requested_range is None:
            start = 0
            end = stored.size_bytes - 1
            status_code = 200
        else:
            start, end = requested_range
            status_code = 206
        content_length = end - start + 1

        return DocumentContentStream(
            status_code=status_code,
            body=self._object_store.iter_bytes(
                stored.object_key,
                offset=start,
                length=content_length,
            ),
            content_length=content_length,
            total_size=stored.size_bytes,
            range_start=start,
            range_end=end,
            source_hash=stored.sha256,
            file_name=manifest.document.source.file_name,
        )

    def _stat_expected_object(
        self,
        manifest: DocumentManifest,
    ) -> StoredDocumentObject | None:
        document = manifest.document
        source = document.source
        object_key = build_source_object_key(
            document.document_id,
            source.expected_sha256,
        )
        stored = self._object_store.stat(object_key)
        if stored is None:
            return None
        if (
            stored.document_id != document.document_id
            or stored.sha256 != source.expected_sha256
            or stored.size_bytes != source.expected_size_bytes
            or stored.content_type != source.media_type
        ):
            raise RuntimeError(
                "Stored object conflicts with the versioned document manifest."
            )
        return stored


def _parse_single_byte_range(
    range_header: str | None,
    *,
    total_size: int,
) -> tuple[int, int] | None:
    if range_header is None:
        return None

    value = range_header.strip()
    if not value.lower().startswith("bytes="):
        raise DocumentRangeError(
            "document_range_unit_invalid",
            "Only byte ranges are supported.",
            total_size=total_size,
        )

    specification = value[6:].strip()
    if not specification or "," in specification:
        raise DocumentRangeError(
            "document_range_multiple_not_supported",
            "Exactly one byte range is supported.",
            total_size=total_size,
        )
    if specification.count("-") != 1:
        raise DocumentRangeError(
            "document_range_invalid",
            "The byte range is malformed.",
            total_size=total_size,
        )

    start_raw, end_raw = specification.split("-", maxsplit=1)
    if not start_raw:
        suffix_length = _parse_non_negative_integer(
            end_raw,
            total_size=total_size,
        )
        if suffix_length == 0:
            raise DocumentRangeError(
                "document_range_unsatisfiable",
                "A suffix byte range must request at least one byte.",
                total_size=total_size,
            )
        length = min(suffix_length, total_size)
        return total_size - length, total_size - 1

    start = _parse_non_negative_integer(start_raw, total_size=total_size)
    if start >= total_size:
        raise DocumentRangeError(
            "document_range_unsatisfiable",
            "The byte range starts beyond the document length.",
            total_size=total_size,
        )

    if not end_raw:
        return start, total_size - 1

    end = _parse_non_negative_integer(end_raw, total_size=total_size)
    if end < start:
        raise DocumentRangeError(
            "document_range_invalid",
            "The byte range end precedes its start.",
            total_size=total_size,
        )
    return start, min(end, total_size - 1)


def _parse_non_negative_integer(value: str, *, total_size: int) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise DocumentRangeError(
            "document_range_invalid",
            "The byte range contains a non-integer value.",
            total_size=total_size,
        ) from error
    if parsed < 0:
        raise DocumentRangeError(
            "document_range_invalid",
            "Byte range values must be non-negative.",
            total_size=total_size,
        )
    return parsed
