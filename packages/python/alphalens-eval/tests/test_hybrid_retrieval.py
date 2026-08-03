from datetime import date
from pathlib import Path

import pytest
from alphalens_eval import (
    GoldEvidence,
    GoldQueryCase,
    GoldQueryFilters,
    HardNegative,
    HybridCaseEvaluation,
    HybridCaseTiming,
    HybridRetrievalFoundationReport,
    HybridRetrievalIntegrityError,
    HybridRuntimeObservation,
    RetrievedSourceSpan,
    build_hybrid_decision,
    build_hybrid_retrieval_run_id,
    build_query_bundle,
    build_strategy_evaluations,
    canonical_hybrid_retrieval_report_bytes,
    evaluate_case,
    evaluate_hybrid_gate,
    fuse_rrf,
    load_hybrid_retrieval_config,
    parse_hybrid_retrieval_report_bytes,
    validate_hybrid_retrieval_report_config,
    validate_rrf_case,
)
from alphalens_eval.retrieval import RankedRetrievalResult


def test_hybrid_config_is_frozen_and_fingerprinted() -> None:
    config = _config()

    assert config.bm25.top_k == 30
    assert config.dense.num_candidates == 100
    assert config.rrf.rank_constant == 60
    assert (
        config.fingerprint
        == "7ca82b05dadfdcd7858f2d71c89157c8882e18a92986af68ed39ab7ac977751d"
    )


def test_application_rrf_retains_lane_contributions_and_tie_breaks() -> None:
    config = _config()
    positive = _result(
        chunk_id=f"chunk_{'1' * 32}",
        document_id="document_apple_test",
        company_code="AAPL",
        block_id="block_document_apple_test_p0001_b0001",
        score=8,
        rank=1,
    )
    negative = _result(
        chunk_id=f"chunk_{'2' * 32}",
        document_id="document_apple_test",
        company_code="AAPL",
        block_id="block_document_apple_test_p0001_b0002",
        score=7,
        rank=2,
    )

    results, trace = fuse_rrf(
        bm25_results=(positive, negative),
        dense_results=(
            negative.model_copy(update={"rank": 1, "score": 0.9}),
            positive.model_copy(update={"rank": 2, "score": 0.8}),
        ),
        config=config.rrf,
    )

    assert [result.chunk_id for result in results] == [
        positive.chunk_id,
        negative.chunk_id,
    ]
    assert results[0].score == results[1].score
    assert [item.source for item in trace[0].contributions] == [
        "bm25",
        "dense",
    ]
    assert trace[0].contributions[0].source_rank == 1
    assert trace[0].contributions[1].source_rank == 2


def test_hybrid_report_recomputes_metrics_gate_and_canonical_identity() -> None:
    config = _config()
    cases = (
        _hybrid_case(
            config=config,
            case_id="case_apple_hybrid",
            company_code="AAPL",
            split="development",
            language="en",
        ),
        _hybrid_case(
            config=config,
            case_id="case_nvidia_hybrid",
            company_code="NVDA",
            split="held_out",
            language="zh-CN",
        ),
    )
    strategies = build_strategy_evaluations(cases)
    gate = evaluate_hybrid_gate(config=config, strategies=strategies)
    run_id = build_hybrid_retrieval_run_id(
        experiment_commit="a" * 40,
        config_fingerprint=config.fingerprint,
        dataset_fingerprint=config.dataset.dataset_fingerprint,
        corpus_fingerprint=config.corpus.corpus_fingerprint,
        index_identity=config.index.index_identity,
        cases=cases,
    )
    report = HybridRetrievalFoundationReport(
        schema_version="1.0",
        report_id="hybrid_retrieval_foundation",
        report_version="hybrid_retrieval_foundation_v1",
        run_id=run_id,
        executed_on=date(2026, 8, 3),
        experiment_commit="a" * 40,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        dataset=config.dataset,
        corpus=config.corpus,
        selection=config.selection,
        embedding=config.embedding,
        index=config.index,
        cases=cases,
        strategies=strategies,
        gate=gate,
        decision=build_hybrid_decision(gate),
        observation=HybridRuntimeObservation(
            case_count=2,
            maximum_query_tokens=24,
            truncated_query_count=0,
            total_query_embedding_seconds=0.02,
            total_bm25_wall_seconds=0.01,
            total_dense_wall_seconds=0.01,
            total_fusion_seconds=0.001,
        ),
        real_index_retrieval_evaluated=True,
        hybrid_retrieval_evaluated=True,
        rrf_evaluated=True,
        debug_replay_available=True,
        live_query_api_available=False,
        answer_path_enabled=False,
        reranker_evaluated=False,
        production_approved=False,
        retrieval_quality_claimable=False,
        limitations=("Synthetic contract test only.",),
    )
    payload = canonical_hybrid_retrieval_report_bytes(report)
    parsed = parse_hybrid_retrieval_report_bytes(payload)

    assert parsed == report
    assert report.gate.passed is True
    assert report.decision.recommended_strategy == "rrf"
    validate_hybrid_retrieval_report_config(report, config)
    for case in report.cases:
        validate_rrf_case(case, config=config)

    drifted = report.model_copy(
        update={
            "decision": report.decision.model_copy(
                update={"recommended_strategy": None}
            )
        }
    )
    with pytest.raises(HybridRetrievalIntegrityError):
        validate_hybrid_retrieval_report_config(drifted, config)


def _hybrid_case(
    *,
    config,
    case_id: str,
    company_code: str,
    split: str,
    language: str,
) -> HybridCaseEvaluation:
    del split
    document_id = f"document_{company_code.lower()}_test"
    positive_block = f"block_{document_id}_p0001_b0001"
    negative_block = f"block_{document_id}_p0001_b0002"
    case = GoldQueryCase(
        case_id=case_id,
        question=f"What amount did {company_code} authorize in the filing?",
        language=language,
        query_type="amount",
        expected_status="ANSWERABLE",
        split="development" if company_code == "AAPL" else "held_out",
        query_filters=GoldQueryFilters(company_codes=(company_code,)),
        relevant_document_ids=(document_id,),
        required_evidence=(
            GoldEvidence(
                evidence_id=f"evidence_{company_code.lower()}",
                document_id=document_id,
                block_id=positive_block,
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=8,
                span="positive",
                relevance_grade=3,
                annotation="Required authorization evidence.",
            ),
        ),
        hard_negatives=(
            HardNegative(
                negative_id=f"negative_{company_code.lower()}",
                document_id=document_id,
                block_id=negative_block,
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=8,
                span="negative",
                negative_type="same_topic_wrong_measure",
                rationale="Confusable but incorrect amount evidence.",
                confusable_with_evidence_ids=(
                    f"evidence_{company_code.lower()}",
                ),
            ),
        ),
        tags=("share_repurchase",),
        leakage_group=f"event_{company_code.lower()}_test",
        annotation_rationale="Synthetic stable-evidence contract test.",
    )
    positive = _result(
        chunk_id=(
            f"chunk_{'1' * 31}{'1' if company_code == 'AAPL' else '3'}"
        ),
        document_id=document_id,
        company_code=company_code,
        block_id=positive_block,
        score=8,
        rank=1,
    )
    negative = _result(
        chunk_id=(
            f"chunk_{'2' * 31}{'2' if company_code == 'AAPL' else '4'}"
        ),
        document_id=document_id,
        company_code=company_code,
        block_id=negative_block,
        score=7,
        rank=2,
    )
    bm25 = evaluate_case(case, (positive, negative))
    dense_results = (
        negative.model_copy(update={"rank": 1, "score": 0.9}),
        positive.model_copy(update={"rank": 2, "score": 0.8}),
    )
    dense = evaluate_case(case, dense_results)
    rrf_results, trace = fuse_rrf(
        bm25_results=bm25.results,
        dense_results=dense.results,
        config=config.rrf,
    )
    rrf = evaluate_case(case, rrf_results)
    return HybridCaseEvaluation(
        query=build_query_bundle(
            case_id=case.case_id,
            question=case.question,
            language=case.language,
            query_type=case.query_type,
            company_codes=case.query_filters.company_codes,
            config=config,
        ),
        query_token_count=24,
        bm25=bm25,
        dense=dense,
        rrf=rrf,
        rrf_trace=trace,
        timing=HybridCaseTiming(
            query_embedding_milliseconds=10,
            bm25_wall_milliseconds=5,
            bm25_engine_milliseconds=2,
            dense_wall_milliseconds=5,
            dense_engine_milliseconds=2,
            fusion_milliseconds=0.5,
        ),
    )


def _result(
    *,
    chunk_id: str,
    document_id: str,
    company_code: str,
    block_id: str,
    score: float,
    rank: int,
) -> RankedRetrievalResult:
    return RankedRetrievalResult(
        rank=rank,
        score=score,
        chunk_id=chunk_id,
        parent_chunk_id=f"parent_{chunk_id.removeprefix('chunk_')}",
        document_id=document_id,
        company_code=company_code,
        page_number=1,
        section_path=("Share repurchase",),
        source_spans=(
            RetrievedSourceSpan(
                block_id=block_id,
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=8,
            ),
        ),
        content_excerpt=f"{company_code} evidence excerpt",
    )


def _config():
    return load_hybrid_retrieval_config(
        Path(__file__).resolve().parents[4]
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
