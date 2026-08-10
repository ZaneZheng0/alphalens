from __future__ import annotations

import hashlib
from datetime import date

import pytest
from alphalens_eval.final_corpus import (
    FinalEvidenceReference,
    FinalHardNegativeReference,
)
from alphalens_eval.final_retrieval import (
    FinalRetrievalCaseResult,
    FinalRetrievalConfig,
    FinalRetrievalHit,
    FinalRetrievalIntegrityError,
    FinalRetrievalQualityGateResult,
    FinalRetrievalQualityPolicy,
    FinalRetrievalReport,
    FinalStrategyCaseResult,
    aggregate_final_strategy,
    build_final_case_selection_fingerprint,
    canonical_final_retrieval_config_bytes,
    canonical_final_retrieval_report_bytes,
    evaluate_final_ranking,
    evaluate_final_retrieval_quality_gate,
    fuse_final_rrf,
    parse_final_retrieval_config_bytes,
    parse_final_retrieval_report_bytes,
)


def test_final_ranking_covers_stable_evidence_and_flags_negative_outrank() -> None:
    required = (_evidence("evidence_one", "document_alpha", "block_alpha"),)
    negative = (_negative("negative_one", "document_alpha", "block_wrong"),)
    results = (
        _hit(1, "child_wrong", "document_alpha", ("block_wrong",), score=9),
        _hit(2, "child_right", "document_alpha", ("block_alpha",), score=8),
    )

    metrics = evaluate_final_ranking(
        required_evidence=required,
        hard_negatives=negative,
        results=results,
    )

    assert metrics.evidence_recall_at_5 == 1
    assert metrics.evidence_recall_at_10 == 1
    assert metrics.reciprocal_rank == 0.5
    assert metrics.first_relevant_rank == 2
    assert metrics.zero_hit is False
    assert metrics.hard_negative_outrank is True
    assert metrics.covered_evidence_ids_at_10 == ("evidence_one",)


def test_final_rrf_is_deterministic_and_rejects_identity_drift() -> None:
    bm25 = (
        _hit(1, "child_alpha", "document_alpha", ("block_alpha",), score=10),
        _hit(2, "child_beta", "document_alpha", ("block_beta",), score=9),
    )
    dense = (
        _hit(1, "child_beta", "document_alpha", ("block_beta",), score=0.9),
        _hit(2, "child_alpha", "document_alpha", ("block_alpha",), score=0.8),
    )

    fused = fuse_final_rrf(bm25_results=bm25, dense_results=dense)

    assert tuple(value.chunk_id for value in fused) == ("child_alpha", "child_beta")
    assert tuple(value.rank for value in fused) == (1, 2)
    assert fused[0].score == fused[1].score

    weighted = fuse_final_rrf(
        bm25_results=bm25,
        dense_results=dense,
        bm25_weight=1.5,
        dense_weight=1,
    )
    assert tuple(value.chunk_id for value in weighted) == (
        "child_alpha",
        "child_beta",
    )
    assert weighted[0].score > weighted[1].score

    drifted = dense[0].model_copy(update={"document_id": "document_other"})
    with pytest.raises(FinalRetrievalIntegrityError, match="identity drifted"):
        fuse_final_rrf(bm25_results=bm25, dense_results=(drifted, dense[1]))


def test_final_strategy_aggregate_computes_real_percentiles() -> None:
    first = _case("case_one", split="development", wall=10, relevant_rank=1)
    second = _case("case_two", split="development", wall=30, relevant_rank=2)

    aggregate = aggregate_final_strategy(
        (first, second),
        strategy="rrf",
        split="development",
    )

    assert aggregate.case_count == 2
    assert aggregate.mrr == 0.75
    assert aggregate.p50_wall_milliseconds == 20
    assert aggregate.p95_wall_milliseconds == 29


def test_final_report_canonical_bytes_and_holdback_seal() -> None:
    case = _case("case_final", split="final_test", wall=10, relevant_rank=1)
    aggregates = tuple(
        aggregate_final_strategy((case,), strategy=strategy, split="all")
        for strategy in ("bm25", "dense", "rrf")
    )
    report = FinalRetrievalReport(
        schema_version="1.0",
        report_id="alphalens_final_retrieval",
        report_version="alphalens_final_retrieval_v1",
        run_scope="final",
        executed_on=date(2026, 8, 5),
        git_commit="a" * 40,
        config_version="final-retrieval-v1",
        config_fingerprint="b" * 64,
        corpus_fingerprint="c" * 64,
        dataset_fingerprint="d" * 64,
        embedding_manifest_fingerprint="e" * 64,
        index_report_fingerprint="f" * 64,
        index_identity="final-index-identity",
        index_name="alphalens_final_v003_abcdef123456",
        alias_name="alphalens_final_corpus_current",
        cases=(case,),
        aggregates=aggregates,
        selected_case_ids=("case_final",),
        case_selection_fingerprint=build_final_case_selection_fingerprint(
            ("case_final",)
        ),
        smoke_case_ids=("case_smoke",),
        final_holdback_case_ids=("case_final",),
        eligible_final_holdback_case_ids=("case_final",),
        final_holdback_executed=True,
        thresholds_frozen_before_final=True,
        quality_gate=FinalRetrievalQualityGateResult(
            scope="final",
            passed=True,
            all_rrf_recall_at_10=1,
            held_out_rrf_recall_at_10=None,
            adversarial_rrf_recall_at_10=None,
            chinese_rrf_recall_at_10=1,
            temporal_rrf_recall_at_10=1,
            correction_rrf_recall_at_10=None,
            final_test_rrf_recall_at_10=1,
            rrf_zero_hit_case_count=0,
            hard_negative_case_count=0,
            hard_negative_outrank_rate=None,
            rrf_gte_best_lane_all=True,
            rrf_gte_best_lane_held_out=None,
            failure_codes=(),
        ),
        reranker_enabled=False,
        production_approved=False,
        limitations=("unit fixture",),
    )

    payload = canonical_final_retrieval_report_bytes(report)

    assert parse_final_retrieval_report_bytes(payload) == report
    with pytest.raises(FinalRetrievalIntegrityError, match="not canonical"):
        parse_final_retrieval_report_bytes(payload.replace(b'",', b'", '))


def test_final_config_has_canonical_identity_and_frozen_execution_policy() -> None:
    config = FinalRetrievalConfig.model_validate(
        {
            "schema_version": "1.0",
            "config_version": "final-retrieval-v1",
            "corpus_fingerprint": "a" * 64,
            "dataset_fingerprint": "b" * 64,
            "final_embedding_config_fingerprint": "c" * 64,
            "final_index_config_fingerprint": "d" * 64,
            "runtime_fingerprint": "e" * 64,
            "alias_name": "alphalens_final_corpus_current",
            "bm25": {
                "fields": ("contextualized_content^2", "content"),
                "top_k": 30,
                "score_precision_decimals": 8,
            },
            "dense": {
                "vector_field": "dense_vector",
                "dimensions": 1024,
                "top_k": 30,
                "num_candidates": 100,
                "score_precision_decimals": 8,
            },
            "rrf": {
                "fusion_version": "metadata-profiled-weighted-rrf-v1",
                "rank_constant": 60,
                "profiles": {
                    "single_document_lexical_primary": {
                        "bm25_weight": 4.0,
                        "dense_weight": 1.0,
                    },
                    "temporal_lexical_primary": {
                        "bm25_weight": 1.5,
                        "dense_weight": 1.0,
                    },
                    "correction_balanced": {
                        "bm25_weight": 1.0,
                        "dense_weight": 1.0,
                    },
                },
                "top_k": 30,
            },
            "query": {
                "strip_case_identifier_suffix": True,
                "apply_company_filter": True,
                "apply_as_of_filter": True,
                "apply_exact_document_filter": True,
                "bilingual_expansion_version": "zh-en-finance-v1",
                "temporal_endpoint_query_count": 2,
                "temporal_query_fusion": "balanced-rrf-v1",
                "maximum_query_tokens": 1024,
            },
            "execution": {
                "eligible_case_policy": "required_evidence_nonempty",
                "expected_eligible_case_count": 159,
                "expected_smoke_case_count": 17,
                "expected_acceptance_case_count": 144,
                "expected_final_holdback_case_count": 15,
                "final_holdback_atomic": True,
                "final_holdback_tuning_forbidden": True,
            },
            "quality": _quality_policy().model_dump(mode="json"),
            "reranker_enabled": False,
            "production_approved": False,
            "limitations": ("unit fixture",),
        }
    )

    payload = canonical_final_retrieval_config_bytes(config)

    assert parse_final_retrieval_config_bytes(payload) == config
    assert len(config.fingerprint) == 64


def test_final_quality_gate_passes_smoke_and_records_regression_failures() -> None:
    case = _case("case_smoke", split="development", wall=10, relevant_rank=1)
    chinese_temporal = case.model_copy(
        update={
            "case_id": "case_smoke_zh_temporal",
            "category": "temporal_version",
            "language": "zh-CN",
        }
    )

    passed = evaluate_final_retrieval_quality_gate(
        (case, chinese_temporal),
        scope="smoke",
        policy=_quality_policy(),
    )

    assert passed.passed is True
    assert passed.failure_codes == ()

    failed_metrics = case.rrf.metrics.model_copy(
        update={"evidence_recall_at_10": 0.5}
    )
    failed_case = case.model_copy(
        update={"rrf": case.rrf.model_copy(update={"metrics": failed_metrics})}
    )
    failed = evaluate_final_retrieval_quality_gate(
        (failed_case, chinese_temporal),
        scope="smoke",
        policy=_quality_policy(),
    )

    assert failed.passed is False
    assert "smoke_rrf_recall_below_minimum" in failed.failure_codes
    assert "rrf_below_best_lane_all" in failed.failure_codes


def _case(
    case_id: str,
    *,
    split: str,
    wall: float,
    relevant_rank: int,
) -> FinalRetrievalCaseResult:
    required = (_evidence("evidence_one", "document_alpha", "block_alpha"),)
    results = tuple(
        _hit(
            rank,
            f"child_{rank}",
            "document_alpha",
            (("block_alpha",) if rank == relevant_rank else (f"block_{rank}",)),
            score=10 - rank,
        )
        for rank in range(1, 4)
    )
    metrics = evaluate_final_ranking(
        required_evidence=required,
        hard_negatives=(),
        results=results,
    )
    strategies = tuple(
        FinalStrategyCaseResult(
            strategy=strategy,
            engine_took_milliseconds=int(wall),
            wall_milliseconds=wall,
            results=results,
            metrics=metrics,
        )
        for strategy in ("bm25", "dense", "rrf")
    )
    return FinalRetrievalCaseResult(
        case_id=case_id,
        category="single_document_fact",
        split=split,  # type: ignore[arg-type]
        language="en",
        question="What did Alpha disclose?",
        query_plan="single_document",
        fusion_profile="single_document_lexical_primary",
        retrieval_queries=("What did Alpha disclose?",),
        filter_document_ids=("document_alpha",),
        query_count=1,
        company_codes=("ALPHA",),
        required_evidence_ids=("evidence_one",),
        hard_negative_ids=(),
        query_token_count=8,
        query_embedding_milliseconds=1,
        bm25=strategies[0],
        dense=strategies[1],
        rrf=strategies[2],
    )


def _hit(
    rank: int,
    chunk_id: str,
    document_id: str,
    block_ids: tuple[str, ...],
    *,
    score: float,
) -> FinalRetrievalHit:
    return FinalRetrievalHit(
        rank=rank,
        score=score,
        chunk_id=chunk_id,
        parent_chunk_id=f"parent_{chunk_id}",
        document_id=document_id,
        company_code="ALPHA",
        page_number=1,
        source_block_ids=block_ids,
        content_excerpt="Alpha source excerpt.",
    )


def _evidence(
    evidence_id: str,
    document_id: str,
    block_id: str,
) -> FinalEvidenceReference:
    quote = "Alpha disclosure."
    return FinalEvidenceReference(
        evidence_id=evidence_id,
        document_id=document_id,
        block_id=block_id,
        page_number=1,
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        relevance_grade=3,
        annotation="unit fixture",
    )


def _negative(
    negative_id: str,
    document_id: str,
    block_id: str,
) -> FinalHardNegativeReference:
    quote = "Wrong period."
    return FinalHardNegativeReference(
        negative_id=negative_id,
        document_id=document_id,
        block_id=block_id,
        page_number=1,
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        reason="wrong_period",
        rationale="unit fixture",
    )


def _quality_policy() -> FinalRetrievalQualityPolicy:
    return FinalRetrievalQualityPolicy(
        minimum_smoke_rrf_recall_at_10=1,
        minimum_acceptance_rrf_recall_at_10=0.9,
        minimum_held_out_rrf_recall_at_10=0.95,
        minimum_adversarial_rrf_recall_at_10=0.5,
        minimum_chinese_rrf_recall_at_10=0.9,
        minimum_temporal_rrf_recall_at_10=0.8,
        minimum_correction_rrf_recall_at_10=0.5,
        minimum_final_test_rrf_recall_at_10=0.9,
        maximum_rrf_zero_hit_case_count=0,
        maximum_hard_negative_outrank_rate=0,
        require_rrf_gte_best_lane_all=True,
        require_rrf_gte_best_lane_held_out=True,
    )
