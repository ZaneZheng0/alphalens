"""Read compact context-unit state from canonical ChunkSet artifacts."""

from alphalens_core.chunks import (
    ChunkConfig,
    ChunkSetIntegrityError,
    ChunkSetStore,
    ChunkSetStoreError,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    DocumentIRIntegrityError,
    DocumentIRStore,
    DocumentIRStoreError,
    PdfParserConfig,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)

from alphalens_api.documents.schemas import (
    ChunkingIdentityDetail,
    DocumentChunkDetail,
)
from alphalens_api.documents.service import DocumentService


class DocumentChunkIntegrityError(RuntimeError):
    """Raised when parse or ChunkSet artifacts violate expected identity."""


class DocumentChunkService:
    """Project immutable ChunkSet into a compact public API contract."""

    def __init__(
        self,
        *,
        document_service: DocumentService,
        document_ir_store: DocumentIRStore,
        chunk_set_store: ChunkSetStore,
        parser_config: PdfParserConfig,
        chunk_config: ChunkConfig,
    ) -> None:
        self._document_service = document_service
        self._document_ir_store = document_ir_store
        self._chunk_set_store = chunk_set_store
        self._parser_config = parser_config
        self._chunk_config = chunk_config

    def get_document_chunks(self, document_id: str) -> DocumentChunkDetail:
        """Return expected ChunkConfig identity and matching artifact state."""

        document_detail = self._document_service.get_document(document_id)
        manifest = self._document_service.get_manifest(document_id)
        source_sha256 = manifest.document.source.expected_sha256
        chunking = self._chunking_identity()

        if manifest.document.document_type not in self._chunk_config.supported_document_types:
            raise DocumentChunkIntegrityError(
                "Configured ChunkConfig does not support the Manifest document type."
            )
        if not document_detail.content_available:
            return DocumentChunkDetail(
                document_id=document_id,
                source_hash=f"sha256:{source_sha256}",
                source_available=False,
                parse_available=False,
                artifact_available=False,
                status="NOT_STARTED",
                chunking=chunking,
            )

        document_ir_object_key = build_document_ir_object_key(
            document_id,
            source_sha256,
            self._parser_config.fingerprint,
        )
        try:
            stored_document_ir = self._document_ir_store.stat(document_ir_object_key)
        except DocumentIRStoreError as error:
            raise DocumentChunkIntegrityError(
                "DocumentIR metadata could not be verified."
            ) from error
        if stored_document_ir is None:
            return DocumentChunkDetail(
                document_id=document_id,
                source_hash=f"sha256:{source_sha256}",
                source_available=True,
                parse_available=False,
                artifact_available=False,
                status="NOT_STARTED",
                chunking=chunking,
            )

        try:
            document_ir = parse_document_ir_bytes(
                self._document_ir_store.read_bytes(document_ir_object_key)
            )
        except (DocumentIRIntegrityError, DocumentIRStoreError) as error:
            raise DocumentChunkIntegrityError("DocumentIR bytes could not be verified.") from error
        parser = self._parser_config
        if (
            document_ir.document_id != document_id
            or document_ir.source_hash != source_sha256
            or document_ir.parser_name != parser.parser_name
            or document_ir.parser_version != parser.parser_version
            or document_ir.parser_config_version != parser.config_version
            or document_ir.parser_fingerprint != parser.fingerprint
        ):
            raise DocumentChunkIntegrityError(
                "Stored DocumentIR conflicts with source or parser identity."
            )

        document_ir_sha256 = stored_document_ir.document_ir_sha256
        chunk_set_object_key = build_chunk_set_object_key(
            document_id,
            document_ir_sha256,
            self._chunk_config.fingerprint,
        )
        try:
            stored_chunk_set = self._chunk_set_store.stat(chunk_set_object_key)
        except ChunkSetStoreError as error:
            raise DocumentChunkIntegrityError("ChunkSet metadata could not be verified.") from error
        if stored_chunk_set is None:
            return DocumentChunkDetail(
                document_id=document_id,
                source_hash=f"sha256:{source_sha256}",
                source_available=True,
                parse_available=True,
                artifact_available=False,
                status="NOT_STARTED",
                chunking=chunking,
                document_ir_hash=f"sha256:{document_ir_sha256}",
            )

        try:
            chunk_set = parse_chunk_set_bytes(
                self._chunk_set_store.read_bytes(chunk_set_object_key)
            )
        except (ChunkSetIntegrityError, ChunkSetStoreError) as error:
            raise DocumentChunkIntegrityError("ChunkSet bytes could not be verified.") from error
        config = self._chunk_config
        if (
            chunk_set.document_id != document_id
            or chunk_set.source_hash != source_sha256
            or chunk_set.document_ir_hash != document_ir_sha256
            or chunk_set.chunk_config_version != config.config_version
            or chunk_set.chunk_config_fingerprint != config.fingerprint
            or chunk_set.strategy != config.strategy
            or chunk_set.tokenizer_name != config.tokenizer.name
            or chunk_set.tokenizer_version != config.tokenizer.version
            or chunk_set.context_prefix_version != config.contextual_prefix.version
        ):
            raise DocumentChunkIntegrityError(
                "Stored ChunkSet conflicts with DocumentIR or ChunkConfig identity."
            )

        metrics = chunk_set.metrics
        return DocumentChunkDetail(
            document_id=document_id,
            source_hash=f"sha256:{source_sha256}",
            source_available=True,
            parse_available=True,
            artifact_available=True,
            status="CHUNKED",
            chunking=chunking,
            document_ir_hash=f"sha256:{document_ir_sha256}",
            chunk_set_hash=f"sha256:{stored_chunk_set.chunk_set_sha256}",
            source_text_block_count=metrics.source_text_block_count,
            included_text_block_count=metrics.included_text_block_count,
            excluded_boilerplate_block_count=(metrics.excluded_boilerplate_block_count),
            parent_count=metrics.parent_count,
            child_count=metrics.child_count,
            maximum_child_units=metrics.maximum_child_units,
            maximum_contextualized_child_units=(metrics.maximum_contextualized_child_units),
            forced_overlap_child_count=metrics.forced_overlap_child_count,
            represented_source_character_ratio=(metrics.represented_source_character_ratio),
        )

    def _chunking_identity(self) -> ChunkingIdentityDetail:
        config = self._chunk_config
        return ChunkingIdentityDetail(
            config_version=config.config_version,
            fingerprint=config.fingerprint,
            strategy=config.strategy,
            tokenizer_name=config.tokenizer.name,
            tokenizer_version=config.tokenizer.version,
            exact_model_tokens=False,
            context_prefix_version=config.contextual_prefix.version,
        )
