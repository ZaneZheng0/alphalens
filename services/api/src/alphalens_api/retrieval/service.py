"""Cross-validate M10 artifacts and project frozen retrieval Debug replay."""

from pathlib import Path
from typing import Literal, cast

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
    AggregateRetrievalMetrics,
    CaseRetrievalMetrics,
    FoundationEmbeddingCorpusManifest,
    FoundationIndexReport,
    GoldDataset,
    HybridRetrievalConfig,
    HybridRetrievalFoundationReport,
    HybridStrategyEvaluation,
    QwenFoundationEmbeddingConfig,
    RankedRetrievalResult,
    RrfResultTrace,
    evaluate_case,
    expected_foundation_index_mapping_meta,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
    load_gold_dataset,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    validate_dataset_temporal_corpus,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_embedding_manifest,
    validate_foundation_index_report,
    validate_hybrid_retrieval_report_config,
    validate_rrf_case,
)

from alphalens_api.evaluations.schemas import RetrievalMetricDetail
from alphalens_api.retrieval.schemas import (
    HybridRetrievalArtifactDetail,
    HybridRetrievalCapabilityBoundaryDetail,
    HybridRetrievalCaseSummaryDetail,
    HybridRetrievalDecisionDetail,
    HybridRetrievalFoundationDetail,
    HybridRetrievalGateDetail,
    HybridRetrievalObservationDetail,
    HybridRetrievalParameterDetail,
    HybridRetrievalSourceDetail,
    HybridRetrievalStrategyDetail,
    RetrievalDebugCapabilityBoundaryDetail,
    RetrievalDebugCaseDetail,
    RetrievalDebugContributionDetail,
    RetrievalDebugLaneDetail,
    RetrievalDebugQueryDetail,
    RetrievalDebugResultDetail,
    RetrievalDebugSourceSpanDetail,
    RetrievalDebugTimingDetail,
)


class HybridRetrievalAuditError(RuntimeError):
    """Fail-closed public M10 audit error."""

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


class HybridRetrievalAuditService:
    """Serve M10 only after artifact, metric, and live Alias validation."""

    def __init__(
        self,
        *,
        retrieval_config_path: Path,
        retrieval_report_path: Path,
        selection_config_path: Path,
        selection_report_path: Path,
        foundation_embedding_config_path: Path,
        foundation_embedding_manifest_path: Path,
        foundation_index_report_path: Path,
        corpus_path: Path,
        batch_report_path: Path,
        dataset_path: Path,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._retrieval_config_path = retrieval_config_path
        self._retrieval_report_path = retrieval_report_path
        self._selection_config_path = selection_config_path
        self._selection_report_path = selection_report_path
        self._foundation_embedding_config_path = (
            foundation_embedding_config_path
        )
        self._foundation_embedding_manifest_path = (
            foundation_embedding_manifest_path
        )
        self._foundation_index_report_path = foundation_index_report_path
        self._corpus_path = corpus_path
        self._batch_report_path = batch_report_path
        self._dataset_path = dataset_path
        self._index_config = index_config
        self._search_backend = search_backend

    def get_foundation(self) -> HybridRetrievalFoundationDetail:
        config, report, dataset, source_count, child_count = (
            self._load_and_validate()
        )
        strategies = (
            self._strategy_detail(report.strategies[0]),
            self._strategy_detail(report.strategies[1]),
            self._strategy_detail(report.strategies[2]),
        )
        development_count = sum(
            case.split == "development" for case in dataset.cases
        )
        held_out_count = sum(
            case.split == "held_out" for case in dataset.cases
        )
        cases = tuple(
            HybridRetrievalCaseSummaryDetail(
                case_id=report_case.query.case_id,
                question=report_case.query.raw_query,
                language=report_case.query.language,
                query_type=report_case.query.query_type,
                split=cast(
                    Literal["development", "held_out"],
                    dataset_case.split,
                ),
                company_code=(
                    report_case.query.filters.company_codes[0]
                ),
                rrf_first_relevant_rank=(
                    report_case.rrf.first_relevant_rank
                ),
                rrf_first_hard_negative_rank=(
                    report_case.rrf.first_hard_negative_rank
                ),
                rrf_failure_codes=report_case.rrf.failure_codes,
            )
            for dataset_case, report_case in zip(
                dataset.cases,
                report.cases,
                strict=True,
            )
        )
        return HybridRetrievalFoundationDetail(
            status="HYBRID_RETRIEVAL_EVALUATED",
            artifact=HybridRetrievalArtifactDetail(
                report_version=report.report_version,
                report_fingerprint=report.fingerprint,
                run_id=report.run_id,
                executed_on=report.executed_on,
                experiment_commit=report.experiment_commit,
                config_version=config.config_version,
                config_fingerprint=config.fingerprint,
            ),
            source=HybridRetrievalSourceDetail(
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                dataset_fingerprint=dataset.fingerprint,
                corpus_id=config.corpus.corpus_id,
                corpus_version=config.corpus.corpus_version,
                corpus_fingerprint=config.corpus.corpus_fingerprint,
                split_policy="company_event_chain_isolated_v1",
                source_document_count=source_count,
                indexed_child_count=child_count,
                case_count=len(dataset.cases),
                development_case_count=development_count,
                held_out_case_count=held_out_count,
                index_name=config.index.index_name,
                alias_name=config.index.alias_name,
                index_identity=config.index.index_identity,
            ),
            parameters=HybridRetrievalParameterDetail(
                bm25_fields=config.bm25.fields,
                bm25_top_k=config.bm25.top_k,
                dense_top_k=config.dense.top_k,
                dense_num_candidates=config.dense.num_candidates,
                dense_dimensions=config.dense.dimensions,
                rrf_rank_constant=config.rrf.rank_constant,
                rrf_bm25_weight=config.rrf.bm25_weight,
                rrf_dense_weight=config.rrf.dense_weight,
                rrf_top_k=config.rrf.top_k,
                metadata_filter_fields=(
                    "company_code",
                    "document_id",
                    "document_type",
                    "published_date",
                ),
            ),
            strategies=strategies,
            gate=HybridRetrievalGateDetail(
                passed=report.gate.passed,
                better_single_lane=report.gate.better_single_lane,
                better_single_lane_recall_at_10=(
                    report.gate.better_single_lane_recall_at_10
                ),
                rrf_held_out_chinese_recall_at_10=(
                    report.gate.rrf_held_out_chinese_recall_at_10
                ),
                failure_reasons=report.gate.failure_reasons,
            ),
            decision=HybridRetrievalDecisionDetail(
                status=report.decision.status,
                recommended_strategy=(
                    report.decision.recommended_strategy
                ),
                reranker_next=True,
                rationale=report.decision.rationale,
            ),
            observation=HybridRetrievalObservationDetail(
                maximum_query_tokens=(
                    report.observation.maximum_query_tokens
                ),
                truncated_query_count=0,
                total_query_embedding_seconds=(
                    report.observation.total_query_embedding_seconds
                ),
                total_bm25_wall_seconds=(
                    report.observation.total_bm25_wall_seconds
                ),
                total_dense_wall_seconds=(
                    report.observation.total_dense_wall_seconds
                ),
                total_fusion_seconds=(
                    report.observation.total_fusion_seconds
                ),
            ),
            cases=cases,
            capability_boundary=(
                HybridRetrievalCapabilityBoundaryDetail(
                    real_index_retrieval_evaluated=True,
                    hybrid_retrieval_evaluated=True,
                    rrf_evaluated=True,
                    debug_replay_available=True,
                    live_query_api_available=False,
                    product_retrieval_available=False,
                    answer_path_enabled=False,
                    reranker_evaluated=False,
                    production_approved=False,
                    retrieval_quality_claimable=False,
                )
            ),
            limitations=report.limitations,
        )

    def get_case(self, case_id: str) -> RetrievalDebugCaseDetail:
        _, report, _, _, _ = self._load_and_validate()
        case = next(
            (
                item
                for item in report.cases
                if item.query.case_id == case_id
            ),
            None,
        )
        if case is None:
            raise HybridRetrievalAuditError(
                code="retrieval_debug_case_not_found",
                public_message="指定的冻结 Retrieval Debug Case 不存在。",
                status_code=404,
            )
        trace_by_chunk = {
            item.chunk_id: item for item in case.rrf_trace
        }
        lanes = (
            self._lane_detail(
                "bm25",
                case.bm25,
                trace_by_chunk={},
            ),
            self._lane_detail(
                "dense",
                case.dense,
                trace_by_chunk={},
            ),
            self._lane_detail(
                "rrf",
                case.rrf,
                trace_by_chunk=trace_by_chunk,
            ),
        )
        filters = case.query.filters
        timing = case.timing
        return RetrievalDebugCaseDetail(
            status="FROZEN_RETRIEVAL_REPLAY",
            report_run_id=report.run_id,
            report_fingerprint=report.fingerprint,
            index_alias=report.index.alias_name,
            query=RetrievalDebugQueryDetail(
                case_id=case.query.case_id,
                raw_query=case.query.raw_query,
                normalized_query=case.query.normalized_query,
                language=case.query.language,
                query_type=case.query.query_type,
                company_codes=filters.company_codes,
                document_ids=filters.document_ids,
                document_types=filters.document_types,
                published_from=filters.published_from,
                published_to=filters.published_to,
                route=case.query.route,
            ),
            query_token_count=case.query_token_count,
            timing=RetrievalDebugTimingDetail(
                query_embedding_milliseconds=(
                    timing.query_embedding_milliseconds
                ),
                bm25_wall_milliseconds=timing.bm25_wall_milliseconds,
                bm25_engine_milliseconds=(
                    timing.bm25_engine_milliseconds
                ),
                dense_wall_milliseconds=timing.dense_wall_milliseconds,
                dense_engine_milliseconds=(
                    timing.dense_engine_milliseconds
                ),
                fusion_milliseconds=timing.fusion_milliseconds,
            ),
            lanes=lanes,
            capability_boundary=RetrievalDebugCapabilityBoundaryDetail(
                execution_mode="frozen_real_index_replay",
                real_index_evaluation_run=True,
                live_query_executed=False,
                model_loaded_in_api=False,
                answer_path_enabled=False,
                reranker_evaluated=False,
            ),
        )

    def _load_and_validate(
        self,
    ) -> tuple[
        HybridRetrievalConfig,
        HybridRetrievalFoundationReport,
        GoldDataset,
        int,
        int,
    ]:
        try:
            config = load_hybrid_retrieval_config(
                self._retrieval_config_path
            )
            report = load_hybrid_retrieval_report(
                self._retrieval_report_path
            )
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
                self._foundation_embedding_manifest_path
            )
            index_report = load_foundation_index_report(
                self._foundation_index_report_path
            )
            corpus = load_temporal_corpus(self._corpus_path)
            batch_report = load_temporal_batch_report(
                self._batch_report_path
            )
            validate_temporal_batch_report(batch_report, corpus=corpus)
            dataset = load_gold_dataset(self._dataset_path)
            validate_dataset_temporal_corpus(dataset, corpus=corpus)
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
            validate_hybrid_retrieval_report_config(report, config)
        except (OSError, RuntimeError, ValueError) as error:
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_artifact_error",
                public_message="M10 配置、报告或上游冻结制品无法验证。",
            ) from error

        if (
            config.dataset.dataset_id != dataset.dataset_id
            or config.dataset.dataset_version != dataset.dataset_version
            or config.dataset.dataset_fingerprint != dataset.fingerprint
            or config.corpus.corpus_id != corpus.corpus_id
            or config.corpus.corpus_version != corpus.corpus_version
            or config.corpus.corpus_fingerprint != corpus.fingerprint
            or config.selection.config_fingerprint
            != selection_config.fingerprint
            or config.selection.report_fingerprint
            != selection_report.fingerprint
            or config.selection.run_id != selection_report.run_id
            or config.embedding.config_fingerprint
            != embedding_config.fingerprint
            or config.embedding.runtime_fingerprint
            != embedding_config.runtime_fingerprint
            or config.index.report_fingerprint != index_report.fingerprint
            or config.index.index_identity != index_report.index_identity
            or config.index.index_name != index_report.index_name
            or config.index.alias_name != index_report.alias_name
            or config.index.index_config_fingerprint
            != self._index_config.fingerprint
            or tuple(case.query.case_id for case in report.cases)
            != tuple(case.case_id for case in dataset.cases)
        ):
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_identity_drift",
                public_message="M10 Dataset、Corpus、Index 或实验身份发生漂移。",
            )
        self._validate_cases(
            report=report,
            dataset=dataset,
            config=config,
        )
        self._validate_live_index(
            config=config,
            embedding_config=embedding_config,
            embedding_manifest=embedding_manifest,
            index_report=index_report,
        )
        return (
            config,
            report,
            dataset,
            index_report.source_document_count,
            index_report.indexed_child_count,
        )

    @staticmethod
    def _validate_cases(
        *,
        report: HybridRetrievalFoundationReport,
        dataset: GoldDataset,
        config: HybridRetrievalConfig,
    ) -> None:
        company_by_document = {
            source.document_id: source.company_code
            for source in dataset.source_documents
        }
        for dataset_case, report_case in zip(
            dataset.cases,
            report.cases,
            strict=True,
        ):
            if (
                report_case.query.raw_query != dataset_case.question
                or report_case.query.language != dataset_case.language
                or report_case.query.query_type
                != dataset_case.query_type
                or report_case.query.filters.company_codes
                != dataset_case.query_filters.company_codes
            ):
                raise HybridRetrievalAuditError(
                    code="hybrid_retrieval_case_drift",
                    public_message="M10 QueryBundle 与冻结 Dataset 不一致。",
                )
            for strategy in ("bm25", "dense", "rrf"):
                metrics = getattr(report_case, strategy)
                if evaluate_case(dataset_case, metrics.results) != metrics:
                    raise HybridRetrievalAuditError(
                        code="hybrid_retrieval_metric_drift",
                        public_message="M10 逐 Case 指标无法由稳定标签复算。",
                    )
                for result in metrics.results:
                    expected_company = company_by_document.get(
                        result.document_id
                    )
                    if (
                        expected_company is None
                        or result.company_code != expected_company
                        or result.company_code
                        not in dataset_case.query_filters.company_codes
                    ):
                        raise HybridRetrievalAuditError(
                            code="hybrid_retrieval_filter_drift",
                            public_message="M10 检索结果越过了冻结 Metadata Filter。",
                        )
            try:
                validate_rrf_case(report_case, config=config)
            except ValueError as error:
                raise HybridRetrievalAuditError(
                    code="hybrid_retrieval_rrf_drift",
                    public_message="M10 RRF 排名或贡献无法由两路结果复算。",
                ) from error

    def _validate_live_index(
        self,
        *,
        config: HybridRetrievalConfig,
        embedding_config: QwenFoundationEmbeddingConfig,
        embedding_manifest: FoundationEmbeddingCorpusManifest,
        index_report: FoundationIndexReport,
    ) -> None:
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
        try:
            runtime = self._search_backend.runtime_info()
            inspection = self._search_backend.inspect(
                index_name=config.index.index_name,
                alias_name=config.index.alias_name,
                expected_chunk_ids=(),
            )
        except SearchIndexUnavailableError as error:
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_search_unavailable",
                public_message="Elasticsearch 暂时不可用, 无法复核 M10 Alias。",
                status_code=503,
            ) from error
        except SearchIndexError as error:
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_search_integrity_error",
                public_message="Elasticsearch 运行时身份无法验证。",
            ) from error
        if (
            runtime.engine != self._index_config.engine
            or runtime.major_version
            != self._index_config.supported_server_major
            or set(self._index_config.required_plugins)
            - set(runtime.installed_plugins)
            or build_physical_index_name(
                self._index_config,
                config.index.index_identity,
            )
            != config.index.index_name
            or not inspection.index_exists
            or inspection.mapping_meta != mapping_meta
            or inspection.document_count
            != index_report.indexed_child_count
            or inspection.alias_targets != (config.index.index_name,)
        ):
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_live_state_drift",
                public_message="M10 所属物理索引、文档数或 Alias 已发生漂移。",
            )

    @staticmethod
    def _strategy_detail(
        strategy: HybridStrategyEvaluation,
    ) -> HybridRetrievalStrategyDetail:
        chinese = next(
            (
                item.metrics.recall_at_10
                for item in strategy.held_out_slices
                if item.dimension == "language"
                and item.value == "zh-CN"
            ),
            0,
        )
        return HybridRetrievalStrategyDetail(
            strategy=strategy.strategy,
            development=_metric_detail(strategy.development),
            held_out=_metric_detail(strategy.held_out),
            held_out_chinese_recall_at_10=chinese,
        )

    @staticmethod
    def _lane_detail(
        strategy: Literal["bm25", "dense", "rrf"],
        metrics: CaseRetrievalMetrics,
        *,
        trace_by_chunk: dict[str, RrfResultTrace],
    ) -> RetrievalDebugLaneDetail:
        results = tuple(
            _debug_result(
                result,
                trace=trace_by_chunk.get(result.chunk_id),
            )
            for result in metrics.results
        )
        return RetrievalDebugLaneDetail(
            strategy=strategy,
            metrics=_case_metric_detail(metrics),
            results=results,
        )


def _metric_detail(
    metrics: AggregateRetrievalMetrics,
) -> RetrievalMetricDetail:
    return RetrievalMetricDetail(
        case_count=metrics.case_count,
        recall_at_5=metrics.recall_at_5,
        recall_at_10=metrics.recall_at_10,
        mrr=metrics.mrr,
        ndcg_at_10=metrics.ndcg_at_10,
        hard_negative_case_count=metrics.hard_negative_case_count,
        hard_negative_outrank_rate=metrics.hard_negative_outrank_rate,
        zero_hit_case_count=metrics.zero_hit_case_count,
        failure_case_count=metrics.failure_case_count,
    )


def _case_metric_detail(
    metrics: CaseRetrievalMetrics,
) -> RetrievalMetricDetail:
    hard_negative_count = (
        1
        if metrics.hard_negative_outranked_positive is not None
        else 0
    )
    hard_negative_rate = (
        float(metrics.hard_negative_outranked_positive)
        if metrics.hard_negative_outranked_positive is not None
        else None
    )
    return RetrievalMetricDetail(
        case_count=1,
        recall_at_5=metrics.recall_at_5,
        recall_at_10=metrics.recall_at_10,
        mrr=metrics.reciprocal_rank,
        ndcg_at_10=metrics.ndcg_at_10,
        hard_negative_case_count=hard_negative_count,
        hard_negative_outrank_rate=hard_negative_rate,
        zero_hit_case_count=int(metrics.first_relevant_rank is None),
        failure_case_count=int(bool(metrics.failure_codes)),
    )


def _debug_result(
    result: RankedRetrievalResult,
    *,
    trace: RrfResultTrace | None,
) -> RetrievalDebugResultDetail:
    return RetrievalDebugResultDetail(
        rank=result.rank,
        score=result.score,
        chunk_id=result.chunk_id,
        parent_chunk_id=result.parent_chunk_id,
        document_id=result.document_id,
        company_code=result.company_code,
        page_number=result.page_number,
        section_path=result.section_path,
        content_excerpt=result.content_excerpt,
        source_spans=tuple(
            RetrievalDebugSourceSpanDetail(
                block_id=span.block_id,
                page_index=span.page_index,
                page_number=span.page_number,
                start_char=span.start_char,
                end_char=span.end_char,
            )
            for span in result.source_spans
        ),
        contributions=(
            tuple(
                RetrievalDebugContributionDetail(
                    source=item.source,
                    source_rank=item.source_rank,
                    source_score=item.source_score,
                    weight=item.weight,
                    contribution=item.contribution,
                )
                for item in trace.contributions
            )
            if trace is not None
            else ()
        ),
    )
