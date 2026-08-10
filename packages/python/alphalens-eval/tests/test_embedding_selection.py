from datetime import date
from pathlib import Path

import numpy as np
import pytest
from alphalens_eval import (
    CandidateSplitEvaluation,
    DenseCorpusRecord,
    EmbeddingCandidateEvaluation,
    EmbeddingModelSelectionReport,
    EmbeddingRuntimeIdentity,
    EmbeddingRuntimeObservation,
    EmbeddingSelectionIntegrityError,
    build_candidate_split_evaluation,
    build_embedding_selection_run_id,
    canonical_embedding_selection_config_bytes,
    canonical_embedding_selection_report_bytes,
    evaluate_foundation_gate,
    load_embedding_selection_config,
    parse_embedding_selection_config_bytes,
    parse_embedding_selection_report_bytes,
    rank_dense_results,
    select_foundation_candidate,
    validate_embedding_selection_report_config,
)
from alphalens_eval.report import (
    CaseRetrievalMetrics,
    LabelMatch,
)
from alphalens_eval.retrieval import (
    RankedRetrievalResult,
    RetrievedSourceSpan,
)
from pydantic import ValidationError


def test_committed_embedding_selection_config_is_canonical_and_pinned() -> None:
    config = _selection_config()
    payload = canonical_embedding_selection_config_bytes(config)

    assert parse_embedding_selection_config_bytes(payload) == config
    assert (
        config.fingerprint
        == "bf96c431ddfd15b9feb0f5ed78b63595db66c4f28cf5248ae205b688123986bc"
    )
    assert [candidate.model_revision for candidate in config.candidates] == [
        "5617a9f61b028005a4858fdac845db406aefb181",
        "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3",
    ]
    assert config.candidates[0].format_query("raw question") == "raw question"
    assert config.candidates[1].format_query("raw question").endswith(
        "\nQuery:raw question"
    )

    with pytest.raises(
        EmbeddingSelectionIntegrityError,
        match="not canonical",
    ):
        parse_embedding_selection_config_bytes(payload + b"\n")


def test_embedding_selection_config_rejects_unpinned_revision() -> None:
    config = _selection_config()
    payload = config.model_dump(mode="json")
    payload["candidates"][0]["model_revision"] = "main"

    with pytest.raises(ValidationError):
        type(config).model_validate(payload)


def test_dense_ranking_applies_company_filter_and_stable_score_ties() -> None:
    records = (
        _dense_record("1", company_code="AAPL"),
        _dense_record("2", company_code="AAPL"),
        _dense_record("3", company_code="NVDA"),
    )
    vectors = np.asarray(
        (
            (1.0, 0.0),
            (1.0, 0.0),
            (1.0, 0.0),
        ),
        dtype=np.float32,
    )

    results = rank_dense_results(
        query_vector=np.asarray((1.0, 0.0), dtype=np.float32),
        corpus_vectors=vectors,
        records=records,
        company_codes=("AAPL",),
        top_k=10,
        score_precision_decimals=8,
    )

    assert [result.chunk_id for result in results] == [
        f"chunk_{'1' * 32}",
        f"chunk_{'2' * 32}",
    ]
    assert all(result.company_code == "AAPL" for result in results)
    assert [result.score for result in results] == [1.0, 1.0]


def test_foundation_gate_and_selection_do_not_invent_a_tie_breaker() -> None:
    config = _selection_config()
    first = _candidate_evaluation(
        candidate_index=0,
        first_relevant_rank=1,
    )
    second = _candidate_evaluation(
        candidate_index=1,
        first_relevant_rank=1,
    )

    tied = select_foundation_candidate((first, second))

    assert tied.status == "TIED_NO_SELECTION"
    assert tied.selected_candidate_id is None
    assert tied.passing_candidate_ids == (
        "bge-m3",
        "qwen3-embedding-0.6b",
    )

    slower_second = _candidate_evaluation(
        candidate_index=1,
        first_relevant_rank=2,
    )
    selected = select_foundation_candidate((first, slower_second))

    assert selected.status == "FOUNDATION_SELECTED_FOR_INDEXING"
    assert selected.selected_candidate_id == "bge-m3"
    assert selected.production_approved is False
    assert selected.retrieval_quality_claimable is False

    failed = _candidate_evaluation(
        candidate_index=1,
        first_relevant_rank=None,
    )
    assert failed.gate.passed is False
    assert "HELD_OUT_RECALL_AT_10_BELOW_MINIMUM" in failed.gate.failure_reasons
    assert config.selection_policy.minimum_held_out_recall_at_10 == 0.75


def test_embedding_selection_report_is_canonical_and_identity_bound() -> None:
    config = _selection_config()
    candidates = (
        _candidate_evaluation(candidate_index=0, first_relevant_rank=1),
        _candidate_evaluation(candidate_index=1, first_relevant_rank=2),
    )
    decision = select_foundation_candidate(candidates)
    run_id = build_embedding_selection_run_id(
        experiment_commit="a" * 40,
        config_fingerprint=config.fingerprint,
        dataset_fingerprint=config.dataset.dataset_fingerprint,
        corpus_fingerprint=config.corpus.corpus_fingerprint,
        lexical_reference_run_id="b" * 64,
        candidates=candidates,
    )
    report = EmbeddingModelSelectionReport(
        schema_version="1.0",
        report_id="embedding_model_selection_foundation",
        report_version="embedding_model_selection_foundation_v1",
        run_id=run_id,
        executed_on=date(2026, 8, 3),
        experiment_commit="a" * 40,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        dataset=config.dataset,
        corpus=config.corpus,
        lexical_reference_run_id="b" * 64,
        candidates=candidates,
        decision=decision,
        production_approved=False,
        retrieval_quality_claimable=False,
        final_test_available=False,
        adversarial_split_available=False,
        product_retrieval_available=False,
        reranker_evaluated=False,
        limitations=(
            "Synthetic selection report used only for contract testing.",
        ),
    )
    payload = canonical_embedding_selection_report_bytes(report)

    assert parse_embedding_selection_report_bytes(payload) == report
    validate_embedding_selection_report_config(report, config)
    assert len(report.fingerprint) == 64

    drifted = report.model_copy(update={"run_id": "f" * 64})
    with pytest.raises(ValidationError, match="run_id"):
        EmbeddingModelSelectionReport.model_validate(
            drifted.model_dump(mode="json")
        )

    fabricated_gate = type(candidates[0].gate)(
        passed=False,
        held_out_chinese_recall_at_10=(
            candidates[0].gate.held_out_chinese_recall_at_10
        ),
        failure_reasons=(
            "HELD_OUT_RECALL_AT_10_BELOW_MINIMUM",
        ),
    )
    fabricated_candidates = (
        candidates[0].model_copy(update={"gate": fabricated_gate}),
        candidates[1],
    )
    fabricated_report = EmbeddingModelSelectionReport(
        **{
            **report.model_dump(mode="python"),
            "candidates": fabricated_candidates,
            "decision": select_foundation_candidate(
                fabricated_candidates
            ),
        }
    )
    with pytest.raises(
        EmbeddingSelectionIntegrityError,
        match="gate drifted",
    ):
        validate_embedding_selection_report_config(
            fabricated_report,
            config,
        )


def _selection_config():
    root = Path(__file__).resolve().parents[4]
    return load_embedding_selection_config(
        root
        / "configs"
        / "eval"
        / "embedding-model-selection-onnx-int8-v1.json"
    )


def _dense_record(suffix: str, *, company_code: str) -> DenseCorpusRecord:
    return DenseCorpusRecord(
        chunk_id=f"chunk_{suffix * 32}",
        parent_chunk_id=f"parent_{suffix * 32}",
        document_id=f"document_{company_code.lower()}_fixture",
        company_code=company_code,
        page_number=1,
        section_path=("Fixture",),
        source_spans=(
            RetrievedSourceSpan(
                block_id=(
                    f"block_document_{company_code.lower()}_fixture_"
                    "p0001_b0001"
                ),
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=8,
            ),
        ),
        content_excerpt=f"Fixture {suffix}",
    )


def _candidate_evaluation(
    *,
    candidate_index: int,
    first_relevant_rank: int | None,
) -> EmbeddingCandidateEvaluation:
    config = _selection_config()
    candidate = config.candidates[candidate_index]
    development = _split_evaluation(
        split="development",
        first_relevant_rank=first_relevant_rank,
    )
    held_out = _split_evaluation(
        split="held_out",
        first_relevant_rank=first_relevant_rank,
    )
    gate = evaluate_foundation_gate(
        policy=config.selection_policy,
        held_out=held_out,
        runtime_identity_verified=True,
        truncated_input_count=0,
    )
    runtime = EmbeddingRuntimeIdentity(
        candidate_id=candidate.candidate_id,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        candidate_config_fingerprint=candidate.fingerprint,
        runtime_fingerprint=str(candidate_index + 1) * 64,
        execution_provider="CPUExecutionProvider",
        quantization="dynamic_qint8",
        onnx_model_sha256="a" * 64,
        onnx_model_size_bytes=1,
        onnx_data_sha256="b" * 64,
        onnx_data_size_bytes=1,
        tokenizer_files_sha256="c" * 64,
        runtime_identity_verified=True,
    )
    return EmbeddingCandidateEvaluation(
        candidate_id=candidate.candidate_id,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        candidate_config_fingerprint=candidate.fingerprint,
        runtime=runtime,
        observation=EmbeddingRuntimeObservation(
            document_count=10,
            child_count=2610,
            maximum_document_tokens=958,
            maximum_query_tokens=40,
            truncated_input_count=0,
            embedding_seconds=100,
            query_embedding_seconds=1,
            retrieval_seconds=1,
            contexts_per_second=1,
            cache_created_document_count=10,
            cache_reused_document_count=0,
        ),
        development=development,
        held_out=held_out,
        gate=gate,
    )


def _split_evaluation(
    *,
    split: str,
    first_relevant_rank: int | None,
) -> CandidateSplitEvaluation:
    cases = tuple(
        _case_metrics(
            case_id=f"{split}_{index}",
            language="zh-CN" if index >= 6 else "en",
            first_relevant_rank=first_relevant_rank,
        )
        for index in range(8)
    )
    return build_candidate_split_evaluation(
        split=split,  # type: ignore[arg-type]
        cases=cases,
    )


def _case_metrics(
    *,
    case_id: str,
    language: str,
    first_relevant_rank: int | None,
) -> CaseRetrievalMetrics:
    results = tuple(
        _ranked_result(rank, positive=rank == first_relevant_rank)
        for rank in range(1, (first_relevant_rank or 0) + 1)
    )
    evidence_match = LabelMatch(
        label_id=f"ev_{case_id}",
        first_rank=first_relevant_rank,
        chunk_id=(
            results[first_relevant_rank - 1].chunk_id
            if first_relevant_rank is not None
            else None
        ),
    )
    recall = 1.0 if first_relevant_rank is not None else 0.0
    reciprocal_rank = (
        round(1 / first_relevant_rank, 6)
        if first_relevant_rank is not None
        else 0.0
    )
    ndcg = (
        round(1 / np.log2(first_relevant_rank + 1), 6)
        if first_relevant_rank is not None
        else 0.0
    )
    failures = (
        ()
        if first_relevant_rank == 1
        else (
            ("NO_RESULTS", "MISS_AT_5", "NO_RELEVANT_IN_TOP_10")
            if first_relevant_rank is None
            else ()
        )
    )
    return CaseRetrievalMetrics(
        case_id=case_id,
        question=f"Fixture question for {case_id}",
        language=language,  # type: ignore[arg-type]
        query_type="amount",
        tags=("fixture",),
        returned_result_count=len(results),
        required_evidence_count=1,
        covered_evidence_at_5=int(
            first_relevant_rank is not None and first_relevant_rank <= 5
        ),
        covered_evidence_at_10=int(
            first_relevant_rank is not None and first_relevant_rank <= 10
        ),
        recall_at_5=recall,
        recall_at_10=recall,
        reciprocal_rank=reciprocal_rank,
        ndcg_at_10=ndcg,
        first_relevant_rank=first_relevant_rank,
        first_hard_negative_rank=None,
        hard_negative_outranked_positive=False,
        evidence_matches=(evidence_match,),
        hard_negative_matches=(
            LabelMatch(label_id=f"neg_{case_id}"),
        ),
        failure_codes=failures,  # type: ignore[arg-type]
        results=results,
    )


def _ranked_result(
    rank: int,
    *,
    positive: bool,
) -> RankedRetrievalResult:
    block_suffix = "evidence" if positive else "filler"
    return RankedRetrievalResult(
        rank=rank,
        score=round(1 - rank / 10, 8),
        chunk_id=f"chunk_{rank:032x}",
        parent_chunk_id=f"parent_{rank:032x}",
        document_id="document_test_fixture",
        company_code="TEST",
        page_number=1,
        section_path=("Fixture",),
        source_spans=(
            RetrievedSourceSpan(
                block_id=(
                    f"block_document_test_fixture_{block_suffix}_"
                    "p0001_b0001"
                ),
                page_index=0,
                page_number=1,
                start_char=0,
                end_char=8,
            ),
        ),
        content_excerpt=f"Fixture result {rank}",
    )
