# ruff: noqa: RUF001
"""Provider-neutral M15 Answer adapter and deterministic offline baseline."""

from typing import Protocol

from alphalens_core.answer.models import (
    AnswerClaimCandidate,
    AnswerInputPack,
    ResearchAnswerCandidate,
)


class AnswerProviderExecutionError(RuntimeError):
    """Stable failure raised by a bounded Answer Provider."""

    def __init__(self, *, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class AnswerProviderAdapter(Protocol):
    """One provider-specific implementation behind the M15 contract."""

    @property
    def provider_id(self) -> str: ...

    def generate(self, value: AnswerInputPack) -> ResearchAnswerCandidate: ...


class DeterministicOfflineAnswerProvider:
    """Credential-free deterministic provider for CI and Compose acceptance."""

    @property
    def provider_id(self) -> str:
        return "deterministic-offline-template-v1"

    def generate(self, value: AnswerInputPack) -> ResearchAnswerCandidate:
        if (
            value.input_mode != "agent_event_return"
            or len(value.document_evidence) != 1
            or len(value.calculation_evidence) != 1
        ):
            raise AnswerProviderExecutionError(
                code="answer_provider_input_not_supported",
                message=(
                    "deterministic offline provider currently requires one "
                    "Agent event-return input"
                ),
            )
        document = value.document_evidence[0]
        calculation = value.calculation_evidence[0]
        event_summary = (
            f"截至 {value.as_of.isoformat()}，{value.company_code} 当前用于本次"
            f"事件研究的 Filing 发布于 {document.published_date.isoformat()}，"
            "其中包含经过检索和页面检查的股票回购披露。"
        )
        core_conclusion = (
            f"{calculation.symbol} 在公告后 {calculation.window_sessions} 个交易日"
            f"窗口内相对 {calculation.benchmark} 的超额收益为 "
            f"{_percentage(calculation.excess_return)}。"
        )
        announcement_reason = (
            "当前 Evidence 可以确认回购活动与授权披露，但不足以把文本扩展为"
            "独立的管理层因果动机判断。"
        )
        event_window_performance = (
            f"从 {calculation.event_session_date.isoformat()} 到 "
            f"{calculation.end_date.isoformat()}，{calculation.symbol} 收益为 "
            f"{_percentage(calculation.symbol_return)}，"
            f"{calculation.benchmark} 收益为 "
            f"{_percentage(calculation.benchmark_return)}，超额收益为 "
            f"{_percentage(calculation.excess_return)}。"
        )
        current_effective_version = (
            f"As-Of {value.as_of.isoformat()} 的当前 Filing 发布于 "
            f"{value.current_document_published_date.isoformat()}；"
            "本答案未使用该日期之后发布的文档。"
        )
        risk = (
            f"由于缺少盘中发布时间，计算使用 "
            f"{calculation.baseline_date.isoformat()} 的对齐收盘价作为基准，"
            f"并从 {calculation.event_session_date.isoformat()} 开始统计。"
        )
        claims = (
            AnswerClaimCandidate(
                claim_id="claim_event_summary",
                section="event_summary",
                text=event_summary,
                evidence_ids=(document.evidence_id,),
            ),
            AnswerClaimCandidate(
                claim_id="claim_core_conclusion",
                section="core_conclusion",
                text=core_conclusion,
                evidence_ids=(calculation.evidence_id,),
            ),
            AnswerClaimCandidate(
                claim_id="claim_announcement_reason",
                section="announcement_reason",
                text=announcement_reason,
                evidence_ids=(document.evidence_id,),
            ),
            AnswerClaimCandidate(
                claim_id="claim_event_window_performance",
                section="event_window_performance",
                text=event_window_performance,
                evidence_ids=(calculation.evidence_id,),
            ),
            AnswerClaimCandidate(
                claim_id="claim_current_effective_version",
                section="current_effective_version",
                text=current_effective_version,
                evidence_ids=(document.evidence_id,),
            ),
            AnswerClaimCandidate(
                claim_id="claim_risk_event_time",
                section="risks_and_limitations",
                text=risk,
                evidence_ids=(calculation.evidence_id,),
            ),
        )
        return ResearchAnswerCandidate(
            schema_version="1.0",
            provider_id="deterministic-offline-template-v1",
            status="ANSWERABLE",
            event_summary=event_summary,
            core_conclusion=core_conclusion,
            announcement_reason=announcement_reason,
            event_window_performance=event_window_performance,
            current_effective_version=current_effective_version,
            risks_and_limitations=(risk,),
            claims=claims,
            conflicts=(),
        )


def _percentage(value: float) -> str:
    return f"{value * 100:.2f}%"
