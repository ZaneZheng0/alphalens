import math
from pathlib import Path

import pytest
from alphalens_eval import load_gold_dataset
from alphalens_eval.hybrid_retrieval import (
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
)
from alphalens_eval.reranker_selection import (
    RerankerCandidateEvaluation,
    RerankerCaseEvaluation,
    RerankerResultTrace,
    RerankerRuntimeIdentity,
    RerankerRuntimeObservation,
    RerankerSelectionIntegrityError,
    RerankerSelectionReport,
    build_reranker_selection_run_id,
    build_reranker_split_evaluation,
    canonical_reranker_selection_report_bytes,
    evaluate_reranker_gate,
    load_reranker_selection_config,
    parse_reranker_selection_report_bytes,
    rerank_rrf_candidates,
    select_reranker_candidate,
    validate_reranker_config_hybrid_identity,
    validate_reranker_selection_report_config,
)


def test_reranker_config_is_canonical_and_bound_to_m10() -> None:
    root = _root()
    config = load_reranker_selection_config(
        root / "configs" / "eval" / "reranker-selection-onnx-int8-v1.json"
    )
    hybrid_config = load_hybrid_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    hybrid_report = load_hybrid_retrieval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "hybrid-retrieval-foundation-v1.json"
    )

    assert (
        config.fingerprint
        == "fba8b37dc1c53b3abc51e483a53cb26043dd6cfd9a678f7488dece193b04fb57"
    )
    assert [item.candidate_id for item in config.candidates] == [
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    ]
    validate_reranker_config_hybrid_identity(
        config,
        hybrid_config=hybrid_config,
        hybrid_report=hybrid_report,
    )

    drifted = config.model_copy(
        update={
            "hybrid": config.hybrid.model_copy(
                update={"run_id": "0" * 64}
            )
        }
    )
    with pytest.raises(
        RerankerSelectionIntegrityError,
        match="frozen M10 candidate pool",
    ):
        validate_reranker_config_hybrid_identity(
            drifted,
            hybrid_config=hybrid_config,
            hybrid_report=hybrid_report,
        )


def test_reranking_is_deterministic_and_preserves_rrf_provenance() -> None:
    source = _hybrid_report().cases[0].rrf.results

    results, traces = rerank_rrf_candidates(
        source,
        scores=[0.5] * 30,
        score_precision_decimals=8,
        top_k=30,
    )

    assert [item.chunk_id for item in results] == [
        item.chunk_id for item in source
    ]
    assert [item.rrf_rank for item in traces] == list(range(1, 31))
    assert all(item.reranker_score == 0.5 for item in traces)
    assert traces[0].rrf_score == source[0].score

    reversed_results, reversed_traces = rerank_rrf_candidates(
        source,
        scores=list(range(30)),
        score_precision_decimals=8,
        top_k=10,
    )
    assert reversed_results[0].chunk_id == source[-1].chunk_id
    assert reversed_traces[0].rrf_rank == 30

    with pytest.raises(ValueError, match="finite"):
        rerank_rrf_candidates(
            source,
            scores=[math.nan, *([0.0] * 29)],
            score_precision_decimals=8,
            top_k=10,
        )


def test_reranker_gate_selection_and_report_are_reproducible() -> None:
    config = _config()
    hybrid_config = _hybrid_config()
    hybrid_report = _hybrid_report()
    candidates = (
        _candidate_evaluation(0, scoring_seconds=12.0),
        _candidate_evaluation(1, scoring_seconds=10.0),
    )

    assert candidates[0].gate.passed is True
    assert candidates[1].gate.passed is True
    decision = select_reranker_candidate(candidates)
    assert decision.status == "RERANKER_FOUNDATION_SELECTED"
    assert decision.selected_candidate_id == "qwen3-reranker-0.6b"

    run_id = build_reranker_selection_run_id(
        experiment_commit="a" * 40,
        config_fingerprint=config.fingerprint,
        hybrid_report_fingerprint=hybrid_report.fingerprint,
        candidates=candidates,
    )
    report = RerankerSelectionReport(
        schema_version="1.0",
        report_id="reranker_selection_foundation",
        report_version="reranker_selection_foundation_v1",
        run_id=run_id,
        executed_on="2026-08-03",
        experiment_commit="a" * 40,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        dataset=config.dataset,
        corpus=config.corpus,
        hybrid=config.hybrid,
        candidates=candidates,
        decision=decision,
        production_approved=False,
        retrieval_quality_claimable=False,
        final_test_available=False,
        adversarial_split_available=False,
        arbitrary_query_api_available=False,
        product_retrieval_available=False,
        context_compiler_available=False,
        answer_path_enabled=False,
        limitations=(
            "Synthetic report used to verify the canonical M11 contract.",
        ),
    )
    payload = canonical_reranker_selection_report_bytes(report)
    assert parse_reranker_selection_report_bytes(payload) == report
    validate_reranker_selection_report_config(
        report,
        config,
        hybrid_config=hybrid_config,
        hybrid_report=hybrid_report,
    )

    higher_baseline = config.hybrid.baseline_held_out.model_copy(
        update={"ndcg_at_10": 0.9}
    )
    failed_gate = evaluate_reranker_gate(
        policy=config.selection_policy,
        baseline=higher_baseline,
        held_out=candidates[0].held_out,
        runtime_identity_verified=True,
        truncated_input_count=0,
    )
    assert failed_gate.passed is False
    assert (
        "HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE"
        in failed_gate.failure_reasons
    )


def _candidate_evaluation(
    candidate_index: int,
    *,
    scoring_seconds: float,
) -> RerankerCandidateEvaluation:
    config = _config()
    candidate = config.candidates[candidate_index]
    dataset = load_gold_dataset(
        _root()
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )
    split_by_case = {case.case_id: case.split for case in dataset.cases}
    development: list[RerankerCaseEvaluation] = []
    held_out: list[RerankerCaseEvaluation] = []
    for case in _hybrid_report().cases:
        traces = tuple(
            RerankerResultTrace(
                rank=result.rank,
                chunk_id=result.chunk_id,
                reranker_score=result.score,
                rrf_rank=result.rank,
                rrf_score=result.score,
            )
            for result in case.rrf.results
        )
        evaluation = RerankerCaseEvaluation(
            metrics=case.rrf,
            traces=traces,
        )
        target = (
            development
            if split_by_case[case.query.case_id] == "development"
            else held_out
        )
        target.append(evaluation)
    development_result = build_reranker_split_evaluation(
        split="development",
        cases=tuple(development),
    )
    held_out_result = build_reranker_split_evaluation(
        split="held_out",
        cases=tuple(held_out),
    )
    runtime = RerankerRuntimeIdentity(
        candidate_id=candidate.candidate_id,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        candidate_config_fingerprint=candidate.fingerprint,
        runtime_fingerprint=str(candidate_index + 2) * 64,
        execution_provider="CPUExecutionProvider",
        quantization="dynamic_qint8",
        runtime_files_sha256="a" * 64,
        tokenizer_files_sha256="b" * 64,
        graph_file_count=2,
        runtime_identity_verified=True,
    )
    observation = RerankerRuntimeObservation(
        case_count=16,
        pair_count=480,
        maximum_pair_tokens=900,
        truncated_input_count=0,
        scoring_seconds=scoring_seconds,
        pairs_per_second=480 / scoring_seconds,
    )
    gate = evaluate_reranker_gate(
        policy=config.selection_policy,
        baseline=config.hybrid.baseline_held_out,
        held_out=held_out_result,
        runtime_identity_verified=True,
        truncated_input_count=0,
    )
    return RerankerCandidateEvaluation(
        candidate_id=candidate.candidate_id,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        candidate_config_fingerprint=candidate.fingerprint,
        runtime=runtime,
        observation=observation,
        development=development_result,
        held_out=held_out_result,
        gate=gate,
    )


def _config():
    return load_reranker_selection_config(
        _root()
        / "configs"
        / "eval"
        / "reranker-selection-onnx-int8-v1.json"
    )


def _hybrid_config():
    return load_hybrid_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )


def _hybrid_report():
    return load_hybrid_retrieval_report(
        _root()
        / "data"
        / "eval"
        / "runs"
        / "hybrid-retrieval-foundation-v1.json"
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
