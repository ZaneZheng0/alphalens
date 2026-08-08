"""Validate accepted and one-time final M22 retrieval reports without re-execution."""

from __future__ import annotations

import json
from pathlib import Path

from alphalens_eval import (
    FinalGoldCase,
    FinalRetrievalCaseResult,
    FinalRetrievalConfig,
    FinalRetrievalReport,
    evaluate_final_ranking,
    evaluate_final_retrieval_quality_gate,
    fuse_final_rrf,
    load_final_retrieval_config,
    load_final_retrieval_report,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "retrieval" / "final-retrieval-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
HOLDBACK_PATH = (
    ROOT / "data" / "eval" / "gold" / "alphalens-final-holdback-v1.json"
)
ACCEPTANCE_ROOT = ROOT / "data" / "eval" / "runs" / "m22"
FINAL_PATH = ROOT / "data" / "eval" / "runs" / "final-retrieval-v1.json"


def main() -> None:
    config = load_final_retrieval_config(CONFIG_PATH)
    dataset = parse_final_gold_dataset_bytes(DATASET_PATH.read_bytes())
    holdback = parse_final_holdback_bytes(HOLDBACK_PATH.read_bytes())
    final = load_final_retrieval_report(FINAL_PATH)
    acceptance = _load_acceptance(final)
    cases = {value.case_id: value for value in dataset.cases}

    _require(config.dataset_fingerprint == dataset.fingerprint, "Config/Dataset identity")
    _require(holdback.dataset_fingerprint == dataset.fingerprint, "holdback identity")
    _require(
        acceptance.git_commit == final.git_commit,
        "Acceptance/final Git identity",
    )
    _require(
        acceptance.config_fingerprint
        == final.config_fingerprint
        == config.fingerprint,
        "Acceptance/final Config identity",
    )
    _require(acceptance.run_scope == "acceptance", "Acceptance scope")
    _require(final.run_scope == "final", "final scope")
    _require(len(acceptance.cases) == 144, "Acceptance Case count")
    _require(len(final.cases) == 159, "final Case count")
    _require(not acceptance.final_holdback_executed, "Acceptance holdback seal")
    _require(not acceptance.thresholds_frozen_before_final, "Acceptance freeze flag")
    _require(final.final_holdback_executed, "final holdback execution")
    _require(final.thresholds_frozen_before_final, "final threshold freeze")
    _require(
        not set(acceptance.selected_case_ids) & set(dataset.final_holdback_case_ids),
        "Acceptance/final isolation",
    )
    eligible_final_ids = {
        value.case_id for value in holdback.cases if value.required_evidence
    }
    _require(len(eligible_final_ids) == 15, "eligible final Case count")
    _require(
        {value.case_id for value in final.cases if value.split == "final_test"}
        == eligible_final_ids,
        "atomic final holdback coverage",
    )

    for report in (acceptance, final):
        expected_gate = evaluate_final_retrieval_quality_gate(
            report.cases,
            scope=report.run_scope,
            policy=config.quality,
        )
        _require(report.quality_gate == expected_gate, "quality gate recomputation")
        _require(report.quality_gate.passed, "quality gate pass")
        _require(not report.production_approved, "production non-approval")
        for result in report.cases:
            gold = cases.get(result.case_id)
            if gold is None:
                raise RuntimeError(
                    "M22 final retrieval validation failed: known retrieval Case."
                )
            _validate_case(result, gold=gold, config=config)

    print(
        json.dumps(
            {
                "status": "M22_FINAL_RETRIEVAL_VALID",
                "git_commit": final.git_commit,
                "config_fingerprint": config.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "acceptance_run_id": acceptance.run_id,
                "acceptance_case_count": len(acceptance.cases),
                "acceptance_rrf_recall_at_10": (
                    acceptance.quality_gate.all_rrf_recall_at_10
                ),
                "final_run_id": final.run_id,
                "final_case_count": len(final.cases),
                "final_test_case_count": len(eligible_final_ids),
                "final_rrf_recall_at_10": final.quality_gate.all_rrf_recall_at_10,
                "final_test_rrf_recall_at_10": (
                    final.quality_gate.final_test_rrf_recall_at_10
                ),
                "rrf_zero_hit_case_count": (
                    final.quality_gate.rrf_zero_hit_case_count
                ),
                "hard_negative_outrank_rate": (
                    final.quality_gate.hard_negative_outrank_rate
                ),
                "final_holdback_executed": final.final_holdback_executed,
                "thresholds_frozen_before_final": (
                    final.thresholds_frozen_before_final
                ),
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _load_acceptance(final: FinalRetrievalReport) -> FinalRetrievalReport:
    matching: dict[str, FinalRetrievalReport] = {}
    for path in sorted(ACCEPTANCE_ROOT.glob("final-retrieval-acceptance-*.json")):
        report = load_final_retrieval_report(path)
        if (
            report.run_scope == "acceptance"
            and report.git_commit == final.git_commit
            and report.config_fingerprint == final.config_fingerprint
        ):
            matching[report.run_id] = report
    _require(len(matching) == 1, "one matching Acceptance report")
    return next(iter(matching.values()))


def _validate_case(
    result: FinalRetrievalCaseResult,
    *,
    gold: FinalGoldCase,
    config: FinalRetrievalConfig,
) -> None:
    _require(result.question == gold.question, "Case question identity")
    _require(result.company_codes == gold.company_codes, "Case company identity")
    expected_document_ids = {value.document_id for value in gold.required_evidence}
    _require(
        set(result.filter_document_ids) == expected_document_ids,
        "query/Evidence document scope",
    )
    _require(
        all(
            result.case_id not in query
            and all(value.quote not in query for value in gold.required_evidence)
            for query in result.retrieval_queries
        ),
        "query leakage boundary",
    )
    for strategy in ("bm25", "dense", "rrf"):
        lane = getattr(result, strategy)
        expected_metrics = evaluate_final_ranking(
            required_evidence=gold.required_evidence,
            hard_negatives=gold.hard_negatives,
            results=lane.results,
        )
        _require(lane.metrics == expected_metrics, f"{strategy} metric recomputation")
    weights = _fusion_weights(config, result.fusion_profile)
    expected_rrf = fuse_final_rrf(
        bm25_results=result.bm25.results,
        dense_results=result.dense.results,
        rank_constant=config.rrf.rank_constant,
        bm25_weight=weights[0],
        dense_weight=weights[1],
        top_k=config.rrf.top_k,
    )
    _require(result.rrf.results == expected_rrf, "RRF ranking recomputation")


def _fusion_weights(
    config: FinalRetrievalConfig,
    profile_name: str,
) -> tuple[float, float]:
    profiles = config.rrf.profiles
    if profile_name == "single_document_lexical_primary":
        profile = profiles.single_document_lexical_primary
    elif profile_name == "temporal_lexical_primary":
        profile = profiles.temporal_lexical_primary
    elif profile_name == "correction_balanced":
        profile = profiles.correction_balanced
    else:
        raise RuntimeError(f"Unknown final fusion profile: {profile_name}")
    return profile.bm25_weight, profile.dense_weight


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M22 final retrieval validation failed: {label}.")


if __name__ == "__main__":
    main()
