from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import pytest
from alphalens_eval.final_corpus import (
    FinalGoldCase,
    FinalGoldDataset,
    parse_final_gold_dataset_bytes,
    parse_final_market_calculation_bytes,
)
from alphalens_eval.final_retrieval import (
    FinalCaseRankingMetrics,
    FinalRetrievalCaseResult,
    FinalStrategyCaseResult,
    load_final_retrieval_report,
)
from alphalens_eval.unified_eval import (
    UnifiedAblationResult,
    UnifiedEvalIntegrityError,
    UnifiedEvalReport,
    aggregate_unified_cases,
    artifact_identity,
    build_unified_eval_report,
    build_unified_quality_ledger,
    canonical_unified_eval_report_bytes,
    classify_final_route,
    evaluate_unified_case,
    parse_unified_eval_report_bytes,
)

AblationComponent = Literal[
    "retrieval_strategy",
    "reranker",
    "context",
    "chunking",
    "embedding",
    "answer_provider",
    "multimodal_routing",
]

_ABLATION_COMPONENTS: tuple[AblationComponent, ...] = (
    "retrieval_strategy",
    "reranker",
    "context",
    "chunking",
    "embedding",
    "answer_provider",
    "multimodal_routing",
)


def test_final_router_matches_all_frozen_route_labels_without_case_metadata() -> None:
    dataset = _dataset()

    assert len(dataset.cases) == 200
    assert all(classify_final_route(case.question) == case.expected_route for case in dataset.cases)


def test_final_router_recognizes_fact_specific_visual_templates() -> None:
    assert (
        classify_final_route(
            "In Apple Inc.'s 2024 Form 10-K five-year cumulative total "
            "shareholder return comparison, what ending indexed value is shown?"
        )
        == "selective_multimodal"
    )
    assert (
        classify_final_route("Apple Inc. 2024 Form 10-K 的五年累计股东总回报图比较了哪些曲线?")
        == "selective_multimodal"
    )


def test_unified_case_marks_required_retrieval_not_executed_as_bad_case() -> None:
    case = next(value for value in _dataset().cases if value.required_evidence)

    outcome = evaluate_unified_case(
        case,
        retrieval=None,
        market_case_valid=True,
        available_multimodal_artifact_ids=_artifact_ids(),
    )

    assert outcome.status == "BAD_CASE"
    assert outcome.checks.retrieval == "NOT_EXECUTED"
    assert outcome.checks.citation_alignment == "NOT_EXECUTED"
    assert outcome.failure_codes == (
        "retrieval_not_executed",
        "citation_alignment_not_executed",
    )


def test_unified_report_round_trips_complete_200_case_final_holdback() -> None:
    dataset = _dataset()
    outcomes = tuple(
        evaluate_unified_case(
            case,
            retrieval=_perfect_retrieval(case) if case.required_evidence else None,
            market_case_valid=True,
            available_multimodal_artifact_ids=_artifact_ids(),
        )
        for case in dataset.cases
    )
    assert all(value.status == "PASS" for value in outcomes)
    report = UnifiedEvalReport(
        schema_version="1.0",
        report_id="alphalens_unified_eval",
        report_version="alphalens_unified_eval_v1",
        executed_on=date(2026, 8, 5),
        git_commit="a" * 40,
        corpus_fingerprint="b" * 64,
        dataset_fingerprint="c" * 64,
        retrieval_acceptance_report_fingerprint="e" * 64,
        final_retrieval_report_fingerprint="d" * 64,
        final_holdback_executed=True,
        thresholds_frozen_before_final=True,
        artifacts=tuple(
            artifact_identity(f"artifact_{index}", "v1", f"{index:x}" * 64) for index in range(1, 9)
        ),
        cases=outcomes,
        aggregates=aggregate_unified_cases(outcomes),
        quality=build_unified_quality_ledger(outcomes),
        ablations=tuple(
            UnifiedAblationResult(
                ablation_id=f"ablation_{index}",
                component=component,
                scope="unit fixture",
                variant=f"variant_{index}",
                metric_name="recall_at_10",
                metric_value=1,
                decision="RETAINED",
                evidence="unit fixture",
            )
            for index, component in enumerate(_ABLATION_COMPONENTS, start=1)
        ),
        smoke_case_ids=dataset.smoke_case_ids,
        final_holdback_case_ids=dataset.final_holdback_case_ids,
        immutable_trace_available=True,
        production_approved=False,
        limitations=("unit fixture",),
    )

    payload = canonical_unified_eval_report_bytes(report)

    assert parse_unified_eval_report_bytes(payload) == report
    assert len(report.run_id) == 64
    assert report.quality.route_accuracy == 1
    assert report.quality.security_policy_accuracy == 1


def test_unified_report_uses_atomic_final_results_and_acceptance_provenance() -> None:
    dataset = _dataset()
    acceptance, final = _retrieval_reports()
    release_git_commit = "f" * 40
    assert release_git_commit != final.git_commit

    report = build_unified_eval_report(
        dataset,
        retrieval_acceptance=acceptance,
        retrieval_final=final,
        market_manifest=parse_final_market_calculation_bytes(
            Path("data/market/alphalens-final-market-calculations-v1.json").read_bytes()
        ),
        available_multimodal_artifact_ids=_artifact_ids(),
        artifacts=_artifact_ledger(),
        ablations=_ablation_ledger(),
        executed_on=final.executed_on,
        git_commit=release_git_commit,
        limitations=("unit integration fixture",),
    )

    outcomes = {value.case_id: value for value in report.cases}
    assert len(outcomes) == 200
    assert len(acceptance.cases) == 144
    assert len(final.cases) == 159
    assert report.git_commit == release_git_commit
    assert outcomes["final_temporal_version_final_test_001"].status == "BAD_CASE"
    assert outcomes["final_temporal_version_final_test_001"].rrf_recall_at_10 == 0.5


def test_unified_report_rejects_acceptance_final_ranking_drift() -> None:
    dataset = _dataset()
    acceptance, final = _retrieval_reports()
    first = acceptance.cases[0]
    drifted_metrics = first.rrf.metrics.model_copy(update={"covered_evidence_ids_at_10": ()})
    drifted_case = first.model_copy(
        update={"rrf": first.rrf.model_copy(update={"metrics": drifted_metrics})}
    )
    drifted_acceptance = acceptance.model_copy(
        update={"cases": (drifted_case, *acceptance.cases[1:])}
    )

    with pytest.raises(
        UnifiedEvalIntegrityError,
        match="Acceptance/final retrieval result drifted",
    ):
        build_unified_eval_report(
            dataset,
            retrieval_acceptance=drifted_acceptance,
            retrieval_final=final,
            market_manifest=parse_final_market_calculation_bytes(
                Path("data/market/alphalens-final-market-calculations-v1.json").read_bytes()
            ),
            available_multimodal_artifact_ids=_artifact_ids(),
            artifacts=_artifact_ledger(),
            ablations=_ablation_ledger(),
            executed_on=final.executed_on,
            git_commit=final.git_commit,
            limitations=("unit integration fixture",),
        )


def _dataset() -> FinalGoldDataset:
    return parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )


def _artifact_ids() -> frozenset[str]:
    return frozenset(
        value.artifact_id
        for case in _dataset().cases
        for value in case.required_evidence
        if value.artifact_id is not None
    )


def _retrieval_reports():
    acceptance_path = next(Path("data/eval/runs/m22").glob("final-retrieval-acceptance-*.json"))
    return (
        load_final_retrieval_report(acceptance_path),
        load_final_retrieval_report(Path("data/eval/runs/final-retrieval-v1.json")),
    )


def _artifact_ledger():
    return tuple(
        artifact_identity(f"artifact_{index}", "v1", f"{index:x}" * 64) for index in range(1, 9)
    )


def _ablation_ledger():
    return tuple(
        UnifiedAblationResult(
            ablation_id=f"ablation_{index}",
            component=component,
            scope="unit integration fixture",
            variant=f"variant_{index}",
            metric_name="recall_at_10",
            metric_value=1,
            decision="RETAINED",
            evidence="unit integration fixture",
        )
        for index, component in enumerate(_ABLATION_COMPONENTS, start=1)
    )


def _perfect_retrieval(case: FinalGoldCase) -> FinalRetrievalCaseResult:
    evidence_ids = tuple(value.evidence_id for value in case.required_evidence)
    metrics = FinalCaseRankingMetrics.model_construct(
        evidence_recall_at_5=1,
        evidence_recall_at_10=1,
        reciprocal_rank=1,
        ndcg_at_10=1,
        zero_hit=False,
        first_relevant_rank=1,
        hard_negative_outrank=False if case.hard_negatives else None,
        covered_evidence_ids_at_10=evidence_ids,
    )
    strategies = tuple(
        FinalStrategyCaseResult.model_construct(
            strategy=strategy,
            engine_took_milliseconds=1,
            wall_milliseconds=1,
            results=(),
            metrics=metrics,
        )
        for strategy in ("bm25", "dense", "rrf")
    )
    return FinalRetrievalCaseResult.model_construct(
        case_id=case.case_id,
        category=case.category,
        split=case.split,
        language=case.language,
        question=case.question,
        company_codes=case.company_codes,
        required_evidence_ids=evidence_ids,
        hard_negative_ids=tuple(value.negative_id for value in case.hard_negatives),
        query_token_count=16,
        query_embedding_milliseconds=1,
        bm25=strategies[0],
        dense=strategies[1],
        rrf=strategies[2],
    )
