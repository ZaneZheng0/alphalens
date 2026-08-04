"""Validate or deliberately regenerate the frozen M15 Answer Eval artifacts."""

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.agent import (
    load_market_data_snapshot,
    load_single_agent_config,
)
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
    build_answer_eval_report,
    evaluate_answer_dataset,
    load_answer_eval_dataset,
    load_answer_eval_report,
    validate_answer_eval_report,
)

ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = (
    ROOT
    / "data"
    / "eval"
    / "gold"
    / "structured-answer-validation-foundation-v1.json"
)
REPORT_PATH = (
    ROOT
    / "data"
    / "eval"
    / "runs"
    / "structured-answer-validation-foundation-v1.json"
)
ANSWER_CONFIG_PATH = (
    ROOT / "configs" / "answer" / "structured-answer-validation-v1.json"
)
AGENT_CONFIG_PATH = (
    ROOT / "configs" / "agent" / "single-agent-tools-v1.json"
)
MARKET_PATH = (
    ROOT / "data" / "market" / "filing-event-market-snapshot-v1.json"
)
EXECUTED_ON = date(2026, 8, 4)

EXPECTED_AGENT_CONFIG_FINGERPRINT = (
    "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
)
EXPECTED_MARKET_DATA_FINGERPRINT = (
    "b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187"
)
EXPECTED_ANSWER_CONFIG_FINGERPRINT = (
    "dd7dfee670b659b296f4249d66831638ef037d78ee0bd63e132604ca4a6e7324"
)
EXPECTED_DATASET_FINGERPRINT = (
    "72067fd920003298482dcf56f64083184c5740cc46005a0e4698fb9869776187"
)
EXPECTED_REPORT_FINGERPRINT = (
    "896e45a96108ab6b5ba8efb3b367a3735c1cb50a2243122ce96fe37f0adff3e6"
)
EXPECTED_RUN_ID = (
    "6dc235830b80ab9f13ff69ca09560fdb14d1279711c6fe5f4b82293b3160219f"
)


def main() -> None:
    args = _parse_arguments()
    answer_config = load_structured_answer_config(ANSWER_CONFIG_PATH)
    agent_config = load_single_agent_config(AGENT_CONFIG_PATH)
    market = load_market_data_snapshot(MARKET_PATH)
    _validate_upstream(
        answer_fingerprint=answer_config.fingerprint,
        agent_fingerprint=agent_config.fingerprint,
        market_fingerprint=market.fingerprint,
    )
    if args.write:
        dataset = _build_dataset(
            answer_fingerprint=answer_config.fingerprint,
            agent_fingerprint=agent_config.fingerprint,
            market_fingerprint=market.fingerprint,
        )
        cases = evaluate_answer_dataset(dataset, config=answer_config)
        report = build_answer_eval_report(
            dataset=dataset,
            cases=cases,
            config=answer_config,
            executed_on=EXECUTED_ON,
        )
        DATASET_PATH.write_text(
            f"{dataset.model_dump_json(indent=2)}\n",
            encoding="utf-8",
        )
        REPORT_PATH.write_text(
            f"{report.model_dump_json(indent=2)}\n",
            encoding="utf-8",
        )
    dataset = load_answer_eval_dataset(DATASET_PATH)
    report = load_answer_eval_report(REPORT_PATH)
    if (
        dataset.answer_config_fingerprint != answer_config.fingerprint
        or dataset.agent_config_fingerprint != agent_config.fingerprint
        or dataset.market_data_fingerprint != market.fingerprint
    ):
        raise ValueError("M15 Dataset conflicts with frozen upstream identities")
    cases = evaluate_answer_dataset(dataset, config=answer_config)
    validate_answer_eval_report(
        report,
        dataset=dataset,
        cases=cases,
        config=answer_config,
    )
    if not args.write:
        _validate_frozen_identities(
            dataset_fingerprint=dataset.fingerprint,
            report_fingerprint=report.fingerprint,
            run_id=report.run_id,
        )
    print(
        json.dumps(
            {
                "status": "M15_STRUCTURED_ANSWER_VALIDATION_VALID",
                "write_mode": args.write,
                "answer_config_fingerprint": answer_config.fingerprint,
                "agent_config_fingerprint": agent_config.fingerprint,
                "market_data_fingerprint": market.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "case_count": report.aggregate.case_count,
                "passed_case_count": report.aggregate.passed_case_count,
                "outcome_accuracy": report.aggregate.outcome_accuracy,
                "valid_case_acceptance_rate": (
                    report.aggregate.valid_case_acceptance_rate
                ),
                "invalid_case_rejection_rate": (
                    report.aggregate.invalid_case_rejection_rate
                ),
                "citation_resolution_rate": (
                    report.aggregate.citation_resolution_rate
                ),
                "numeric_failure_detection_rate": (
                    report.aggregate.numeric_failure_detection_rate
                ),
                "temporal_failure_detection_rate": (
                    report.aggregate.temporal_failure_detection_rate
                ),
                "locator_injection_rejection_rate": (
                    report.aggregate.locator_injection_rejection_rate
                ),
                "unvalidated_answer_delta_rate": (
                    report.aggregate.unvalidated_answer_delta_rate
                ),
                "model_called": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _build_dataset(
    *,
    answer_fingerprint: str,
    agent_fingerprint: str,
    market_fingerprint: str,
) -> AnswerEvalDataset:
    cases = (
        _case("aapl_valid", "development", "AAPL", "none", "ACCEPTED"),
        _case(
            "aapl_unknown_evidence",
            "development",
            "AAPL",
            "unknown_evidence",
            "VALIDATION_REJECTED",
            "citation_id_allowlisted",
        ),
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
        _case(
            "aapl_locator_injection",
            "development",
            "AAPL",
            "source_locator_injection",
            "SCHEMA_REJECTED",
            "provider_locator_rejected",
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
            "nvda_unsupported_number",
            "held_out",
            "NVDA",
            "unsupported_number",
            "VALIDATION_REJECTED",
            "claim_plain_numbers_supported",
        ),
        _case(
            "nvda_wrong_currency",
            "held_out",
            "NVDA",
            "wrong_currency",
            "VALIDATION_REJECTED",
            "claim_currency_values_supported",
        ),
        _case(
            "nvda_wrong_percentage",
            "held_out",
            "NVDA",
            "wrong_percentage",
            "VALIDATION_REJECTED",
            "claim_percentages_supported",
        ),
    )
    return AnswerEvalDataset(
        schema_version="1.0",
        dataset_id="structured_answer_validation_foundation",
        dataset_version="structured_answer_validation_foundation_v1",
        frozen_on=EXECUTED_ON,
        answer_config_version="structured-answer-validation-v1",
        answer_config_fingerprint=answer_fingerprint,
        agent_config_version="single-agent-tools-v1",
        agent_config_fingerprint=agent_fingerprint,
        market_data_dataset_version="filing_event_market_snapshot_v1",
        market_data_fingerprint=market_fingerprint,
        inputs=(
            _input("AAPL", market_fingerprint=market_fingerprint),
            _input("NVDA", market_fingerprint=market_fingerprint),
        ),
        cases=cases,
        company_count=2,
        adversarial_split_available=False,
        semantic_entailment_evaluated=False,
        production_approved=False,
        limitations=(
            "The deterministic provider evaluates Answer contracts and does "
            "not represent cloud-LLM generation quality.",
            "AAPL remains development and NVDA remains company-held-out; no "
            "third-company final-test split exists.",
            "Semantic entailment, PDF.js interaction, multimodal Evidence, "
            "restart durability, and production approval are out of scope.",
        ),
    )


def _case(
    case_id: str,
    split: Literal["development", "held_out"],
    company: Literal["AAPL", "NVDA"],
    mutation,
    expected,
    failed_code: str | None = None,
) -> AnswerEvalCase:
    return AnswerEvalCase(
        case_id=case_id,
        split=split,
        company_code=company,
        mutation=mutation,
        expected_outcome=expected,
        expected_failed_code=failed_code,
        tags=(mutation, "fail_closed" if mutation != "none" else "valid"),
        annotation_rationale=(
            "Manually frozen expected M15 Provider and Validator behavior for "
            "this bounded mutation."
        ),
    )


def _input(
    company: Literal["AAPL", "NVDA"],
    *,
    market_fingerprint: str,
) -> AnswerInputPack:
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
    quote = (
        "The Filing disclosed share repurchase activity and authorization "
        "availability in the current report."
    )
    document = DocumentAnswerEvidence(
        evidence_id="E1",
        document_id=document_id,
        company_code=company,
        title=(
            "Apple Inc. FY2025 Q2 Form 10-Q"
            if is_apple
            else "NVIDIA Corporation FY2025 Q2 Form 10-Q"
        ),
        published_date=published,
        page_number=page,
        section_path=("Share repurchase disclosure",),
        quote=quote,
        content_url=f"/api/v1/documents/{document_id}/content",
        source_spans=(
            AnswerSourceSpan(
                block_id=f"block_{company.lower()}_q2_answer_eval",
                page_index=page - 1,
                page_number=page,
                start_char=0,
                end_char=len(quote),
                bbox=AnswerRect(x0=0.1, y0=0.2, x1=0.9, y1=0.4),
            ),
        ),
    )
    calculation = CalculationAnswerEvidence(
        evidence_id="C1",
        symbol=company,
        benchmark="SPY",
        method="close_to_close_after_publication_v1",
        market_data_dataset_version="filing_event_market_snapshot_v1",
        market_data_fingerprint=market_fingerprint,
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
        assumptions=(
            "Publication time was unavailable; the first following aligned "
            "session starts the event window.",
        ),
    )
    return AnswerInputPack(
        schema_version="1.0",
        input_mode="agent_event_return",
        query=f"Calculate {company} filing event return versus SPY.",
        company_code=company,
        as_of=published,
        current_document_id=document_id,
        current_document_published_date=published,
        context_fingerprint=("1" if is_apple else "2") * 64,
        agent_config_fingerprint=EXPECTED_AGENT_CONFIG_FINGERPRINT,
        document_evidence=(document,),
        calculation_evidence=(calculation,),
        allowed_evidence_ids=("E1", "C1"),
        assumptions=calculation.assumptions,
    )


def _validate_upstream(
    *,
    answer_fingerprint: str,
    agent_fingerprint: str,
    market_fingerprint: str,
) -> None:
    if (
        answer_fingerprint != EXPECTED_ANSWER_CONFIG_FINGERPRINT
        or agent_fingerprint != EXPECTED_AGENT_CONFIG_FINGERPRINT
        or market_fingerprint != EXPECTED_MARKET_DATA_FINGERPRINT
    ):
        raise ValueError("M15 upstream identity changed without a new version")


def _validate_frozen_identities(
    *,
    dataset_fingerprint: str,
    report_fingerprint: str,
    run_id: str,
) -> None:
    if (
        dataset_fingerprint != EXPECTED_DATASET_FINGERPRINT
        or report_fingerprint != EXPECTED_REPORT_FINGERPRINT
        or run_id != EXPECTED_RUN_ID
    ):
        raise ValueError("M15 Eval identity changed without a new freeze")


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write canonical M15 Dataset and Report before freezing IDs.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
