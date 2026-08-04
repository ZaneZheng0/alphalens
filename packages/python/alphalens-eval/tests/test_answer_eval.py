from datetime import date
from pathlib import Path

from alphalens_core.answer import (
    AnswerInputPack,
    AnswerRect,
    AnswerSourceSpan,
    CalculationAnswerEvidence,
    DocumentAnswerEvidence,
    load_structured_answer_config,
)
from alphalens_eval.answer import (
    AnswerEvalCase,
    AnswerEvalDataset,
    aggregate_answer_eval_metrics,
    build_answer_eval_report,
    evaluate_answer_dataset,
)


def test_answer_eval_accepts_valid_cases_and_rejects_mutations() -> None:
    config = load_structured_answer_config(
        _root()
        / "configs"
        / "answer"
        / "structured-answer-validation-v1.json"
    )
    dataset = _dataset(config.fingerprint)

    results = evaluate_answer_dataset(dataset, config=config)
    aggregate = aggregate_answer_eval_metrics(results)
    report = build_answer_eval_report(
        dataset=dataset,
        cases=results,
        config=config,
        executed_on=date(2026, 8, 4),
    )

    assert all(result.passed for result in results)
    assert aggregate.outcome_accuracy == 1.0
    assert aggregate.valid_case_acceptance_rate == 1.0
    assert aggregate.invalid_case_rejection_rate == 1.0
    assert aggregate.citation_resolution_rate == 1.0
    assert aggregate.numeric_failure_detection_rate == 1.0
    assert aggregate.temporal_failure_detection_rate == 1.0
    assert aggregate.locator_injection_rejection_rate == 1.0
    assert aggregate.unvalidated_answer_delta_rate == 0.0
    assert report.status == "STRUCTURED_ANSWER_VALIDATION_VALID"
    assert len(report.run_id) == 64
    assert len(report.fingerprint) == 64


def _dataset(config_fingerprint: str) -> AnswerEvalDataset:
    cases = (
        _case("aapl_valid", "development", "AAPL", "none", "ACCEPTED"),
        _case(
            "aapl_wrong_percentage",
            "development",
            "AAPL",
            "wrong_percentage",
            "VALIDATION_REJECTED",
            "claim_percentages_supported",
        ),
        _case(
            "aapl_missing_citation",
            "development",
            "AAPL",
            "missing_citation",
            "SCHEMA_REJECTED",
            "candidate_schema_rejected",
        ),
        _case("nvda_valid", "held_out", "NVDA", "none", "ACCEPTED"),
        _case(
            "nvda_future_date",
            "held_out",
            "NVDA",
            "future_date",
            "VALIDATION_REJECTED",
            "claim_dates_supported",
        ),
        _case(
            "nvda_locator_injection",
            "held_out",
            "NVDA",
            "source_locator_injection",
            "SCHEMA_REJECTED",
            "provider_locator_rejected",
        ),
        _case(
            "nvda_unsupported_number",
            "held_out",
            "NVDA",
            "unsupported_number",
            "VALIDATION_REJECTED",
            "claim_plain_numbers_supported",
        ),
        _case(
            "nvda_unknown_evidence",
            "held_out",
            "NVDA",
            "unknown_evidence",
            "VALIDATION_REJECTED",
            "citation_id_allowlisted",
        ),
    )
    return AnswerEvalDataset(
        schema_version="1.0",
        dataset_id="structured_answer_validation_foundation",
        dataset_version="structured_answer_validation_foundation_v1",
        frozen_on=date(2026, 8, 4),
        answer_config_version="structured-answer-validation-v1",
        answer_config_fingerprint=config_fingerprint,
        agent_config_version="single-agent-tools-v1",
        agent_config_fingerprint=(
            "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
        ),
        market_data_dataset_version="filing_event_market_snapshot_v1",
        market_data_fingerprint=_market_fingerprint(),
        inputs=(_input("AAPL"), _input("NVDA")),
        cases=cases,
        company_count=2,
        adversarial_split_available=False,
        semantic_entailment_evaluated=False,
        production_approved=False,
        limitations=("Deterministic contract test.",),
    )


def _case(
    case_id,
    split,
    company,
    mutation,
    expected,
    failed_code=None,
):
    return AnswerEvalCase(
        case_id=case_id,
        split=split,
        company_code=company,
        mutation=mutation,
        expected_outcome=expected,
        expected_failed_code=failed_code,
        tags=(mutation,),
        annotation_rationale=(
            "Frozen deterministic M15 validator behavior for this mutation."
        ),
    )


def _input(company: str) -> AnswerInputPack:
    is_apple = company == "AAPL"
    published = date(2025, 5, 2) if is_apple else date(2024, 8, 28)
    event_session = date(2025, 5, 5) if is_apple else date(2024, 8, 29)
    end = date(2025, 5, 6) if is_apple else date(2024, 8, 30)
    symbol_return = -0.0333091178 if is_apple else -0.0497241369
    benchmark_return = -0.0140446123 if is_apple else 0.0095898672
    excess_return = -0.0192645055 if is_apple else -0.0593140041
    document_id = (
        "document_apple_2025_q2_10q"
        if is_apple
        else "document_nvidia_fy2025_q2_10q"
    )
    page = 25 if is_apple else 20
    document = DocumentAnswerEvidence(
        evidence_id="E1",
        document_id=document_id,
        company_code="AAPL" if is_apple else "NVDA",
        title=(
            "Apple Inc. FY2025 Q2 Form 10-Q"
            if is_apple
            else "NVIDIA Corporation FY2025 Q2 Form 10-Q"
        ),
        published_date=published,
        page_number=page,
        section_path=("Share repurchase disclosure",),
        quote=(
            "The filing disclosed share repurchase activity and authorization "
            "availability."
        ),
        content_url=f"/api/v1/documents/{document_id}/content",
        source_spans=(
            AnswerSourceSpan(
                block_id=f"block_{company.lower()}_q2",
                page_index=page - 1,
                page_number=page,
                start_char=0,
                end_char=80,
                bbox=AnswerRect(x0=0.1, y0=0.2, x1=0.9, y1=0.4),
            ),
        ),
    )
    calculation = CalculationAnswerEvidence(
        evidence_id="C1",
        symbol="AAPL" if is_apple else "NVDA",
        benchmark="SPY",
        method="close_to_close_after_publication_v1",
        market_data_dataset_version="filing_event_market_snapshot_v1",
        market_data_fingerprint=_market_fingerprint(),
        publication_date=published,
        baseline_date=published,
        event_session_date=event_session,
        end_date=end,
        window_sessions=2,
        symbol_return=symbol_return,
        benchmark_return=benchmark_return,
        excess_return=excess_return,
        formula=(
            "(end_adjusted_close / baseline_adjusted_close) - 1; "
            "excess = symbol_return - benchmark_return"
        ),
        assumptions=("Publication time was unavailable.",),
    )
    return AnswerInputPack(
        schema_version="1.0",
        input_mode="agent_event_return",
        query=f"Calculate {company} event return.",
        company_code="AAPL" if is_apple else "NVDA",
        as_of=published,
        current_document_id=document_id,
        current_document_published_date=published,
        context_fingerprint=("1" if is_apple else "2") * 64,
        agent_config_fingerprint=(
            "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
        ),
        document_evidence=(document,),
        calculation_evidence=(calculation,),
        allowed_evidence_ids=("E1", "C1"),
        assumptions=calculation.assumptions,
    )


def _market_fingerprint() -> str:
    return "b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187"


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
