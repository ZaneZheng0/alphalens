"""Cross-validate committed M9 artifacts and live Elasticsearch state."""

from pathlib import Path

from alphalens_core.indexing import (
    IndexConfig,
    SearchIndexBackend,
    SearchIndexError,
    SearchIndexUnavailableError,
    build_physical_index_name,
)
from alphalens_core.temporal import (
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    EmbeddingSelectionError,
    IndexFoundationError,
    expected_foundation_index_mapping_meta,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_embedding_manifest,
    validate_foundation_index_report,
)

from alphalens_api.indexes.schemas import (
    IndexFoundationArtifactDetail,
    IndexFoundationCapabilityBoundaryDetail,
    IndexFoundationDetail,
    IndexFoundationModelDetail,
    IndexFoundationRuntimeDetail,
    IndexFoundationSourceDetail,
    IndexFoundationVerificationDetail,
)


class IndexFoundationAuditError(RuntimeError):
    """Fail-closed public M9 audit error."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        status_code: int = 500,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.status_code = status_code


class IndexFoundationAuditService:
    """Project verified M9 artifacts plus current Alias state."""

    def __init__(
        self,
        *,
        selection_config_path: Path,
        selection_report_path: Path,
        foundation_embedding_config_path: Path,
        embedding_manifest_path: Path,
        index_config: IndexConfig,
        index_report_path: Path,
        corpus_path: Path,
        batch_report_path: Path,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._selection_config_path = selection_config_path
        self._selection_report_path = selection_report_path
        self._foundation_embedding_config_path = (
            foundation_embedding_config_path
        )
        self._embedding_manifest_path = embedding_manifest_path
        self._index_config = index_config
        self._index_report_path = index_report_path
        self._corpus_path = corpus_path
        self._batch_report_path = batch_report_path
        self._search_backend = search_backend

    def get_foundation(self) -> IndexFoundationDetail:
        try:
            selection_config = load_embedding_selection_config(
                self._selection_config_path
            )
            selection_report = load_embedding_selection_report(
                self._selection_report_path
            )
            validate_embedding_selection_report_config(
                selection_report,
                selection_config,
            )
            embedding_config = load_foundation_embedding_config(
                self._foundation_embedding_config_path
            )
            validate_foundation_embedding_config(
                embedding_config,
                selection_config=selection_config,
                selection_report=selection_report,
            )
            embedding_manifest = load_foundation_embedding_manifest(
                self._embedding_manifest_path
            )
            index_report = load_foundation_index_report(
                self._index_report_path
            )
            corpus = load_temporal_corpus(self._corpus_path)
            batch_report = load_temporal_batch_report(
                self._batch_report_path
            )
            validate_temporal_batch_report(batch_report, corpus=corpus)
        except (
            EmbeddingSelectionError,
            IndexFoundationError,
            OSError,
            ValueError,
        ) as error:
            raise IndexFoundationAuditError(
                code="foundation_index_artifact_error",
                public_message="M9 配置、报告或上游冻结制品无法验证。",
            ) from error

        try:
            validate_foundation_embedding_manifest(
                embedding_manifest,
                embedding_config=embedding_config,
                corpus=corpus,
                batch_report=batch_report,
            )
            validate_foundation_index_report(
                index_report,
                embedding_config=embedding_config,
                embedding_manifest=embedding_manifest,
                index_config=self._index_config,
            )
            expected_index_name = build_physical_index_name(
                self._index_config,
                index_report.index_identity,
            )
            if (
                index_report.index_name != expected_index_name
                or self._index_config.config_version
                != "elasticsearch-filings-foundation-v1"
                or self._index_config.alias_name
                != "alphalens_filings_foundation_current"
            ):
                raise ValueError("M9 index identity or committed config drifted")
            mapping_meta = expected_foundation_index_mapping_meta(
                report_selection=embedding_config.selection,
                corpus=embedding_config.corpus,
                embedding_config=embedding_config,
                embedding_manifest=embedding_manifest,
                index_config=self._index_config,
                index_identity=index_report.index_identity,
                complete_chunk_id_set_hash=(
                    index_report.complete_chunk_id_set_hash
                ),
            )
        except (IndexFoundationError, ValueError) as error:
            raise IndexFoundationAuditError(
                code="foundation_index_identity_drift",
                public_message="M9 Embedding、Corpus 或 Index 身份发生漂移。",
            ) from error

        try:
            runtime = self._search_backend.runtime_info()
            missing_plugins = sorted(
                set(self._index_config.required_plugins)
                - set(runtime.installed_plugins)
            )
            if (
                runtime.engine != self._index_config.engine
                or runtime.major_version
                != self._index_config.supported_server_major
                or missing_plugins
            ):
                raise SearchIndexError(
                    "Elasticsearch runtime or plugin identity drifted."
                )
            inspection = self._search_backend.inspect(
                index_name=index_report.index_name,
                alias_name=index_report.alias_name,
                expected_chunk_ids=(),
            )
        except SearchIndexUnavailableError as error:
            raise IndexFoundationAuditError(
                code="foundation_index_search_unavailable",
                public_message="Elasticsearch 暂时不可用, 无法复核 M9 Alias。",
                status_code=503,
            ) from error
        except SearchIndexError as error:
            raise IndexFoundationAuditError(
                code="foundation_index_search_integrity_error",
                public_message="Elasticsearch 运行时身份无法验证。",
            ) from error

        if (
            not inspection.index_exists
            or inspection.mapping_meta != mapping_meta
            or inspection.document_count
            != index_report.indexed_child_count
            or inspection.alias_targets != (index_report.index_name,)
        ):
            raise IndexFoundationAuditError(
                code="foundation_index_live_state_drift",
                public_message="M9 物理索引、文档数或 Alias 与发布报告不一致。",
            )

        development_count = sum(
            artifact.split == "development"
            for artifact in embedding_manifest.artifacts
        )
        held_out_count = sum(
            artifact.split == "held_out"
            for artifact in embedding_manifest.artifacts
        )
        return IndexFoundationDetail(
            status="FOUNDATION_INDEX_PUBLISHED",
            artifact=IndexFoundationArtifactDetail(
                embedding_manifest_version=(
                    embedding_manifest.manifest_version
                ),
                embedding_manifest_fingerprint=(
                    embedding_manifest.fingerprint
                ),
                embedding_manifest_generated_on=(
                    embedding_manifest.generated_on
                ),
                index_report_version=index_report.report_version,
                index_report_fingerprint=index_report.fingerprint,
                index_published_on=index_report.published_on,
            ),
            model=IndexFoundationModelDetail(
                candidate_id=embedding_config.candidate_id,
                model_id=embedding_config.model_id,
                model_revision=embedding_config.model_revision,
                tokenizer_revision=embedding_config.tokenizer_revision,
                runtime_fingerprint=embedding_config.runtime_fingerprint,
                provider=embedding_config.provider,
                execution_provider=embedding_config.execution_provider,
                quantization=embedding_config.quantization,
                pooling=embedding_config.pooling,
                dimensions=embedding_config.dimensions,
                normalized=embedding_config.normalized,
                selected_for_indexing=True,
            ),
            source=IndexFoundationSourceDetail(
                corpus_id=corpus.corpus_id,
                corpus_version=corpus.corpus_version,
                corpus_fingerprint=corpus.fingerprint,
                company_count=embedding_manifest.company_count,
                source_document_count=embedding_manifest.document_count,
                indexed_child_count=embedding_manifest.child_count,
                development_document_count=development_count,
                held_out_document_count=held_out_count,
            ),
            runtime=IndexFoundationRuntimeDetail(
                engine="elasticsearch",
                engine_version=runtime.version,
                index_name=index_report.index_name,
                alias_name=index_report.alias_name,
                index_identity=index_report.index_identity,
                analyzer=self._index_config.text_analyzer,
                similarity=self._index_config.dense_vector.similarity,
                vector_dimensions=(
                    self._index_config.dense_vector.dimensions
                ),
                hnsw_m=self._index_config.dense_vector.m,
                hnsw_ef_construction=(
                    self._index_config.dense_vector.ef_construction
                ),
                required_plugins=self._index_config.required_plugins,
            ),
            verification=IndexFoundationVerificationDetail(
                runtime_plugin_verified=True,
                report_mapping_meta_verified=(
                    index_report.mapping_meta_verified
                ),
                report_document_count_verified=(
                    index_report.document_count_verified
                ),
                report_complete_chunk_id_set_verified=(
                    index_report.complete_chunk_id_set_verified
                ),
                report_exact_id_smoke_verified=(
                    index_report.exact_id_smoke_verified
                ),
                live_mapping_meta_verified=True,
                live_document_count_verified=True,
                live_alias_target_verified=True,
            ),
            capability_boundary=IndexFoundationCapabilityBoundaryDetail(
                selected_model_indexed=True,
                product_retrieval_available=False,
                hybrid_retrieval_available=False,
                rrf_available=False,
                reranker_evaluated=False,
                production_approved=False,
                retrieval_quality_claimable=False,
                answer_generation_available=False,
            ),
            limitations=index_report.limitations,
        )
