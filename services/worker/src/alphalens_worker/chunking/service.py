"""Resolve canonical DocumentIR, build ChunkSet, and persist it immutably."""

from typing import Literal

from alphalens_core.chunks import (
    ChunkConfig,
    ChunkSet,
    ChunkSetStore,
    build_chunk_set_object_key,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    DocumentIR,
    DocumentIRStore,
    DocumentManifestCatalog,
    PdfParserConfig,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.chunking.builder import (
    ChunkBuildError,
    ParentChildChunkBuilder,
)


class DocumentChunkResult(BaseModel):
    """Machine-readable result printed by the explicit chunking CLI."""

    model_config = ConfigDict(frozen=True)

    artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    chunk_status: Literal["CHUNKED"] = "CHUNKED"
    manifest_id: str
    document_id: str
    source_hash: str
    document_ir_hash: str
    chunk_config_version: str
    chunk_config_fingerprint: str
    strategy: Literal["structure_aware_parent_child"]
    tokenizer_name: Literal["unicode-budget"]
    tokenizer_version: Literal["1.0"]
    exact_model_tokens: Literal[False] = False
    context_prefix_version: str
    chunk_set_hash: str
    object_key: str
    size_bytes: int
    parent_count: int
    child_count: int
    maximum_child_units: int
    maximum_contextualized_child_units: int
    forced_overlap_child_count: int
    excluded_boilerplate_block_count: int
    represented_source_character_ratio: float


class DocumentChunkingService:
    """Build one manifest-owned deterministic Parent-Child ChunkSet."""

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
        self._builder = ParentChildChunkBuilder(chunk_config)

    def chunk(self, manifest_file_name: str) -> DocumentChunkResult:
        """Return a cached artifact or build from the exact canonical DocumentIR."""

        manifest = self._catalog.load_manifest(manifest_file_name)
        document = manifest.document
        if document.document_type not in self._chunk_config.supported_document_types:
            raise ChunkBuildError(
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
        stored_document_ir = self._document_ir_store.stat(document_ir_object_key)
        if stored_document_ir is None:
            raise ChunkBuildError(
                "document_ir_unavailable",
                "The canonical DocumentIR has not been generated.",
            )
        document_ir = self._read_and_validate_document_ir(
            document_ir_object_key,
            document_id=document.document_id,
            source_sha256=source_sha256,
        )
        document_ir_sha256 = stored_document_ir.document_ir_sha256
        object_key = build_chunk_set_object_key(
            document.document_id,
            document_ir_sha256,
            self._chunk_config.fingerprint,
        )

        self._chunk_set_store.ensure_ready()
        existing = self._chunk_set_store.stat(object_key)
        if existing is not None:
            chunk_set = self._read_and_validate_chunk_set(
                object_key,
                document_ir_sha256=document_ir_sha256,
                document_id=document.document_id,
                source_sha256=source_sha256,
            )
            return self._build_result(
                artifact_status="ALREADY_PRESENT",
                manifest_id=manifest.manifest_id,
                chunk_set=chunk_set,
                object_key=existing.object_key,
                payload_sha256=existing.chunk_set_sha256,
                size_bytes=existing.size_bytes,
            )

        chunk_set = self._builder.build(
            document_ir,
            document_ir_sha256=document_ir_sha256,
            document=document,
        )
        payload = canonical_chunk_set_bytes(chunk_set)
        payload_sha256 = chunk_set_sha256(payload)
        write_result = self._chunk_set_store.put_bytes(
            object_key=object_key,
            payload=payload,
            document_id=document.document_id,
            document_ir_sha256=document_ir_sha256,
            chunk_config_fingerprint=self._chunk_config.fingerprint,
        )
        artifact_status: Literal["STORED", "ALREADY_PRESENT"] = (
            "STORED" if write_result.created else "ALREADY_PRESENT"
        )
        return self._build_result(
            artifact_status=artifact_status,
            manifest_id=manifest.manifest_id,
            chunk_set=chunk_set,
            object_key=write_result.stored_chunk_set.object_key,
            payload_sha256=payload_sha256,
            size_bytes=len(payload),
        )

    def _read_and_validate_document_ir(
        self,
        object_key: str,
        *,
        document_id: str,
        source_sha256: str,
    ) -> DocumentIR:
        document_ir = parse_document_ir_bytes(self._document_ir_store.read_bytes(object_key))
        config = self._parser_config
        if (
            document_ir.document_id != document_id
            or document_ir.source_hash != source_sha256
            or document_ir.parser_name != config.parser_name
            or document_ir.parser_version != config.parser_version
            or document_ir.parser_config_version != config.config_version
            or document_ir.parser_fingerprint != config.fingerprint
        ):
            raise ChunkBuildError(
                "document_ir_identity_conflict",
                "Stored DocumentIR conflicts with source or parser identity.",
            )
        return document_ir

    def _read_and_validate_chunk_set(
        self,
        object_key: str,
        *,
        document_ir_sha256: str,
        document_id: str,
        source_sha256: str,
    ) -> ChunkSet:
        chunk_set = parse_chunk_set_bytes(self._chunk_set_store.read_bytes(object_key))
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
            raise ChunkBuildError(
                "chunk_set_identity_conflict",
                "Stored ChunkSet conflicts with DocumentIR or ChunkConfig identity.",
            )
        return chunk_set

    @staticmethod
    def _build_result(
        *,
        artifact_status: Literal["STORED", "ALREADY_PRESENT"],
        manifest_id: str,
        chunk_set: ChunkSet,
        object_key: str,
        payload_sha256: str,
        size_bytes: int,
    ) -> DocumentChunkResult:
        metrics = chunk_set.metrics
        return DocumentChunkResult(
            artifact_status=artifact_status,
            manifest_id=manifest_id,
            document_id=chunk_set.document_id,
            source_hash=f"sha256:{chunk_set.source_hash}",
            document_ir_hash=f"sha256:{chunk_set.document_ir_hash}",
            chunk_config_version=chunk_set.chunk_config_version,
            chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
            strategy=chunk_set.strategy,
            tokenizer_name=chunk_set.tokenizer_name,
            tokenizer_version=chunk_set.tokenizer_version,
            exact_model_tokens=False,
            context_prefix_version=chunk_set.context_prefix_version,
            chunk_set_hash=f"sha256:{payload_sha256}",
            object_key=object_key,
            size_bytes=size_bytes,
            parent_count=metrics.parent_count,
            child_count=metrics.child_count,
            maximum_child_units=metrics.maximum_child_units,
            maximum_contextualized_child_units=(metrics.maximum_contextualized_child_units),
            forced_overlap_child_count=metrics.forced_overlap_child_count,
            excluded_boilerplate_block_count=(metrics.excluded_boilerplate_block_count),
            represented_source_character_ratio=(metrics.represented_source_character_ratio),
        )
