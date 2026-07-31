"""Orchestrate source verification, deterministic parsing, and IR persistence."""

import hashlib
import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from alphalens_core.documents import (
    DocumentIR,
    DocumentIRStore,
    DocumentManifestCatalog,
    DocumentObjectIntegrityError,
    DocumentObjectStore,
    StoredDocumentObject,
    build_document_ir_object_key,
    build_source_object_key,
    canonical_document_ir_bytes,
    document_ir_sha256,
    parse_document_ir_bytes,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.parsing.parser import (
    PdfParsingError,
    PyMuPDFDocumentParser,
)

SOURCE_STREAM_CHUNK_SIZE = 1024 * 1024


class DocumentParseResult(BaseModel):
    """Machine-readable result printed by the explicit parsing CLI."""

    model_config = ConfigDict(frozen=True)

    artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    manifest_id: str
    document_id: str
    source_hash: str
    parser_name: str
    parser_version: str
    parser_config_version: str
    parser_fingerprint: str
    document_ir_hash: str
    object_key: str
    size_bytes: int
    page_count: int
    text_block_count: int
    image_block_count: int
    parse_quality: float


class DocumentParsingService:
    """Parse one manifest-owned immutable source into canonical DocumentIR."""

    def __init__(
        self,
        *,
        catalog: DocumentManifestCatalog,
        source_store: DocumentObjectStore,
        document_ir_store: DocumentIRStore,
        parser: PyMuPDFDocumentParser,
        staging_directory: Path,
    ) -> None:
        self._catalog = catalog
        self._source_store = source_store
        self._document_ir_store = document_ir_store
        self._parser = parser
        self._staging_directory = staging_directory

    def parse(self, manifest_file_name: str) -> DocumentParseResult:
        """Return a cached artifact or parse the exact Manifest-owned source."""

        manifest = self._catalog.load_manifest(manifest_file_name)
        document = manifest.document
        source = document.source
        source_object_key = build_source_object_key(
            document.document_id,
            source.expected_sha256,
        )
        derived_object_key = build_document_ir_object_key(
            document.document_id,
            source.expected_sha256,
            self._parser.config.fingerprint,
        )

        source_object = self._source_store.stat(source_object_key)
        if source_object is None:
            raise PdfParsingError(
                "document_source_unavailable",
                "The immutable source PDF has not been acquired.",
            )
        self._validate_source_object(
            source_object,
            document_id=document.document_id,
            expected_sha256=source.expected_sha256,
            expected_size_bytes=source.expected_size_bytes,
        )

        self._document_ir_store.ensure_ready()
        existing = self._document_ir_store.stat(derived_object_key)
        if existing is not None:
            document_ir = self._read_and_validate_ir(
                derived_object_key,
                document_id=document.document_id,
                source_sha256=source.expected_sha256,
            )
            return self._build_result(
                artifact_status="ALREADY_PRESENT",
                manifest_id=manifest.manifest_id,
                document_ir=document_ir,
                object_key=existing.object_key,
                payload_sha256=existing.document_ir_sha256,
                size_bytes=existing.size_bytes,
            )

        with self._stage_verified_source(
            source_object,
            expected_sha256=source.expected_sha256,
            expected_size_bytes=source.expected_size_bytes,
        ) as source_path:
            document_ir = self._parser.parse(
                source_path,
                document_id=document.document_id,
                source_sha256=source.expected_sha256,
            )

        payload = canonical_document_ir_bytes(document_ir)
        payload_sha256 = document_ir_sha256(payload)
        write_result = self._document_ir_store.put_bytes(
            object_key=derived_object_key,
            payload=payload,
            document_id=document.document_id,
            source_sha256=source.expected_sha256,
            parser_fingerprint=self._parser.config.fingerprint,
        )
        artifact_status: Literal["STORED", "ALREADY_PRESENT"] = (
            "STORED" if write_result.created else "ALREADY_PRESENT"
        )
        return self._build_result(
            artifact_status=artifact_status,
            manifest_id=manifest.manifest_id,
            document_ir=document_ir,
            object_key=write_result.stored_document_ir.object_key,
            payload_sha256=payload_sha256,
            size_bytes=len(payload),
        )

    def _read_and_validate_ir(
        self,
        object_key: str,
        *,
        document_id: str,
        source_sha256: str,
    ) -> DocumentIR:
        payload = self._document_ir_store.read_bytes(object_key)
        document_ir = parse_document_ir_bytes(payload)
        config = self._parser.config
        if (
            document_ir.document_id != document_id
            or document_ir.source_hash != source_sha256
            or document_ir.parser_name != config.parser_name
            or document_ir.parser_version != config.parser_version
            or document_ir.parser_config_version != config.config_version
            or document_ir.parser_fingerprint != config.fingerprint
        ):
            raise DocumentObjectIntegrityError(
                "Stored DocumentIR conflicts with source or parser identity."
            )
        return document_ir

    @contextmanager
    def _stage_verified_source(
        self,
        stored: StoredDocumentObject,
        *,
        expected_sha256: str,
        expected_size_bytes: int,
    ) -> Generator[Path]:
        self._staging_directory.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="alphalens-parse-",
            suffix=".pdf",
            dir=self._staging_directory,
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        digest = hashlib.sha256()
        size_bytes = 0
        magic = bytearray()

        try:
            with temporary_path.open("wb") as output:
                for chunk in self._source_store.iter_bytes(stored.object_key):
                    size_bytes += len(chunk)
                    if len(magic) < 5:
                        magic.extend(chunk[: 5 - len(magic)])
                    digest.update(chunk)
                    output.write(chunk)
                output.flush()
                os.fsync(output.fileno())

            if bytes(magic) != b"%PDF-":
                raise DocumentObjectIntegrityError(
                    "Stored source bytes do not start with the PDF signature."
                )
            if (
                size_bytes != expected_size_bytes
                or digest.hexdigest() != expected_sha256
            ):
                raise DocumentObjectIntegrityError(
                    "Staged source bytes conflict with the versioned Manifest."
                )
            yield temporary_path
        finally:
            temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _validate_source_object(
        stored: StoredDocumentObject,
        *,
        document_id: str,
        expected_sha256: str,
        expected_size_bytes: int,
    ) -> None:
        if (
            stored.document_id != document_id
            or stored.sha256 != expected_sha256
            or stored.size_bytes != expected_size_bytes
            or stored.content_type != "application/pdf"
        ):
            raise DocumentObjectIntegrityError(
                "Stored source object conflicts with the versioned Manifest."
            )

    @staticmethod
    def _build_result(
        *,
        artifact_status: Literal["STORED", "ALREADY_PRESENT"],
        manifest_id: str,
        document_ir: DocumentIR,
        object_key: str,
        payload_sha256: str,
        size_bytes: int,
    ) -> DocumentParseResult:
        return DocumentParseResult(
            artifact_status=artifact_status,
            parse_status=document_ir.parse_status,
            manifest_id=manifest_id,
            document_id=document_ir.document_id,
            source_hash=f"sha256:{document_ir.source_hash}",
            parser_name=document_ir.parser_name,
            parser_version=document_ir.parser_version,
            parser_config_version=document_ir.parser_config_version,
            parser_fingerprint=document_ir.parser_fingerprint,
            document_ir_hash=f"sha256:{payload_sha256}",
            object_key=object_key,
            size_bytes=size_bytes,
            page_count=document_ir.preflight.page_count,
            text_block_count=document_ir.quality_metrics.text_block_count,
            image_block_count=document_ir.quality_metrics.image_block_count,
            parse_quality=document_ir.parse_quality,
        )
