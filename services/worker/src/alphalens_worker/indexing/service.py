"""Build, verify, and atomically publish one versioned Elasticsearch index."""

from typing import Literal

from alphalens_core.embeddings import (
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
    IndexDocument,
    IndexInspection,
    IndexManifest,
    MappingScalar,
    SearchIndexBackend,
    SearchRuntimeInfo,
    build_elasticsearch_index_definition,
    build_index_identity,
    build_physical_index_name,
    canonical_index_manifest_bytes,
    chunk_id_set_sha256,
    evaluate_index_inspection,
    expected_index_mapping_meta,
    index_manifest_sha256,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.context import CanonicalChunkSetResolver, ResolvedChunkSet


class IndexBuildError(RuntimeError):
    """Raised when an index cannot be trusted or safely published."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class DocumentIndexResult(BaseModel):
    """Machine-readable result printed by the explicit indexing CLI."""

    model_config = ConfigDict(frozen=True)

    physical_index_status: Literal["CREATED", "ALREADY_PRESENT"]
    alias_status: Literal["SWITCHED", "ALREADY_CURRENT"]
    index_status: Literal["INDEXED"] = "INDEXED"
    manifest_id: str
    document_id: str
    source_hash: str
    chunk_set_hash: str
    embedding_set_hash: str
    index_manifest_hash: str
    index_identity: str
    index_name: str
    alias_name: str
    engine: Literal["elasticsearch"]
    engine_version: str
    required_plugins: tuple[str, ...]
    index_config_version: str
    index_config_fingerprint: str
    embedding_config_version: str
    embedding_config_fingerprint: str
    expected_document_count: int
    indexed_document_count: int
    plugin_verified: Literal[True] = True
    mapping_meta_verified: Literal[True] = True
    document_count_verified: Literal[True] = True
    complete_chunk_id_set_verified: Literal[True] = True
    exact_id_smoke_verified: Literal[True] = True
    alias_target_verified: Literal[True] = True
    production_model: Literal[False] = False
    semantic_quality_evaluated: Literal[False] = False
    retrieval_performed: Literal[False] = False
    retrieval_quality_evaluated: Literal[False] = False


class DocumentIndexingService:
    """Create one immutable physical index and publish it through an alias."""

    def __init__(
        self,
        *,
        chunk_resolver: CanonicalChunkSetResolver,
        embedding_set_store: EmbeddingSetStore,
        embedding_config: EmbeddingConfig,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._chunk_resolver = chunk_resolver
        self._embedding_set_store = embedding_set_store
        self._embedding_config = embedding_config
        self._index_config = index_config
        self._search_backend = search_backend

    def index(self, manifest_file_name: str) -> DocumentIndexResult:
        """Build or verify one physical index and atomically publish its alias."""

        resolved = self._chunk_resolver.resolve(manifest_file_name)
        embedding_set, embedding_set_hash = self._load_embedding_set(resolved)
        runtime = self._verify_runtime()

        chunk_set = resolved.chunk_set
        chunk_set_hash = resolved.stored_chunk_set.chunk_set_sha256
        index_identity = build_index_identity(
            chunk_set_hash=chunk_set_hash,
            embedding_set_hash=embedding_set_hash,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            index_config_fingerprint=self._index_config.fingerprint,
        )
        index_name = build_physical_index_name(self._index_config, index_identity)
        expected_chunk_ids = tuple(child.chunk_id for child in chunk_set.children)
        mapping_meta = expected_index_mapping_meta(
            index_identity=index_identity,
            chunk_set_hash=chunk_set_hash,
            embedding_set_hash=embedding_set_hash,
            embedding_config_version=self._embedding_config.config_version,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            index_config=self._index_config,
            chunk_ids=expected_chunk_ids,
        )
        initial_inspection = self._search_backend.inspect(
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            expected_chunk_ids=expected_chunk_ids,
        )

        if initial_inspection.index_exists:
            self._require_structural_integrity(
                initial_inspection,
                mapping_meta=mapping_meta,
                expected_chunk_ids=expected_chunk_ids,
            )
            physical_status: Literal["CREATED", "ALREADY_PRESENT"] = "ALREADY_PRESENT"
        else:
            settings, mappings = build_elasticsearch_index_definition(
                config=self._index_config,
                mapping_meta=mapping_meta,
            )
            self._search_backend.create_index(
                index_name=index_name,
                settings=settings,
                mappings=mappings,
            )
            created_inspection = self._search_backend.inspect(
                index_name=index_name,
                alias_name=self._index_config.alias_name,
                expected_chunk_ids=(),
            )
            if (
                not created_inspection.index_exists
                or created_inspection.mapping_meta != mapping_meta
                or created_inspection.document_count != 0
            ):
                raise IndexBuildError(
                    "created_index_mapping_conflict",
                    "New physical index does not match the expected empty mapping identity.",
                )

            documents = self._build_index_documents(
                resolved,
                embedding_set=embedding_set,
            )
            self._search_backend.bulk_index(
                index_name=index_name,
                documents=documents,
                batch_size=self._index_config.bulk_batch_size,
            )
            self._search_backend.refresh(index_name)
            populated_inspection = self._search_backend.inspect(
                index_name=index_name,
                alias_name=self._index_config.alias_name,
                expected_chunk_ids=expected_chunk_ids,
            )
            self._require_structural_integrity(
                populated_inspection,
                mapping_meta=mapping_meta,
                expected_chunk_ids=expected_chunk_ids,
            )
            physical_status = "CREATED"

        alias_was_current = initial_inspection.alias_targets == (index_name,)
        if not alias_was_current:
            self._search_backend.switch_alias(
                alias_name=self._index_config.alias_name,
                index_name=index_name,
            )
        final_inspection = self._search_backend.inspect(
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            expected_chunk_ids=expected_chunk_ids,
        )
        verification = evaluate_index_inspection(
            final_inspection,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=self._index_config.alias_name,
        )
        if not verification.structurally_verified or not verification.alias_target_verified:
            raise IndexBuildError(
                "index_publication_verification_failed",
                "Published index or alias does not match the expected identity.",
            )

        manifest = IndexManifest(
            schema_version="1.0",
            index_identity=index_identity,
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            engine="elasticsearch",
            engine_version=runtime.version,
            required_plugins=self._index_config.required_plugins,
            document_id=chunk_set.document_id,
            source_hash=chunk_set.source_hash,
            document_ir_hash=chunk_set.document_ir_hash,
            chunk_set_hash=chunk_set_hash,
            chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
            embedding_set_hash=embedding_set_hash,
            embedding_config_version=self._embedding_config.config_version,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            index_config_version=self._index_config.config_version,
            index_config_fingerprint=self._index_config.fingerprint,
            chunk_id_set_hash=chunk_id_set_sha256(expected_chunk_ids),
            expected_document_count=len(expected_chunk_ids),
            indexed_document_count=final_inspection.document_count or 0,
            plugin_verified=True,
            mapping_meta_verified=True,
            document_count_verified=True,
            complete_chunk_id_set_verified=True,
            exact_id_smoke_verified=True,
            alias_target_verified=True,
            production_model=False,
            semantic_quality_evaluated=False,
            retrieval_performed=False,
            retrieval_quality_evaluated=False,
        )
        manifest_payload = canonical_index_manifest_bytes(manifest)
        return DocumentIndexResult(
            physical_index_status=physical_status,
            alias_status="ALREADY_CURRENT" if alias_was_current else "SWITCHED",
            manifest_id=resolved.manifest.manifest_id,
            document_id=chunk_set.document_id,
            source_hash=f"sha256:{chunk_set.source_hash}",
            chunk_set_hash=f"sha256:{chunk_set_hash}",
            embedding_set_hash=f"sha256:{embedding_set_hash}",
            index_manifest_hash=f"sha256:{index_manifest_sha256(manifest_payload)}",
            index_identity=index_identity,
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            engine="elasticsearch",
            engine_version=runtime.version,
            required_plugins=self._index_config.required_plugins,
            index_config_version=self._index_config.config_version,
            index_config_fingerprint=self._index_config.fingerprint,
            embedding_config_version=self._embedding_config.config_version,
            embedding_config_fingerprint=self._embedding_config.fingerprint,
            expected_document_count=len(expected_chunk_ids),
            indexed_document_count=final_inspection.document_count or 0,
        )

    def _load_embedding_set(
        self,
        resolved: ResolvedChunkSet,
    ) -> tuple[EmbeddingSet, str]:
        chunk_set = resolved.chunk_set
        chunk_set_hash = resolved.stored_chunk_set.chunk_set_sha256
        object_key = build_embedding_set_object_key(
            chunk_set.document_id,
            chunk_set_hash,
            self._embedding_config.fingerprint,
        )
        try:
            stored_embedding_set = self._embedding_set_store.stat(object_key)
        except EmbeddingSetStoreError as error:
            raise IndexBuildError(
                "embedding_set_integrity_error",
                "EmbeddingSet metadata could not be verified.",
            ) from error
        if stored_embedding_set is None:
            raise IndexBuildError(
                "embedding_set_unavailable",
                "The exact EmbeddingSet must be generated before indexing.",
            )

        try:
            embedding_set = parse_embedding_set_bytes(
                self._embedding_set_store.read_bytes(object_key)
            )
        except (EmbeddingSetIntegrityError, EmbeddingSetStoreError) as error:
            raise IndexBuildError(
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
            raise IndexBuildError(
                "embedding_set_identity_conflict",
                "EmbeddingSet conflicts with ChunkSet or EmbeddingConfig identity.",
            )

        if len(embedding_set.embeddings) != len(chunk_set.children):
            raise IndexBuildError(
                "embedding_set_child_count_conflict",
                "EmbeddingSet must contain exactly one vector per Child.",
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
                raise IndexBuildError(
                    "embedding_set_child_identity_conflict",
                    "EmbeddingSet Child identity does not match ChunkSet order.",
                )
        return embedding_set, stored_embedding_set.embedding_set_sha256

    def _verify_runtime(self) -> SearchRuntimeInfo:
        runtime = self._search_backend.runtime_info()
        if runtime.engine != self._index_config.engine:
            raise IndexBuildError(
                "search_engine_conflict",
                "Configured search engine does not match runtime.",
            )
        if runtime.major_version != self._index_config.supported_server_major:
            raise IndexBuildError(
                "elasticsearch_version_unsupported",
                (
                    f"Elasticsearch major {runtime.major_version} is unsupported; "
                    f"expected {self._index_config.supported_server_major}."
                ),
            )
        missing_plugins = sorted(
            set(self._index_config.required_plugins)
            - set(runtime.installed_plugins)
        )
        if missing_plugins:
            raise IndexBuildError(
                "elasticsearch_plugin_missing",
                f"Required Elasticsearch plugins are missing: {', '.join(missing_plugins)}.",
            )
        return runtime

    def _build_index_documents(
        self,
        resolved: ResolvedChunkSet,
        *,
        embedding_set: EmbeddingSet,
    ) -> tuple[IndexDocument, ...]:
        document = resolved.manifest.document
        chunk_set = resolved.chunk_set
        records_by_chunk = {
            record.chunk_id: record for record in embedding_set.embeddings
        }
        result: list[IndexDocument] = []
        for child in chunk_set.children:
            record = records_by_chunk[child.chunk_id]
            result.append(
                IndexDocument(
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    document_id=chunk_set.document_id,
                    company_code=document.company_code,
                    document_type=document.document_type,
                    published_date=document.published_date.isoformat(),
                    section_path=child.section_path,
                    page_number=child.page_number,
                    content=child.content,
                    contextualized_content=(
                        f"{child.context_prefix}\n{child.content}"
                    ),
                    content_hash=child.content_hash,
                    contextualized_content_hash=(
                        child.contextualized_content_hash
                    ),
                    source_block_ids=child.source_block_ids,
                    chunk_set_hash=embedding_set.chunk_set_hash,
                    embedding_config_fingerprint=(
                        embedding_set.embedding_config_fingerprint
                    ),
                    index_config_fingerprint=self._index_config.fingerprint,
                    dense_vector=record.vector,
                )
            )
        return tuple(result)

    def _require_structural_integrity(
        self,
        inspection: IndexInspection,
        *,
        mapping_meta: dict[str, MappingScalar],
        expected_chunk_ids: tuple[str, ...],
    ) -> None:
        verification = evaluate_index_inspection(
            inspection,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=self._index_config.alias_name,
        )
        if not verification.mapping_meta_verified:
            raise IndexBuildError(
                "index_mapping_meta_conflict",
                "Physical index mapping metadata conflicts with expected identity.",
            )
        if not verification.document_count_verified:
            raise IndexBuildError(
                "index_document_count_conflict",
                "Physical index document count does not match Child count.",
            )
        if not verification.complete_chunk_id_set_verified:
            raise IndexBuildError(
                "index_chunk_id_set_conflict",
                "Physical index does not contain the complete exact Child ID set.",
            )
        if not verification.exact_id_smoke_verified:
            raise IndexBuildError(
                "index_exact_id_smoke_failed",
                "Physical index exact-ID smoke check failed.",
            )
