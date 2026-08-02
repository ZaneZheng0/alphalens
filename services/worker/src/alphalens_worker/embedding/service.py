"""Build and immutably store deterministic fixture EmbeddingSet artifacts."""

import hashlib
import json
import math
from typing import Literal

from alphalens_core.chunks import ChunkSet
from alphalens_core.embeddings import (
    EmbeddingConfig,
    EmbeddingRecord,
    EmbeddingSet,
    EmbeddingSetIntegrityError,
    EmbeddingSetMetrics,
    EmbeddingSetStore,
    build_embedding_set_object_key,
    canonical_embedding_set_bytes,
    embedding_set_sha256,
    parse_embedding_set_bytes,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.context import CanonicalChunkSetResolver
from alphalens_worker.embedding.embedder import DeterministicFixtureEmbedder


class EmbeddingBuildError(RuntimeError):
    """Raised when EmbeddingSet input or identity is invalid."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class DocumentEmbeddingResult(BaseModel):
    """Machine-readable result printed by the explicit embedding CLI."""

    model_config = ConfigDict(frozen=True)

    artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    embedding_status: Literal["EMBEDDED"] = "EMBEDDED"
    manifest_id: str
    document_id: str
    source_hash: str
    document_ir_hash: str
    chunk_set_hash: str
    chunk_config_fingerprint: str
    embedding_config_version: str
    embedding_config_fingerprint: str
    provider: Literal["deterministic_fixture"]
    model_id: Literal["alphalens/deterministic-fixture-embedding"]
    model_revision: Literal["sha256-counter-v1"]
    dimensions: Literal[1024]
    normalized: Literal[True]
    production_model: Literal[False] = False
    semantic_quality_evaluated: Literal[False] = False
    retrieval_performed: Literal[False] = False
    embedding_set_hash: str
    object_key: str
    size_bytes: int
    vector_count: int
    zero_vector_count: int
    duplicate_vector_count: int
    minimum_l2_norm: float
    maximum_l2_norm: float


class DocumentEmbeddingService:
    """Generate one exact EmbeddingSet from one canonical ChunkSet."""

    def __init__(
        self,
        *,
        chunk_resolver: CanonicalChunkSetResolver,
        embedding_set_store: EmbeddingSetStore,
        embedding_config: EmbeddingConfig,
    ) -> None:
        self._chunk_resolver = chunk_resolver
        self._embedding_set_store = embedding_set_store
        self._embedding_config = embedding_config
        self._embedder = DeterministicFixtureEmbedder(embedding_config)

    def embed(self, manifest_file_name: str) -> DocumentEmbeddingResult:
        """Return a cached artifact or build deterministic fixture vectors."""

        resolved = self._chunk_resolver.resolve(manifest_file_name)
        chunk_set = resolved.chunk_set
        chunk_set_hash = resolved.stored_chunk_set.chunk_set_sha256
        object_key = build_embedding_set_object_key(
            chunk_set.document_id,
            chunk_set_hash,
            self._embedding_config.fingerprint,
        )

        self._embedding_set_store.ensure_ready()
        existing = self._embedding_set_store.stat(object_key)
        if existing is not None:
            embedding_set = self._read_and_validate_embedding_set(
                object_key,
                chunk_set=chunk_set,
                chunk_set_hash=chunk_set_hash,
            )
            return self._build_result(
                artifact_status="ALREADY_PRESENT",
                manifest_id=resolved.manifest.manifest_id,
                embedding_set=embedding_set,
                embedding_set_hash=existing.embedding_set_sha256,
                object_key=existing.object_key,
                size_bytes=existing.size_bytes,
            )

        embedding_set = self._build_embedding_set(
            chunk_set,
            chunk_set_hash=chunk_set_hash,
        )
        payload = canonical_embedding_set_bytes(embedding_set)
        payload_sha256 = embedding_set_sha256(payload)
        write_result = self._embedding_set_store.put_bytes(
            object_key=object_key,
            payload=payload,
            document_id=chunk_set.document_id,
            chunk_set_sha256=chunk_set_hash,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
        )
        artifact_status: Literal["STORED", "ALREADY_PRESENT"] = (
            "STORED" if write_result.created else "ALREADY_PRESENT"
        )
        return self._build_result(
            artifact_status=artifact_status,
            manifest_id=resolved.manifest.manifest_id,
            embedding_set=embedding_set,
            embedding_set_hash=payload_sha256,
            object_key=write_result.stored_embedding_set.object_key,
            size_bytes=len(payload),
        )

    def _build_embedding_set(
        self,
        chunk_set: ChunkSet,
        *,
        chunk_set_hash: str,
    ) -> EmbeddingSet:
        records: list[EmbeddingRecord] = []
        vector_hashes: list[str] = []
        norms: list[float] = []
        for child in chunk_set.children:
            contextualized_content = f"{child.context_prefix}\n{child.content}"
            vector = self._embedder.embed(contextualized_content)
            norm = math.sqrt(math.fsum(value * value for value in vector))
            norms.append(norm)
            vector_hashes.append(
                hashlib.sha256(
                    json.dumps(
                        vector,
                        separators=(",", ":"),
                        allow_nan=False,
                    ).encode()
                ).hexdigest()
            )
            records.append(
                EmbeddingRecord(
                    ordinal=child.ordinal,
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    content_hash=child.content_hash,
                    contextualized_content_hash=child.contextualized_content_hash,
                    vector=vector,
                )
            )

        duplicate_count = len(vector_hashes) - len(set(vector_hashes))
        return EmbeddingSet(
            schema_version="1.0",
            document_id=chunk_set.document_id,
            source_hash=chunk_set.source_hash,
            document_ir_hash=chunk_set.document_ir_hash,
            chunk_set_hash=chunk_set_hash,
            chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
            embedding_config_version=self._embedding_config.config_version,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            provider=self._embedding_config.provider,
            model_id=self._embedding_config.model_id,
            model_revision=self._embedding_config.model_revision,
            dimensions=self._embedding_config.dimensions,
            distance_metric=self._embedding_config.distance_metric,
            normalized=self._embedding_config.normalized,
            input_field=self._embedding_config.input_field,
            production_model=False,
            semantic_quality_evaluated=False,
            retrieval_performed=False,
            embeddings=tuple(records),
            metrics=EmbeddingSetMetrics(
                child_count=len(chunk_set.children),
                vector_count=len(records),
                dimensions=self._embedding_config.dimensions,
                zero_vector_count=sum(norm == 0 for norm in norms),
                duplicate_vector_count=duplicate_count,
                minimum_l2_norm=min(norms),
                maximum_l2_norm=max(norms),
                normalized_vectors=True,
                semantic_quality_evaluated=False,
            ),
        )

    def _read_and_validate_embedding_set(
        self,
        object_key: str,
        *,
        chunk_set: ChunkSet,
        chunk_set_hash: str,
    ) -> EmbeddingSet:
        try:
            embedding_set = parse_embedding_set_bytes(
                self._embedding_set_store.read_bytes(object_key)
            )
        except EmbeddingSetIntegrityError as error:
            raise EmbeddingBuildError(
                "embedding_set_integrity_error",
                "EmbeddingSet bytes could not be verified.",
            ) from error

        config = self._embedding_config
        if (
            embedding_set.document_id != chunk_set.document_id
            or embedding_set.source_hash != chunk_set.source_hash
            or embedding_set.document_ir_hash != chunk_set.document_ir_hash
            or embedding_set.chunk_set_hash != chunk_set_hash
            or embedding_set.chunk_config_fingerprint
            != chunk_set.chunk_config_fingerprint
            or embedding_set.embedding_config_version != config.config_version
            or embedding_set.embedding_config_fingerprint != config.fingerprint
            or embedding_set.provider != config.provider
            or embedding_set.model_id != config.model_id
            or embedding_set.model_revision != config.model_revision
            or embedding_set.dimensions != config.dimensions
            or embedding_set.production_model
            or embedding_set.semantic_quality_evaluated
            or embedding_set.retrieval_performed
        ):
            raise EmbeddingBuildError(
                "embedding_set_identity_conflict",
                "Stored EmbeddingSet conflicts with ChunkSet or EmbeddingConfig identity.",
            )

        if len(embedding_set.embeddings) != len(chunk_set.children):
            raise EmbeddingBuildError(
                "embedding_set_child_count_conflict",
                "Stored EmbeddingSet does not contain exactly one vector per Child.",
            )
        for child, record in zip(
            chunk_set.children,
            embedding_set.embeddings,
            strict=True,
        ):
            if (
                record.ordinal != child.ordinal
                or record.chunk_id != child.chunk_id
                or record.parent_chunk_id != child.parent_chunk_id
                or record.content_hash != child.content_hash
                or record.contextualized_content_hash
                != child.contextualized_content_hash
            ):
                raise EmbeddingBuildError(
                    "embedding_set_child_identity_conflict",
                    "Stored EmbeddingSet Child identity does not match ChunkSet order.",
                )
        return embedding_set

    @staticmethod
    def _build_result(
        *,
        artifact_status: Literal["STORED", "ALREADY_PRESENT"],
        manifest_id: str,
        embedding_set: EmbeddingSet,
        embedding_set_hash: str,
        object_key: str,
        size_bytes: int,
    ) -> DocumentEmbeddingResult:
        metrics = embedding_set.metrics
        return DocumentEmbeddingResult(
            artifact_status=artifact_status,
            manifest_id=manifest_id,
            document_id=embedding_set.document_id,
            source_hash=f"sha256:{embedding_set.source_hash}",
            document_ir_hash=f"sha256:{embedding_set.document_ir_hash}",
            chunk_set_hash=f"sha256:{embedding_set.chunk_set_hash}",
            chunk_config_fingerprint=embedding_set.chunk_config_fingerprint,
            embedding_config_version=embedding_set.embedding_config_version,
            embedding_config_fingerprint=embedding_set.embedding_config_fingerprint,
            provider=embedding_set.provider,
            model_id=embedding_set.model_id,
            model_revision=embedding_set.model_revision,
            dimensions=embedding_set.dimensions,
            normalized=True,
            production_model=False,
            semantic_quality_evaluated=False,
            retrieval_performed=False,
            embedding_set_hash=f"sha256:{embedding_set_hash}",
            object_key=object_key,
            size_bytes=size_bytes,
            vector_count=metrics.vector_count,
            zero_vector_count=metrics.zero_vector_count,
            duplicate_vector_count=metrics.duplicate_vector_count,
            minimum_l2_norm=metrics.minimum_l2_norm,
            maximum_l2_norm=metrics.maximum_l2_norm,
        )
