"""Cross-validate M11 artifacts and project frozen reranker replay."""

from pathlib import Path
from typing import Literal, Protocol, cast

from alphalens_eval import (
    AggregateRetrievalMetrics,
    CaseRetrievalMetrics,
    GoldDataset,
    HybridCaseEvaluation,
    HybridRetrievalFoundationReport,
    RerankerCandidateEvaluation,
    RerankerCaseEvaluation,
    RerankerSelectionConfig,
    RerankerSelectionReport,
    evaluate_case,
    load_gold_dataset,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    load_reranker_selection_config,
    load_reranker_selection_report,
    validate_hybrid_retrieval_report_config,
    validate_reranker_selection_report_config,
)

from alphalens_api.evaluations.schemas import RetrievalMetricDetail
from alphalens_api.rerankers.schemas import (
    RerankerArtifactDetail,
    RerankerCandidateDetail,
    RerankerCapabilityBoundaryDetail,
    RerankerCaseCandidateSummaryDetail,
    RerankerCaseSummaryDetail,
    RerankerDebugCapabilityBoundaryDetail,
    RerankerDebugCaseDetail,
    RerankerDebugLaneDetail,
    RerankerDebugResultDetail,
    RerankerDecisionDetail,
    RerankerObservationDetail,
    RerankerPolicyDetail,
    RerankerRuntimeProfileDetail,
    RerankerSelectionFoundationDetail,
    RerankerSourceDetail,
)
from alphalens_api.retrieval.schemas import (
    HybridRetrievalFoundationDetail,
    RetrievalDebugQueryDetail,
    RetrievalDebugSourceSpanDetail,
)
from alphalens_api.retrieval.service import HybridRetrievalAuditError

RerankerCandidateId = Literal[
    "bge-reranker-v2-m3",
    "qwen3-reranker-0.6b",
]


class RerankerSelectionAuditError(RuntimeError):
    """Fail-closed public M11 audit error."""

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


class HybridFoundationVerifier(Protocol):
    def get_foundation(self) -> HybridRetrievalFoundationDetail: ...


class RerankerSelectionAuditService:
    """Serve M11 only after M10, labels, metrics, and decision validate."""

    def __init__(
        self,
        *,
        config_path: Path,
        report_path: Path,
        hybrid_config_path: Path,
        hybrid_report_path: Path,
        dataset_path: Path,
        hybrid_verifier: HybridFoundationVerifier,
    ) -> None:
        self._config_path = config_path
        self._report_path = report_path
        self._hybrid_config_path = hybrid_config_path
        self._hybrid_report_path = hybrid_report_path
        self._dataset_path = dataset_path
        self._hybrid_verifier = hybrid_verifier

    def get_foundation(self) -> RerankerSelectionFoundationDetail:
        (
            config,
            report,
            hybrid_report,
            dataset,
            hybrid_detail,
        ) = self._load_and_validate()
        candidates = _validated_candidates(report)
        candidate_cases = _candidate_case_index(report)
        split_by_id: dict[
            str,
            Literal["development", "held_out"],
        ] = {
            case.case_id: cast(
                Literal["development", "held_out"],
                case.split,
            )
            for case in dataset.cases
        }
        cases = tuple(
            RerankerCaseSummaryDetail(
                case_id=hybrid_case.query.case_id,
                question=hybrid_case.query.raw_query,
                language=hybrid_case.query.language,
                query_type=hybrid_case.query.query_type,
                split=split_by_id[hybrid_case.query.case_id],
                company_code=hybrid_case.query.filters.company_codes[0],
                rrf_first_relevant_rank=(
                    hybrid_case.rrf.first_relevant_rank
                ),
                candidates=(
                    _case_candidate_summary(
                        candidates[0],
                        candidate_cases=candidate_cases,
                        case_id=hybrid_case.query.case_id,
                    ),
                    _case_candidate_summary(
                        candidates[1],
                        candidate_cases=candidate_cases,
                        case_id=hybrid_case.query.case_id,
                    ),
                ),
            )
            for hybrid_case in hybrid_report.cases
        )
        return RerankerSelectionFoundationDetail(
            status="RERANKER_SELECTION_RECORDED",
            artifact=RerankerArtifactDetail(
                report_version=report.report_version,
                report_fingerprint=report.fingerprint,
                run_id=report.run_id,
                executed_on=report.executed_on,
                experiment_commit=report.experiment_commit,
                config_version=config.config_version,
                config_fingerprint=config.fingerprint,
            ),
            source=RerankerSourceDetail(
                dataset_id=config.dataset.dataset_id,
                dataset_version=config.dataset.dataset_version,
                dataset_fingerprint=config.dataset.dataset_fingerprint,
                corpus_id=config.corpus.corpus_id,
                corpus_version=config.corpus.corpus_version,
                corpus_fingerprint=config.corpus.corpus_fingerprint,
                case_count=len(dataset.cases),
                development_case_count=sum(
                    case.split == "development" for case in dataset.cases
                ),
                held_out_case_count=sum(
                    case.split == "held_out" for case in dataset.cases
                ),
                candidate_pool_strategy=(
                    config.hybrid.candidate_pool_strategy
                ),
                candidate_pool_size=config.hybrid.candidate_pool_size,
                hybrid_report_fingerprint=(
                    config.hybrid.report_fingerprint
                ),
                hybrid_run_id=config.hybrid.run_id,
                index_name=hybrid_detail.source.index_name,
                alias_name=hybrid_detail.source.alias_name,
            ),
            runtime_profile=RerankerRuntimeProfileDetail(
                backend=config.runtime.backend,
                execution_provider=config.runtime.execution_provider,
                quantization=config.runtime.quantization,
                target_isa_profile=config.runtime.target_isa_profile,
                maximum_input_tokens=config.runtime.max_length,
                batch_size=config.runtime.batch_size,
                rerank_top_k=config.runtime.rerank_top_k,
                final_top_k=config.runtime.final_top_k,
            ),
            baseline_rrf=_metric_detail(
                config.hybrid.baseline_held_out
            ),
            candidates=(
                self._candidate_detail(
                    config=config,
                    report=report,
                    candidate=candidates[0],
                ),
                self._candidate_detail(
                    config=config,
                    report=report,
                    candidate=candidates[1],
                ),
            ),
            policy=RerankerPolicyDetail(
                primary_metric=config.selection_policy.primary_metric,
                require_recall_at_10_gte_rrf_baseline=(
                    config.selection_policy
                    .require_recall_at_10_gte_rrf_baseline
                ),
                require_ndcg_at_10_gte_rrf_baseline=(
                    config.selection_policy
                    .require_ndcg_at_10_gte_rrf_baseline
                ),
                maximum_held_out_zero_hit_case_count=(
                    config.selection_policy
                    .maximum_held_out_zero_hit_case_count
                ),
                maximum_held_out_hard_negative_outrank_rate=(
                    config.selection_policy
                    .maximum_held_out_hard_negative_outrank_rate
                ),
                minimum_held_out_zh_recall_at_10=(
                    config.selection_policy
                    .minimum_held_out_zh_recall_at_10
                ),
                tie_breakers=config.selection_policy.tie_breakers,
            ),
            decision=RerankerDecisionDetail(
                status=report.decision.status,
                selected_candidate_id=(
                    report.decision.selected_candidate_id
                ),
                passing_candidate_ids=(
                    report.decision.passing_candidate_ids
                ),
                fallback_strategy="rrf",
                production_approved=False,
                retrieval_quality_claimable=False,
                rationale=report.decision.rationale,
            ),
            cases=cases,
            capability_boundary=RerankerCapabilityBoundaryDetail(
                reranker_evaluated=True,
                reranker_selected=(
                    report.decision.selected_candidate_id is not None
                ),
                frozen_debug_replay_available=True,
                rrf_remains_recommended=True,
                live_query_api_available=False,
                model_loaded_in_api=False,
                product_retrieval_available=False,
                context_compiler_available=False,
                answer_path_enabled=False,
                production_approved=False,
                retrieval_quality_claimable=False,
            ),
            limitations=report.limitations,
        )

    def get_case(self, case_id: str) -> RerankerDebugCaseDetail:
        (
            _,
            report,
            hybrid_report,
            dataset,
            _,
        ) = self._load_and_validate()
        hybrid_case = next(
            (
                case
                for case in hybrid_report.cases
                if case.query.case_id == case_id
            ),
            None,
        )
        dataset_case = next(
            (case for case in dataset.cases if case.case_id == case_id),
            None,
        )
        if hybrid_case is None or dataset_case is None:
            raise RerankerSelectionAuditError(
                code="reranker_debug_case_not_found",
                public_message="指定的冻结 Reranker Debug Case 不存在。",
                status_code=404,
            )
        candidate_cases = _candidate_case_index(report)
        lanes = (
            _baseline_lane(hybrid_case),
            *tuple(
                _candidate_lane(
                    candidate,
                    candidate_cases[candidate.candidate_id][case_id],
                )
                for candidate in report.candidates
            ),
        )
        return RerankerDebugCaseDetail(
            status="FROZEN_RERANKER_REPLAY",
            report_run_id=report.run_id,
            report_fingerprint=report.fingerprint,
            query=RetrievalDebugQueryDetail(
                case_id=hybrid_case.query.case_id,
                raw_query=hybrid_case.query.raw_query,
                normalized_query=hybrid_case.query.normalized_query,
                language=hybrid_case.query.language,
                query_type=hybrid_case.query.query_type,
                company_codes=hybrid_case.query.filters.company_codes,
                document_ids=hybrid_case.query.filters.document_ids,
                document_types=hybrid_case.query.filters.document_types,
                published_from=hybrid_case.query.filters.published_from,
                published_to=hybrid_case.query.filters.published_to,
                route=hybrid_case.query.route,
            ),
            split=cast(
                Literal["development", "held_out"],
                dataset_case.split,
            ),
            lanes=cast(
                tuple[
                    RerankerDebugLaneDetail,
                    RerankerDebugLaneDetail,
                    RerankerDebugLaneDetail,
                ],
                lanes,
            ),
            capability_boundary=(
                RerankerDebugCapabilityBoundaryDetail(
                    execution_mode="frozen_reranker_selection_replay",
                    real_reranker_evaluation_run=True,
                    live_query_executed=False,
                    model_loaded_in_api=False,
                    context_compiler_available=False,
                    answer_path_enabled=False,
                    production_approved=False,
                )
            ),
        )

    def _load_and_validate(
        self,
    ) -> tuple[
        RerankerSelectionConfig,
        RerankerSelectionReport,
        HybridRetrievalFoundationReport,
        GoldDataset,
        HybridRetrievalFoundationDetail,
    ]:
        try:
            config = load_reranker_selection_config(self._config_path)
            report = load_reranker_selection_report(self._report_path)
            hybrid_config = load_hybrid_retrieval_config(
                self._hybrid_config_path
            )
            hybrid_report = load_hybrid_retrieval_report(
                self._hybrid_report_path
            )
            validate_hybrid_retrieval_report_config(
                hybrid_report,
                hybrid_config,
            )
            validate_reranker_selection_report_config(
                report,
                config,
                hybrid_config=hybrid_config,
                hybrid_report=hybrid_report,
            )
            dataset = load_gold_dataset(self._dataset_path)
            hybrid_detail = self._hybrid_verifier.get_foundation()
        except RerankerSelectionAuditError:
            raise
        except HybridRetrievalAuditError as error:
            raise RerankerSelectionAuditError(
                code="reranker_selection_upstream_error",
                public_message=(
                    "M11 无法复核 M10 检索基础或实时 Elasticsearch Alias。"
                ),
                status_code=error.status_code,
            ) from error
        except Exception as error:
            raise RerankerSelectionAuditError(
                code="reranker_selection_artifact_error",
                public_message=(
                    "M11 Config、Report、M10 或实时索引状态无法验证。"
                ),
            ) from error

        if (
            dataset.fingerprint != config.dataset.dataset_fingerprint
            or tuple(case.case_id for case in dataset.cases)
            != tuple(
                case.query.case_id for case in hybrid_report.cases
            )
        ):
            raise RerankerSelectionAuditError(
                code="reranker_selection_identity_drift",
                public_message="M11 Dataset 或 Case 顺序发生漂移。",
            )
        dataset_by_id = {case.case_id: case for case in dataset.cases}
        hybrid_by_id = {
            case.query.case_id: case for case in hybrid_report.cases
        }
        for candidate in report.candidates:
            for split in (candidate.development, candidate.held_out):
                for case in split.cases:
                    case_id = case.metrics.case_id
                    dataset_case = dataset_by_id.get(case_id)
                    hybrid_case = hybrid_by_id.get(case_id)
                    if (
                        dataset_case is None
                        or hybrid_case is None
                        or evaluate_case(
                            dataset_case,
                            case.metrics.results,
                        )
                        != case.metrics
                    ):
                        raise RerankerSelectionAuditError(
                            code="reranker_selection_metric_drift",
                            public_message=(
                                "M11 逐 Case 指标无法由稳定标签复算。"
                            ),
                        )
                    source_by_chunk = {
                        item.chunk_id: item
                        for item in hybrid_case.rrf.results
                    }
                    for trace in case.traces:
                        source = source_by_chunk.get(trace.chunk_id)
                        if (
                            source is None
                            or source.rank != trace.rrf_rank
                            or source.score != trace.rrf_score
                        ):
                            raise RerankerSelectionAuditError(
                                code="reranker_selection_rrf_drift",
                                public_message=(
                                    "M11 来源 RRF 排名或分数发生漂移。"
                                ),
                            )
        return (
            config,
            report,
            hybrid_report,
            dataset,
            hybrid_detail,
        )

    @staticmethod
    def _candidate_detail(
        *,
        config: RerankerSelectionConfig,
        report: RerankerSelectionReport,
        candidate: RerankerCandidateEvaluation,
    ) -> RerankerCandidateDetail:
        candidate_config = next(
            item
            for item in config.candidates
            if item.candidate_id == candidate.candidate_id
        )
        chinese = next(
            (
                item.metrics.recall_at_10
                for item in candidate.held_out.slices
                if item.dimension == "language"
                and item.value == "zh-CN"
            ),
            0,
        )
        return RerankerCandidateDetail(
            candidate_id=candidate_config.candidate_id,
            model_id=candidate_config.model_id,
            model_revision=candidate_config.model_revision,
            tokenizer_revision=candidate_config.tokenizer_revision,
            architecture=candidate_config.architecture,
            score_method=candidate_config.score_method,
            runtime_fingerprint=(
                candidate.runtime.runtime_fingerprint
            ),
            runtime_identity_verified=True,
            development=_metric_detail(candidate.development.metrics),
            held_out=_metric_detail(candidate.held_out.metrics),
            held_out_chinese_recall_at_10=chinese,
            gate_passed=candidate.gate.passed,
            gate_failure_reasons=candidate.gate.failure_reasons,
            ndcg_at_10_delta_from_rrf=(
                candidate.gate.ndcg_at_10_delta_from_rrf
            ),
            selected=(
                report.decision.selected_candidate_id
                == candidate.candidate_id
            ),
            observation=RerankerObservationDetail(
                pair_count=candidate.observation.pair_count,
                maximum_pair_tokens=(
                    candidate.observation.maximum_pair_tokens
                ),
                truncated_input_count=0,
                scoring_seconds=candidate.observation.scoring_seconds,
                pairs_per_second=candidate.observation.pairs_per_second,
            ),
        )


def _candidate_case_index(
    report: RerankerSelectionReport,
) -> dict[str, dict[str, RerankerCaseEvaluation]]:
    return {
        candidate.candidate_id: {
            case.metrics.case_id: case
            for split in (candidate.development, candidate.held_out)
            for case in split.cases
        }
        for candidate in report.candidates
    }


def _validated_candidates(
    report: RerankerSelectionReport,
) -> tuple[
    RerankerCandidateEvaluation,
    RerankerCandidateEvaluation,
]:
    candidates = tuple(report.candidates)
    expected_ids: tuple[RerankerCandidateId, RerankerCandidateId] = (
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    )
    if (
        len(candidates) != 2
        or tuple(candidate.candidate_id for candidate in candidates)
        != expected_ids
    ):
        raise RerankerSelectionAuditError(
            code="reranker_selection_candidate_drift",
            public_message="M11 候选数量或冻结顺序发生漂移。",
        )
    return candidates[0], candidates[1]


def _case_candidate_summary(
    candidate: RerankerCandidateEvaluation,
    *,
    candidate_cases: dict[str, dict[str, RerankerCaseEvaluation]],
    case_id: str,
) -> RerankerCaseCandidateSummaryDetail:
    case = candidate_cases[candidate.candidate_id][case_id]
    return RerankerCaseCandidateSummaryDetail(
        candidate_id=candidate.candidate_id,
        first_relevant_rank=case.metrics.first_relevant_rank,
        first_hard_negative_rank=(
            case.metrics.first_hard_negative_rank
        ),
        failure_codes=case.metrics.failure_codes,
    )


def _baseline_lane(
    case: HybridCaseEvaluation,
) -> RerankerDebugLaneDetail:
    return RerankerDebugLaneDetail(
        strategy="rrf",
        metrics=_case_metric_detail(case.rrf),
        gate_passed=None,
        results=tuple(
            RerankerDebugResultDetail(
                rank=result.rank,
                score=result.score,
                rrf_rank=result.rank,
                rrf_score=result.score,
                rank_movement=0,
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
            )
            for result in case.rrf.results
        ),
    )


def _candidate_lane(
    candidate: RerankerCandidateEvaluation,
    case: RerankerCaseEvaluation,
) -> RerankerDebugLaneDetail:
    trace_by_chunk = {
        item.chunk_id: item for item in case.traces
    }
    return RerankerDebugLaneDetail(
        strategy=cast(RerankerCandidateId, candidate.candidate_id),
        metrics=_case_metric_detail(case.metrics),
        gate_passed=candidate.gate.passed,
        results=tuple(
            RerankerDebugResultDetail(
                rank=result.rank,
                score=result.score,
                rrf_rank=trace_by_chunk[result.chunk_id].rrf_rank,
                rrf_score=trace_by_chunk[result.chunk_id].rrf_score,
                rank_movement=(
                    trace_by_chunk[result.chunk_id].rrf_rank
                    - result.rank
                ),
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
            )
            for result in case.metrics.results
        ),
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
        hard_negative_outrank_rate=(
            metrics.hard_negative_outrank_rate
        ),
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
