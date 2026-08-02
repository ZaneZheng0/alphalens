"""Read compact embedding and Elasticsearch index audit state."""

from alphalens_core.chunks import (
    ChunkConfig,
    ChunkSet,
    ChunkSetIntegrityError,
    ChunkSetStore,
    ChunkSetStoreError,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.embeddings import (
    EmbeddingCandidateRegistry,
    EmbeddingConfig,
    EmbeddingSet,
    EmbeddingSetIntegrityError,
    EmbeddingSetStore,
    EmbeddingSetStoreError,
    build_embedding_set_object_key,
    parse_embedding_set_bytes,
)
from alphalens_core.indexing import (
    IndexConfig,
    SearchIndexBackend,
    SearchIndexError,
    SearchIndexUnavailableError,
    build_index_identity,
    build_physical_index_name,
    evaluate_index_inspection,
    expected_index_mapping_meta,
)

from alphalens_api.documents.chunking import DocumentChunkService
from alphalens_api.documents.schemas import (
    DocumentIndexDetail,
    EmbeddingCandidateGateDetail,
    EmbeddingIdentityDetail,
    IndexingIdentityDetail,
)
from alphalens_api.documents.service import DocumentService


class DocumentIndexIntegrityError(RuntimeError):
    """Raised when embedding or index state violates expected identity."""


class DocumentIndexService:
    """Project immutable embedding and index state into a compact API contract."""

    def __init__(
        self,
        *,
        document_service: DocumentService,
        document_chunk_service: DocumentChunkService,
        chunk_set_store: ChunkSetStore,
        embedding_set_store: EmbeddingSetStore,
        chunk_config: ChunkConfig,
        embedding_candidate_registry: EmbeddingCandidateRegistry,
        embedding_config: EmbeddingConfig,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._document_service = document_service
        self._document_chunk_service = document_chunk_service
        self._chunk_set_store = chunk_set_store
        self._embedding_set_store = embedding_set_store
        self._chunk_config = chunk_config
        self._candidate_registry = embedding_candidate_registry
        self._embedding_config = embedding_config
        self._index_config = index_config
        self._search_backend = search_backend

    def get_document_index(self, document_id: str) -> DocumentIndexDetail:
        """Return the complete M5 audit chain without exposing vectors or keys."""

        document_detail = self._document_service.get_document(document_id)
        chunk_detail = self._document_chunk_service.get_document_chunks(document_id)
        base = self._base_response(
            document_id=document_id,
            source_hash=document_detail.source_hash,
            source_available=chunk_detail.source_available,
            parse_available=chunk_detail.parse_available,
            chunk_available=chunk_detail.artifact_available,
            document_ir_hash=chunk_detail.document_ir_hash,
            chunk_set_hash=chunk_detail.chunk_set_hash,
            expected_child_count=chunk_detail.child_count,
        )
        if not chunk_detail.artifact_available:
            return base

        chunk_set, chunk_set_hash = self._load_chunk_set(
            document_id,
            document_ir_hash=_strip_sha256(chunk_detail.document_ir_hash),
        )
        embedding_set, embedding_set_hash = self._load_embedding_set(
            chunk_set,
            chunk_set_hash=chunk_set_hash,
        )
        chunk_base = base.model_copy(
            update={
                "chunk_set_hash": f"sha256:{chunk_set_hash}",
                "expected_child_count": len(chunk_set.children),
            }
        )
        if embedding_set is None or embedding_set_hash is None:
            return chunk_base

        expected_chunk_ids = tuple(child.chunk_id for child in chunk_set.children)
        index_identity = build_index_identity(
            chunk_set_hash=chunk_set_hash,
            embedding_set_hash=embedding_set_hash,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            index_config_fingerprint=self._index_config.fingerprint,
        )
        index_name = build_physical_index_name(self._index_config, index_identity)
        indexed_base = chunk_base.model_copy(
            update={
                "embedding_available": True,
                "embedding_set_hash": f"sha256:{embedding_set_hash}",
                "index_identity": index_identity,
                "index_name": index_name,
                "status": "EMBEDDED",
            }
        )

        try:
            runtime = self._search_backend.runtime_info()
        except SearchIndexUnavailableError:
            return indexed_base
        except SearchIndexError as error:
            raise DocumentIndexIntegrityError(
                "Elasticsearch runtime identity could not be inspected."
            ) from error

        plugin_verified = (
            runtime.major_version == self._index_config.supported_server_major
            and set(self._index_config.required_plugins).issubset(
                runtime.installed_plugins
            )
        )
        runtime_base = indexed_base.model_copy(
            update={
                "engine_available": True,
                "engine_version": runtime.version,
                "plugin_verified": plugin_verified,
            }
        )
        if not plugin_verified:
            return runtime_base

        mapping_meta = expected_index_mapping_meta(
            index_identity=index_identity,
            chunk_set_hash=chunk_set_hash,
            embedding_set_hash=embedding_set_hash,
            embedding_config_version=self._embedding_config.config_version,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            index_config=self._index_config,
            chunk_ids=expected_chunk_ids,
        )
        try:
            inspection = self._search_backend.inspect(
                index_name=index_name,
                alias_name=self._index_config.alias_name,
                expected_chunk_ids=expected_chunk_ids,
            )
        except SearchIndexUnavailableError:
            return indexed_base.model_copy(
                update={
                    "engine_available": False,
                    "engine_version": None,
                    "plugin_verified": None,
                }
            )
        except SearchIndexError as error:
            raise DocumentIndexIntegrityError(
                "Elasticsearch index state could not be inspected."
            ) from error

        if not inspection.index_exists:
            return runtime_base

        verification = evaluate_index_inspection(
            inspection,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=self._index_config.alias_name,
        )
        if not verification.structurally_verified:
            raise DocumentIndexIntegrityError(
                "Physical index conflicts with expected mapping, count, or Child IDs."
            )

        return runtime_base.model_copy(
            update={
                "index_available": True,
                "status": (
                    "INDEXED"
                    if verification.alias_target_verified
                    else "INDEXED_UNPUBLISHED"
                ),
                "indexed_document_count": inspection.document_count,
                "mapping_meta_verified": verification.mapping_meta_verified,
                "document_count_verified": verification.document_count_verified,
                "complete_chunk_id_set_verified": (
                    verification.complete_chunk_id_set_verified
                ),
                "exact_id_smoke_verified": verification.exact_id_smoke_verified,
                "alias_target_verified": verification.alias_target_verified,
            }
        )

    def _load_chunk_set(
        self,
        document_id: str,
        *,
        document_ir_hash: str,
    ) -> tuple[ChunkSet, str]:
        object_key = build_chunk_set_object_key(
            document_id,
            document_ir_hash,
            self._chunk_config.fingerprint,
        )
        try:
            stored = self._chunk_set_store.stat(object_key)
            if stored is None:
                raise DocumentIndexIntegrityError(
                    "Chunk API reported an artifact that is no longer available."
                )
            chunk_set = parse_chunk_set_bytes(
                self._chunk_set_store.read_bytes(object_key)
            )
        except (ChunkSetIntegrityError, ChunkSetStoreError) as error:
            raise DocumentIndexIntegrityError(
                "ChunkSet bytes could not be verified for indexing."
            ) from error
        if (
            chunk_set.document_id != document_id
            or chunk_set.document_ir_hash != document_ir_hash
            or chunk_set.chunk_config_fingerprint != self._chunk_config.fingerprint
        ):
            raise DocumentIndexIntegrityError(
                "ChunkSet identity conflicts with the index audit chain."
            )
        return chunk_set, stored.chunk_set_sha256

    def _load_embedding_set(
        self,
        chunk_set: ChunkSet,
        *,
        chunk_set_hash: str,
    ) -> tuple[EmbeddingSet | None, str | None]:
        object_key = build_embedding_set_object_key(
            chunk_set.document_id,
            chunk_set_hash,
            self._embedding_config.fingerprint,
        )
        try:
            stored = self._embedding_set_store.stat(object_key)
        except EmbeddingSetStoreError as error:
            raise DocumentIndexIntegrityError(
                "EmbeddingSet metadata could not be verified."
            ) from error
        if stored is None:
            return None, None
        try:
            embedding_set = parse_embedding_set_bytes(
                self._embedding_set_store.read_bytes(object_key)
            )
        except (EmbeddingSetIntegrityError, EmbeddingSetStoreError) as error:
            raise DocumentIndexIntegrityError(
                "EmbeddingSet bytes could not be verified."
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
            raise DocumentIndexIntegrityError(
                "EmbeddingSet conflicts with ChunkSet or EmbeddingConfig identity."
            )
        if len(embedding_set.embeddings) != len(chunk_set.children):
            raise DocumentIndexIntegrityError(
                "EmbeddingSet does not contain exactly one vector per Child."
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
                raise DocumentIndexIntegrityError(
                    "EmbeddingSet Child identity conflicts with ChunkSet order."
                )
        return embedding_set, stored.embedding_set_sha256

    def _base_response(
        self,
        *,
        document_id: str,
        source_hash: str,
        source_available: bool,
        parse_available: bool,
        chunk_available: bool,
        document_ir_hash: str | None,
        chunk_set_hash: str | None,
        expected_child_count: int | None,
    ) -> DocumentIndexDetail:
        registry = self._candidate_registry
        embedding = self._embedding_config
        index = self._index_config
        return DocumentIndexDetail(
            document_id=document_id,
            source_hash=source_hash,
            source_available=source_available,
            parse_available=parse_available,
            chunk_available=chunk_available,
            embedding_available=False,
            engine_available=False,
            index_available=False,
            status="NOT_STARTED",
            candidate_gate=EmbeddingCandidateGateDetail(
                registry_version=registry.registry_version,
                fingerprint=registry.fingerprint,
                selection_status=registry.selection_status,
                selected_candidate_id=None,
                gold_dataset_available=registry.gold_dataset_available,
                gold_dataset_status=registry.gold_dataset_status,
                gold_dataset_id=registry.gold_dataset_id,
                gold_dataset_version=registry.gold_dataset_version,
                gold_dataset_fingerprint=registry.gold_dataset_fingerprint,
                selection_eligible=registry.selection_eligible,
                production_candidate_evaluation_completed=(
                    registry.production_candidate_evaluation_completed
                ),
                candidate_model_ids=tuple(
                    candidate.model_id for candidate in registry.candidates
                ),
            ),
            embedding=EmbeddingIdentityDetail(
                config_version=embedding.config_version,
                fingerprint=embedding.fingerprint,
                provider=embedding.provider,
                model_id=embedding.model_id,
                model_revision=embedding.model_revision,
                dimensions=embedding.dimensions,
                distance_metric=embedding.distance_metric,
                normalized=True,
                input_field=embedding.input_field,
                production_model=False,
                semantic_quality_evaluated=False,
            ),
            indexing=IndexingIdentityDetail(
                config_version=index.config_version,
                fingerprint=index.fingerprint,
                engine=index.engine,
                supported_server_major=index.supported_server_major,
                required_plugins=index.required_plugins,
                index_schema_version=index.index_schema_version,
                alias_name=index.alias_name,
                text_analyzer=index.text_analyzer,
                dense_vector_dimensions=index.dense_vector.dimensions,
                dense_vector_similarity=index.dense_vector.similarity,
                hnsw=True,
                retrieval_quality_evaluated=False,
            ),
            document_ir_hash=document_ir_hash,
            chunk_set_hash=chunk_set_hash,
            expected_child_count=expected_child_count,
            production_model=False,
            semantic_quality_evaluated=False,
            retrieval_performed=False,
            retrieval_quality_evaluated=False,
        )


def _strip_sha256(value: str | None) -> str:
    if value is None or not value.startswith("sha256:"):
        raise DocumentIndexIntegrityError(
            "Expected artifact Hash is missing its sha256 prefix."
        )
    return value.removeprefix("sha256:")
