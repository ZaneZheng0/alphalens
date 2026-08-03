"""Validate and project committed retrieval Eval artifacts."""

from collections import Counter
from pathlib import Path
from typing import Literal, cast

from alphalens_core.embeddings import EmbeddingCandidateRegistry
from alphalens_eval import (
    AggregateRetrievalMetrics,
    EvalReportError,
    GoldDatasetError,
    evaluate_case,
    load_gold_dataset,
    load_retrieval_eval_report,
)

from alphalens_api.evaluations.schemas import (
    EvaluationCountDetail,
    RetrievalEvalBaselineDetail,
    RetrievalEvalCandidateGateDetail,
    RetrievalEvalDatasetDetail,
    RetrievalEvalFoundationDetail,
    RetrievalEvalLanguageSliceDetail,
    RetrievalMetricDetail,
)


class RetrievalEvalFoundationIntegrityError(RuntimeError):
    """Raised when committed Dataset, report, or candidate gate drift."""


class RetrievalEvalFoundationService:
    """Expose a compact projection only after complete identity validation."""

    def __init__(
        self,
        *,
        dataset_path: Path,
        report_path: Path,
        candidate_registry: EmbeddingCandidateRegistry,
    ) -> None:
        self._dataset_path = dataset_path
        self._report_path = report_path
        self._candidate_registry = candidate_registry

    def get_foundation(self) -> RetrievalEvalFoundationDetail:
        """Load, cross-check, and project the committed M6 artifacts."""

        try:
            dataset = load_gold_dataset(self._dataset_path)
            report = load_retrieval_eval_report(self._report_path)
        except (GoldDatasetError, EvalReportError) as error:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval Dataset or report cannot be verified."
            ) from error

        registry = self._candidate_registry
        if (
            report.dataset_id != dataset.dataset_id
            or report.dataset_version != dataset.dataset_version
            or report.dataset_fingerprint != dataset.fingerprint
            or report.dataset_split_policy != dataset.split_policy
            or tuple(case.case_id for case in report.cases)
            != tuple(case.case_id for case in dataset.cases)
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval report conflicts with the committed Dataset."
            )
        recomputed_cases = tuple(
            evaluate_case(dataset_case, report_case.results)
            for dataset_case, report_case in zip(
                dataset.cases,
                report.cases,
                strict=True,
            )
        )
        if recomputed_cases != report.cases:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval case metrics conflict with stable Gold labels."
            )
        expected_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in dataset.source_documents
        )
        report_sources = tuple(
            (
                source.document_id,
                source.source_hash,
                source.document_ir_hash,
                source.chunk_set_hash,
                source.chunk_config_fingerprint,
            )
            for source in report.source_identities
        )
        if report_sources != expected_sources:
            raise RetrievalEvalFoundationIntegrityError(
                "Retrieval Eval report conflicts with source artifact identities."
            )
        if (
            not registry.gold_dataset_available
            or registry.gold_dataset_id != dataset.dataset_id
            or registry.gold_dataset_version != dataset.dataset_version
            or registry.gold_dataset_fingerprint != dataset.fingerprint
            or registry.gold_dataset_status
            != "FOUNDATION_DEVELOPMENT_ONLY"
            or registry.selection_eligible
            or registry.production_candidate_evaluation_completed
            or registry.selected_candidate_id is not None
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "Embedding candidate gate conflicts with the Eval Dataset."
            )
        if (
            report.production_candidate_models_evaluated
            or report.retrieval_quality_claimable
            or report.selection_eligible_dataset
            or report.retriever.production_retriever
            or report.retriever.semantic_model_used
        ):
            raise RetrievalEvalFoundationIntegrityError(
                "M6 report contains an unsupported production-quality claim."
            )
        if dataset.split_policy != "development_only_single_document_fixture":
            raise RetrievalEvalFoundationIntegrityError(
                "M6 API supports only the development-only foundation Dataset."
            )

        language_slices = tuple(
            RetrievalEvalLanguageSliceDetail(
                language=cast(
                    Literal["en", "zh-CN"],
                    metric_slice.value,
                ),
                metrics=_metric_detail(metric_slice.metrics),
            )
            for metric_slice in report.slices
            if metric_slice.dimension == "language"
        )
        if tuple(item.language for item in language_slices) != ("en", "zh-CN"):
            raise RetrievalEvalFoundationIntegrityError(
                "M6 report must expose deterministic English and Chinese slices."
            )

        language_counts = Counter(case.language for case in dataset.cases)
        split_counts = Counter(case.split for case in dataset.cases)
        return RetrievalEvalFoundationDetail(
            status="FOUNDATION_READY",
            dataset=RetrievalEvalDatasetDetail(
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                fingerprint=dataset.fingerprint,
                lifecycle=dataset.lifecycle,
                scope="single_public_filing",
                split_policy=dataset.split_policy,
                case_count=len(dataset.cases),
                smoke_case_count=len(dataset.smoke_case_ids),
                hard_negative_count=sum(
                    len(case.hard_negatives) for case in dataset.cases
                ),
                language_counts=tuple(
                    EvaluationCountDetail(label=label, count=count)
                    for label, count in sorted(language_counts.items())
                ),
                split_counts=tuple(
                    EvaluationCountDetail(label=label, count=count)
                    for label, count in sorted(split_counts.items())
                ),
                stable_evidence_labels=True,
                production_candidate_selection_eligible=False,
            ),
            baseline=RetrievalEvalBaselineDetail(
                run_id=report.run_id,
                executed_on=report.executed_on,
                purpose=report.purpose,
                adapter=report.retriever.adapter,
                config_version=report.retriever.config_version,
                config_fingerprint=report.retriever.fingerprint,
                top_k=report.retriever.top_k,
                metrics=_metric_detail(report.aggregate),
                production_retriever=False,
                semantic_model_used=False,
                production_candidate_models_evaluated=False,
                retrieval_quality_claimable=False,
            ),
            language_slices=language_slices,
            candidate_gate=RetrievalEvalCandidateGateDetail(
                registry_version=registry.registry_version,
                registry_fingerprint=registry.fingerprint,
                selection_status=registry.selection_status,
                selected_candidate_id=None,
                gold_dataset_available=True,
                gold_dataset_status=registry.gold_dataset_status,
                selection_eligible=False,
                production_candidate_evaluation_completed=False,
                candidate_model_ids=tuple(
                    candidate.model_id for candidate in registry.candidates
                ),
            ),
            limitations=tuple(
                dict.fromkeys((*dataset.limitations, *report.limitations))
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
        hard_negative_outrank_rate=metrics.hard_negative_outrank_rate,
        zero_hit_case_count=metrics.zero_hit_case_count,
        failure_case_count=metrics.failure_case_count,
    )
