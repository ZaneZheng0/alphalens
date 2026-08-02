"""Resolve and verify the exact canonical ChunkSet used by downstream stages."""

from dataclasses import dataclass

from alphalens_core.chunks import (
    ChunkConfig,
    ChunkSet,
    ChunkSetIntegrityError,
    ChunkSetStore,
    ChunkSetStoreError,
    StoredChunkSet,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    DocumentIRIntegrityError,
    DocumentIRStore,
    DocumentIRStoreError,
    DocumentManifest,
    DocumentManifestCatalog,
    PdfParserConfig,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)


class ContextArtifactError(RuntimeError):
    """Raised when a downstream stage cannot trust the canonical context chain."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ResolvedChunkSet:
    """Manifest and verified canonical ChunkSet identity."""

    manifest: DocumentManifest
    chunk_set: ChunkSet
    stored_chunk_set: StoredChunkSet


class CanonicalChunkSetResolver:
    """Resolve Manifest → DocumentIR → ChunkSet without accepting external paths."""

    def __init__(
        self,
        *,
        catalog: DocumentManifestCatalog,
        document_ir_store: DocumentIRStore,
        chunk_set_store: ChunkSetStore,
        parser_config: PdfParserConfig,
        chunk_config: ChunkConfig,
    ) -> None:
        self._catalog = catalog
        self._document_ir_store = document_ir_store
        self._chunk_set_store = chunk_set_store
        self._parser_config = parser_config
        self._chunk_config = chunk_config

    def resolve(self, manifest_file_name: str) -> ResolvedChunkSet:
        """Return the exact verified canonical ChunkSet for one safe Manifest."""

        manifest = self._catalog.load_manifest(manifest_file_name)
        document = manifest.document
        if document.document_type not in self._chunk_config.supported_document_types:
            raise ContextArtifactError(
                "unsupported_document_type",
                (
                    f"Chunk config {self._chunk_config.config_version!r} does not "
                    f"support document type {document.document_type!r}."
                ),
            )

        source_sha256 = document.source.expected_sha256
        document_ir_object_key = build_document_ir_object_key(
            document.document_id,
            source_sha256,
            self._parser_config.fingerprint,
        )
        try:
            stored_document_ir = self._document_ir_store.stat(document_ir_object_key)
        except DocumentIRStoreError as error:
            raise ContextArtifactError(
                "document_ir_integrity_error",
                "DocumentIR metadata could not be verified.",
            ) from error
        if stored_document_ir is None:
            raise ContextArtifactError(
                "document_ir_unavailable",
                "The canonical DocumentIR has not been generated.",
            )

        try:
            document_ir = parse_document_ir_bytes(
                self._document_ir_store.read_bytes(document_ir_object_key)
            )
        except (DocumentIRIntegrityError, DocumentIRStoreError) as error:
            raise ContextArtifactError(
                "document_ir_integrity_error",
                "DocumentIR bytes could not be verified.",
            ) from error
        parser = self._parser_config
        if (
            document_ir.document_id != document.document_id
            or document_ir.source_hash != source_sha256
            or document_ir.parser_name != parser.parser_name
            or document_ir.parser_version != parser.parser_version
            or document_ir.parser_config_version != parser.config_version
            or document_ir.parser_fingerprint != parser.fingerprint
        ):
            raise ContextArtifactError(
                "document_ir_identity_conflict",
                "Stored DocumentIR conflicts with source or parser identity.",
            )

        document_ir_sha256 = stored_document_ir.document_ir_sha256
        chunk_object_key = build_chunk_set_object_key(
            document.document_id,
            document_ir_sha256,
            self._chunk_config.fingerprint,
        )
        try:
            stored_chunk_set = self._chunk_set_store.stat(chunk_object_key)
        except ChunkSetStoreError as error:
            raise ContextArtifactError(
                "chunk_set_integrity_error",
                "ChunkSet metadata could not be verified.",
            ) from error
        if stored_chunk_set is None:
            raise ContextArtifactError(
                "chunk_set_unavailable",
                "The canonical ChunkSet has not been generated.",
            )

        try:
            chunk_set = parse_chunk_set_bytes(
                self._chunk_set_store.read_bytes(chunk_object_key)
            )
        except (ChunkSetIntegrityError, ChunkSetStoreError) as error:
            raise ContextArtifactError(
                "chunk_set_integrity_error",
                "ChunkSet bytes could not be verified.",
            ) from error

        config = self._chunk_config
        if (
            chunk_set.document_id != document.document_id
            or chunk_set.source_hash != source_sha256
            or chunk_set.document_ir_hash != document_ir_sha256
            or chunk_set.chunk_config_version != config.config_version
            or chunk_set.chunk_config_fingerprint != config.fingerprint
            or chunk_set.strategy != config.strategy
            or chunk_set.tokenizer_name != config.tokenizer.name
            or chunk_set.tokenizer_version != config.tokenizer.version
            or chunk_set.context_prefix_version != config.contextual_prefix.version
        ):
            raise ContextArtifactError(
                "chunk_set_identity_conflict",
                "Stored ChunkSet conflicts with DocumentIR or ChunkConfig identity.",
            )
        return ResolvedChunkSet(
            manifest=manifest,
            chunk_set=chunk_set,
            stored_chunk_set=stored_chunk_set,
        )
