# ruff: noqa: RUF001

from datetime import date
from pathlib import Path

import pytest
from alphalens_core.answer import (
    AnswerClaimCandidate,
    AnswerInputPack,
    AnswerPipeline,
    AnswerRect,
    AnswerSourceSpan,
    CalculationAnswerEvidence,
    DeterministicOfflineAnswerProvider,
    DocumentAnswerEvidence,
    ResearchAnswerCandidate,
    load_structured_answer_config,
    validate_and_resolve_answer,
)
from pydantic import ValidationError


def test_offline_answer_pipeline_resolves_claim_level_citations() -> None:
    config = _config()
    pipeline = AnswerPipeline(
        config=config,
        provider=DeterministicOfflineAnswerProvider(),
    )

    result = pipeline.run(_input())

    assert result.accepted is True
    assert result.answer is not None
    assert result.answer.status == "ANSWERABLE"
    assert result.answer.core_conclusion.endswith("-5.93%。")
    assert len(result.answer.claims) == 6
    assert len(result.citations) == 6
    assert result.validation_report.status == "PASS"
    assert result.model_called is False
    assert result.runtime_network_access is False
    assert result.unvalidated_answer_delta_emitted is False
    document_citation = next(
        item for item in result.citations if item.evidence_id == "E1"
    )
    calculation_citation = next(
        item for item in result.citations if item.evidence_id == "C1"
    )
    assert document_citation.locator_type == "pdf_source"
    assert document_citation.page_number == 20
    assert document_citation.block_id == "block_nvda_q2_p20"
    assert document_citation.content_url is not None
    assert document_citation.content_url.endswith("/content")
    assert calculation_citation.locator_type == "calculation_record"
    assert calculation_citation.document_id is None
    assert calculation_citation.calculation_method == (
        "close_to_close_after_publication_v1"
    )
    assert result.fingerprint == result.fingerprint
    pipeline.close()


def test_unknown_evidence_id_fails_closed() -> None:
    config = _config()
    provider = DeterministicOfflineAnswerProvider()
    candidate = provider.generate(_input())
    first = candidate.claims[0].model_copy(
        update={"evidence_ids": ("E99",)}
    )
    invalid = candidate.model_copy(
        update={"claims": (first, *candidate.claims[1:])}
    )

    result = validate_and_resolve_answer(
        config=config,
        input_pack=_input(),
        candidate=invalid,
    )

    assert result.accepted is False
    assert result.answer is None
    assert result.citations == ()
    assert "citation_id_allowlisted" in result.validation_report.failed_codes


def test_wrong_percentage_fails_numeric_validation() -> None:
    config = _config()
    provider = DeterministicOfflineAnswerProvider()
    candidate = provider.generate(_input())
    wrong_text = (
        "NVDA 在公告后 2 个交易日窗口内相对 SPY 的超额收益为 -1.00%。"
    )
    claims = tuple(
        claim.model_copy(update={"text": wrong_text})
        if claim.section == "core_conclusion"
        else claim
        for claim in candidate.claims
    )
    invalid = candidate.model_copy(
        update={"core_conclusion": wrong_text, "claims": claims}
    )

    result = validate_and_resolve_answer(
        config=config,
        input_pack=_input(),
        candidate=invalid,
    )

    assert result.accepted is False
    assert "claim_percentages_supported" in (
        result.validation_report.failed_codes
    )


def test_future_date_fails_temporal_validation() -> None:
    config = _config()
    provider = DeterministicOfflineAnswerProvider()
    candidate = provider.generate(_input())
    wrong_text = (
        "As-Of 2025-01-01 的当前 Filing 发布于 2024-08-28；"
        "本答案未使用该日期之后发布的文档。"
    )
    claims = tuple(
        claim.model_copy(update={"text": wrong_text})
        if claim.section == "current_effective_version"
        else claim
        for claim in candidate.claims
    )
    invalid = candidate.model_copy(
        update={"current_effective_version": wrong_text, "claims": claims}
    )

    result = validate_and_resolve_answer(
        config=config,
        input_pack=_input(),
        candidate=invalid,
    )

    assert result.accepted is False
    assert "claim_dates_supported" in result.validation_report.failed_codes


def test_candidate_contract_rejects_missing_citation_and_source_locator() -> None:
    candidate = DeterministicOfflineAnswerProvider().generate(_input())
    payload = candidate.model_dump(mode="json")
    payload["claims"][0]["evidence_ids"] = []
    with pytest.raises(ValidationError):
        ResearchAnswerCandidate.model_validate(payload)

    claim_payload = candidate.claims[0].model_dump(mode="json")
    claim_payload["page_number"] = 20
    with pytest.raises(ValidationError):
        AnswerClaimCandidate.model_validate(claim_payload)


def test_answer_config_has_stable_identity_and_strict_sections() -> None:
    config = _config()

    assert config.config_version == "structured-answer-validation-v1"
    assert len(config.fingerprint) == 64
    assert config.answer_schema.required_sections == (
        "event_summary",
        "core_conclusion",
        "announcement_reason",
        "event_window_performance",
        "current_effective_version",
        "risks_and_limitations",
    )


def _input() -> AnswerInputPack:
    document = DocumentAnswerEvidence(
        evidence_id="E1",
        document_id="document_nvidia_fy2025_q2_10q",
        company_code="NVDA",
        title="NVIDIA Corporation FY2025 Q2 Form 10-Q",
        published_date=date(2024, 8, 28),
        page_number=20,
        section_path=("Capital Return Program",),
        quote=(
            "During the second quarter we repurchased shares. On August 26, "
            "2024, the Board approved an additional $50.0 billion and "
            "$53.9 billion was available for repurchase."
        ),
        content_url=(
            "/api/v1/documents/document_nvidia_fy2025_q2_10q/content"
        ),
        source_spans=(
            AnswerSourceSpan(
                block_id="block_nvda_q2_p20",
                page_index=19,
                page_number=20,
                start_char=0,
                end_char=174,
                bbox=AnswerRect(x0=0.1, y0=0.2, x1=0.9, y1=0.5),
            ),
        ),
    )
    calculation = CalculationAnswerEvidence(
        evidence_id="C1",
        symbol="NVDA",
        benchmark="SPY",
        method="close_to_close_after_publication_v1",
        market_data_dataset_version="filing_event_market_snapshot_v1",
        market_data_fingerprint=(
            "b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187"
        ),
        publication_date=date(2024, 8, 28),
        baseline_date=date(2024, 8, 28),
        event_session_date=date(2024, 8, 29),
        end_date=date(2024, 8, 30),
        window_sessions=2,
        symbol_return=-0.0497241369,
        benchmark_return=0.0095898672,
        excess_return=-0.0593140041,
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
        query=(
            "As of 2024-08-28 calculate NVIDIA share repurchase event return "
            "versus SPY for two trading days."
        ),
        company_code="NVDA",
        as_of=date(2024, 8, 28),
        current_document_id="document_nvidia_fy2025_q2_10q",
        current_document_published_date=date(2024, 8, 28),
        context_fingerprint="2" * 64,
        agent_config_fingerprint=(
            "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
        ),
        document_evidence=(document,),
        calculation_evidence=(calculation,),
        allowed_evidence_ids=("E1", "C1"),
        assumptions=calculation.assumptions,
    )


def _config():
    return load_structured_answer_config(
        _root()
        / "configs"
        / "answer"
        / "structured-answer-validation-v1.json"
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
