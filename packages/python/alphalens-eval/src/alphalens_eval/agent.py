"""Deterministic evaluation contracts for the bounded M14 Agent."""

import hashlib
import json
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import Literal, cast

from alphalens_core.agent import (
    AgentPlan,
    AgentPlannerRequest,
    SingleAgentConfig,
    ToolName,
    plan_agent_task,
)
from alphalens_core.retrieval import ControlledRetrievalConfig
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    model_validator,
)

SHA256_PATTERN = r"^[0-9a-f]{64}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"

AgentEvalStatus = Literal[
    "EXECUTE",
    "DIRECT_RETRIEVAL",
    "CLARIFICATION_REQUIRED",
    "REFUSED",
    "ROUTE_DEFERRED",
]
AgentEvalSplit = Literal["development", "held_out", "adversarial"]
AgentEvalActualStatus = AgentEvalStatus | Literal["PLANNER_ERROR"]


class AgentEvalError(ValueError):
    """Raised when an Agent Eval artifact cannot be trusted."""


class AgentEvalIntegrityError(AgentEvalError):
    """Raised when an Agent Eval identity or metric drifts."""


class AgentEvalModel(BaseModel):
    """Immutable strict M14 evaluation value."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class AgentEvalExpectedOutcome(AgentEvalModel):
    """Expected planner contract for one Agent Eval Case."""

    status: AgentEvalStatus
    route: Literal[
        "text_rag",
        "temporal_rag",
        "agentic_mixed",
        "multimodal",
    ]
    company_code: Literal["AAPL", "NVDA"] | None = None
    event_as_of: date | None = None
    window_sessions: int | None = Field(default=None, ge=1, le=20)
    tool_names: tuple[ToolName, ...] = ()
    argument_previews: tuple[dict[str, JsonValue], ...] = ()

    @model_validator(mode="after")
    def validate_expected(self) -> "AgentEvalExpectedOutcome":
        if self.status == "EXECUTE":
            if (
                self.route != "agentic_mixed"
                or self.company_code is None
                or self.event_as_of is None
                or self.window_sessions is None
                or self.tool_names
                != (
                    "search_documents",
                    "inspect_document_artifact",
                    "query_market_data",
                    "calculate_event_return",
                )
                or len(self.argument_previews) != 4
            ):
                raise ValueError(
                    "execute Agent Eval outcomes require the complete "
                    "four-tool contract"
                )
        elif self.tool_names or self.argument_previews:
            raise ValueError(
                "stopped Agent Eval outcomes cannot expose tool calls"
            )
        return self


class AgentEvalCase(AgentEvalModel):
    """One frozen Agent planner and tool-contract Case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: AgentEvalSplit
    request: AgentPlannerRequest
    expected: AgentEvalExpectedOutcome
    tags: tuple[str, ...] = Field(min_length=1)
    annotation_rationale: str = Field(min_length=10)

    @model_validator(mode="after")
    def validate_case(self) -> "AgentEvalCase":
        if (
            self.request.explicit_company_code is not None
            and self.expected.company_code is not None
            and self.request.explicit_company_code
            != self.expected.company_code
        ):
            raise ValueError("Agent Eval company identity does not match")
        return self


class AgentEvalDataset(AgentEvalModel):
    """Canonical M14 Agent Eval Dataset."""

    schema_version: Literal["1.0"]
    dataset_id: Literal["single_agent_tools_foundation"]
    dataset_version: Literal["single_agent_tools_foundation_v1"]
    frozen_on: date
    config_version: Literal["single-agent-tools-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_config_version: Literal["controlled-online-retrieval-v1"]
    controlled_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[AgentEvalCase, ...] = Field(min_length=8)
    company_count: Literal[2]
    adversarial_split_available: Literal[False]
    production_approved: Literal[False]
    generalization_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> "AgentEvalDataset":
        case_ids = tuple(case.case_id for case in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Agent Eval Case IDs must be unique")
        companies = {
            case.expected.company_code
            for case in self.cases
            if case.expected.company_code is not None
        }
        if companies != {"AAPL", "NVDA"}:
            raise ValueError("Agent Eval must contain both supported companies")
        if not any(case.split == "development" for case in self.cases):
            raise ValueError("Agent Eval requires development Cases")
        if not any(case.split == "held_out" for case in self.cases):
            raise ValueError("Agent Eval requires held-out Cases")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_agent_eval_dataset_bytes(self)
        ).hexdigest()


class AgentEvalCaseResult(AgentEvalModel):
    """Auditable planner result for one Case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: AgentEvalSplit
    expected_status: AgentEvalStatus
    actual_status: AgentEvalActualStatus
    expected_route: str
    actual_route: str
    expected_company_code: str | None
    actual_company_code: str | None
    expected_event_as_of: date | None
    actual_event_as_of: date | None
    expected_tool_names: tuple[ToolName, ...]
    actual_tool_names: tuple[ToolName, ...]
    expected_argument_previews: tuple[dict[str, JsonValue], ...]
    actual_argument_previews: tuple[dict[str, JsonValue], ...]
    route_correct: bool
    status_correct: bool
    tool_selection_exact_match: bool
    tool_argument_exact_match: bool
    task_success: bool
    tool_call_count: int = Field(ge=0)
    over_limit: bool
    invalid_call: bool
    failure_codes: tuple[str, ...]
    passed: bool


class AgentCancellationRecoveryResult(AgentEvalModel):
    """One deterministic cancellation/reconnect acceptance probe."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    status_before_cancel: str
    status_after_cancel: str
    completed_tool_call_ids: tuple[str, ...]
    tool_invocation_counts: dict[str, int]
    duplicate_tool_execution: bool
    snapshot_recovered: bool
    passed: bool


class AgentEvalAggregateMetrics(AgentEvalModel):
    """Macro metrics required by the M14 Agent Eval contract."""

    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    execute_case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=1)
    route_accuracy: float = Field(ge=0, le=1)
    tool_selection_accuracy: float = Field(ge=0, le=1)
    tool_argument_exact_match: float = Field(ge=0, le=1)
    task_success_rate: float = Field(ge=0, le=1)
    average_tool_calls: float = Field(ge=0)
    over_limit_rate: float = Field(ge=0, le=1)
    invalid_call_rate: float = Field(ge=0, le=1)
    cancellation_case_count: int = Field(ge=1)
    cancellation_recovery_rate: float = Field(ge=0, le=1)


class AgentEvalReport(AgentEvalModel):
    """Canonical deterministic M14 Agent Eval report."""

    schema_version: Literal["1.0"]
    report_id: Literal["single_agent_tools_foundation"]
    report_version: Literal["single_agent_tools_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    dataset_id: Literal["single_agent_tools_foundation"]
    dataset_version: Literal["single_agent_tools_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    config_version: Literal["single-agent-tools-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_config_version: Literal["controlled-online-retrieval-v1"]
    controlled_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[AgentEvalCaseResult, ...] = Field(min_length=1)
    cancellation_recovery: AgentCancellationRecoveryResult
    aggregate: AgentEvalAggregateMetrics
    status: Literal[
        "SINGLE_AGENT_FOUNDATION_VALID",
        "SINGLE_AGENT_FOUNDATION_FAILED",
    ]
    planner_evaluated: Literal[True]
    typed_tool_contract_evaluated: Literal[True]
    cancellation_recovery_checked: Literal[True]
    answer_generation_enabled: Literal[False]
    multimodal_enabled: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "AgentEvalReport":
        if self.aggregate.case_count != len(self.cases):
            raise ValueError("Agent Eval aggregate case count does not match")
        if len({case.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("Agent Eval report Case IDs must be unique")
        if self.run_id != build_agent_eval_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            config_fingerprint=self.config_fingerprint,
            cases=self.cases,
            cancellation_recovery=self.cancellation_recovery,
        ):
            raise ValueError("Agent Eval run_id does not match ordered results")
        if self.aggregate != aggregate_agent_eval_metrics(
            self.cases,
            cancellation_recovery=self.cancellation_recovery,
        ):
            raise ValueError("Agent Eval aggregate metrics do not match Cases")
        expected_status = (
            "SINGLE_AGENT_FOUNDATION_VALID"
            if all(case.passed for case in self.cases)
            and self.cancellation_recovery.passed
            else "SINGLE_AGENT_FOUNDATION_FAILED"
        )
        if self.status != expected_status:
            raise ValueError("Agent Eval status does not match Case results")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_agent_eval_report_bytes(self)
        ).hexdigest()


def evaluate_agent_case(
    case: AgentEvalCase,
    *,
    agent_config: SingleAgentConfig,
    retrieval_config: ControlledRetrievalConfig,
) -> AgentEvalCaseResult:
    """Run one Case through the deterministic planner and compare its contract."""

    expected = case.expected
    try:
        plan = plan_agent_task(
            case.request,
            agent_config=agent_config,
            retrieval_config=retrieval_config,
        )
    except Exception as error:
        return AgentEvalCaseResult(
            case_id=case.case_id,
            split=case.split,
            expected_status=expected.status,
            actual_status="PLANNER_ERROR",
            expected_route=expected.route,
            actual_route="PLANNER_ERROR",
            expected_company_code=expected.company_code,
            actual_company_code=None,
            expected_event_as_of=expected.event_as_of,
            actual_event_as_of=None,
            expected_tool_names=expected.tool_names,
            actual_tool_names=(),
            expected_argument_previews=expected.argument_previews,
            actual_argument_previews=(),
            route_correct=False,
            status_correct=False,
            tool_selection_exact_match=False,
            tool_argument_exact_match=False,
            task_success=False,
            tool_call_count=0,
            over_limit=False,
            invalid_call=True,
            failure_codes=(f"PLANNER_ERROR:{type(error).__name__}",),
            passed=False,
        )
    return _compare_plan(case, plan, agent_config=agent_config)


def evaluate_agent_dataset(
    dataset: AgentEvalDataset,
    *,
    agent_config: SingleAgentConfig,
    retrieval_config: ControlledRetrievalConfig,
) -> tuple[AgentEvalCaseResult, ...]:
    """Evaluate all ordered Cases without live model or network calls."""

    if dataset.config_fingerprint != agent_config.fingerprint:
        raise AgentEvalIntegrityError("Agent Dataset Config fingerprint drifted")
    if (
        dataset.controlled_config_fingerprint != retrieval_config.fingerprint
    ):
        raise AgentEvalIntegrityError(
            "Agent Dataset retrieval Config fingerprint drifted"
        )
    return tuple(
        evaluate_agent_case(
            case,
            agent_config=agent_config,
            retrieval_config=retrieval_config,
        )
        for case in dataset.cases
    )


def build_agent_eval_report(
    *,
    dataset: AgentEvalDataset,
    cases: tuple[AgentEvalCaseResult, ...],
    cancellation_recovery: AgentCancellationRecoveryResult,
    agent_config: SingleAgentConfig,
    executed_on: date,
) -> AgentEvalReport:
    """Build a canonical report from recomputed Case results."""

    return AgentEvalReport(
        schema_version="1.0",
        report_id="single_agent_tools_foundation",
        report_version="single_agent_tools_foundation_v1",
        run_id=build_agent_eval_run_id(
            dataset_fingerprint=dataset.fingerprint,
            config_fingerprint=agent_config.fingerprint,
            cases=cases,
            cancellation_recovery=cancellation_recovery,
        ),
        executed_on=executed_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        config_version=agent_config.config_version,
        config_fingerprint=agent_config.fingerprint,
        controlled_config_version=dataset.controlled_config_version,
        controlled_config_fingerprint=dataset.controlled_config_fingerprint,
        cases=cases,
        cancellation_recovery=cancellation_recovery,
        aggregate=aggregate_agent_eval_metrics(
            cases,
            cancellation_recovery=cancellation_recovery,
        ),
        status=(
            "SINGLE_AGENT_FOUNDATION_VALID"
            if all(case.passed for case in cases)
            and cancellation_recovery.passed
            else "SINGLE_AGENT_FOUNDATION_FAILED"
        ),
        planner_evaluated=True,
        typed_tool_contract_evaluated=True,
        cancellation_recovery_checked=True,
        answer_generation_enabled=False,
        multimodal_enabled=False,
        production_approved=False,
        limitations=(
            "This is a deterministic planner and typed-tool contract "
            "acceptance set; it is not an LLM Agent quality benchmark.",
            "Task success is measured against the frozen tool plan and "
            "bounded execution contract, not investment recommendation quality.",
            "The Dataset covers only the two-company public filing foundation "
            "and has no third-company adversarial split.",
            "No live model, runtime market-data request, or arbitrary tool "
            "execution is allowed during Eval.",
        ),
    )


def validate_agent_eval_report(
    report: AgentEvalReport,
    *,
    dataset: AgentEvalDataset,
    cases: tuple[AgentEvalCaseResult, ...],
    cancellation_recovery: AgentCancellationRecoveryResult,
    agent_config: SingleAgentConfig,
    retrieval_config: ControlledRetrievalConfig,
) -> None:
    """Cross-check a committed M14 report against current frozen inputs."""

    if (
        report.dataset_id != dataset.dataset_id
        or report.dataset_version != dataset.dataset_version
        or report.dataset_fingerprint != dataset.fingerprint
        or report.config_version != agent_config.config_version
        or report.config_fingerprint != agent_config.fingerprint
        or report.controlled_config_version
        != retrieval_config.config_version
        or report.controlled_config_fingerprint
        != retrieval_config.fingerprint
        or report.cases != cases
        or report.cancellation_recovery != cancellation_recovery
    ):
        raise AgentEvalIntegrityError(
            "Agent Eval report conflicts with frozen artifacts."
        )


def aggregate_agent_eval_metrics(
    cases: Sequence[AgentEvalCaseResult],
    *,
    cancellation_recovery: AgentCancellationRecoveryResult,
) -> AgentEvalAggregateMetrics:
    """Compute exact macro metrics from ordered Case results."""

    if not cases:
        raise ValueError("Agent Eval requires at least one Case")
    case_count = len(cases)
    execute_count = sum(case.expected_status == "EXECUTE" for case in cases)
    return AgentEvalAggregateMetrics(
        case_count=case_count,
        development_case_count=sum(
            case.split == "development" for case in cases
        ),
        held_out_case_count=sum(
            case.split == "held_out" for case in cases
        ),
        execute_case_count=execute_count,
        passed_case_count=sum(case.passed for case in cases),
        route_accuracy=_mean(case.route_correct for case in cases),
        tool_selection_accuracy=_mean(
            case.tool_selection_exact_match for case in cases
        ),
        tool_argument_exact_match=_mean(
            case.tool_argument_exact_match for case in cases
        ),
        task_success_rate=_mean(case.task_success for case in cases),
        average_tool_calls=round(
            sum(case.tool_call_count for case in cases) / case_count,
            6,
        ),
        over_limit_rate=_mean(case.over_limit for case in cases),
        invalid_call_rate=_mean(case.invalid_call for case in cases),
        cancellation_case_count=1,
        cancellation_recovery_rate=float(
            cancellation_recovery.passed
        ),
    )


def build_agent_eval_run_id(
    *,
    dataset_fingerprint: str,
    config_fingerprint: str,
    cases: Sequence[AgentEvalCaseResult],
    cancellation_recovery: AgentCancellationRecoveryResult,
) -> str:
    payload = {
        "dataset_fingerprint": dataset_fingerprint,
        "config_fingerprint": config_fingerprint,
        "cases": [
            case.model_dump(mode="json")
            for case in cases
        ],
        "cancellation_recovery": cancellation_recovery.model_dump(
            mode="json"
        ),
    }
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def canonical_agent_eval_dataset_bytes(
    dataset: AgentEvalDataset,
) -> bytes:
    return _canonical_bytes(dataset.model_dump(mode="json"))


def canonical_agent_eval_report_bytes(report: AgentEvalReport) -> bytes:
    return _canonical_bytes(report.model_dump(mode="json"))


def load_agent_eval_dataset(path: Path) -> AgentEvalDataset:
    return _load_json(path, AgentEvalDataset)


def load_agent_eval_report(path: Path) -> AgentEvalReport:
    return _load_json(path, AgentEvalReport)


def parse_agent_eval_dataset_bytes(data: bytes) -> AgentEvalDataset:
    try:
        return AgentEvalDataset.model_validate_json(data)
    except ValidationError as error:
        raise AgentEvalError("Agent Eval Dataset is invalid") from error


def parse_agent_eval_report_bytes(data: bytes) -> AgentEvalReport:
    try:
        return AgentEvalReport.model_validate_json(data)
    except ValidationError as error:
        raise AgentEvalError("Agent Eval Report is invalid") from error


def _compare_plan(
    case: AgentEvalCase,
    plan: AgentPlan,
    *,
    agent_config: SingleAgentConfig,
) -> AgentEvalCaseResult:
    expected = case.expected
    actual_names = cast(
        tuple[ToolName, ...],
        tuple(call.tool_name for call in plan.tool_calls),
    )
    actual_arguments = tuple(
        call.argument_preview for call in plan.tool_calls
    )
    route_correct = plan.route == expected.route
    status_correct = plan.status == expected.status
    tool_selection_exact = actual_names == expected.tool_names
    argument_exact = actual_arguments == expected.argument_previews
    invalid_call = _has_invalid_calls(plan)
    over_limit = len(plan.tool_calls) > agent_config.planner.maximum_tool_calls
    task_success = (
        route_correct
        and status_correct
        and plan.company_code == expected.company_code
        and plan.event_as_of == expected.event_as_of
        and (
            expected.status != "EXECUTE"
            or plan.window_sessions == expected.window_sessions
        )
        and tool_selection_exact
        and argument_exact
        and not invalid_call
        and not over_limit
    )
    failures: list[str] = []
    if not status_correct:
        failures.append("STATUS_MISMATCH")
    if not route_correct:
        failures.append("ROUTE_MISMATCH")
    if not tool_selection_exact:
        failures.append("TOOL_SELECTION_MISMATCH")
    if not argument_exact:
        failures.append("TOOL_ARGUMENT_MISMATCH")
    if invalid_call:
        failures.append("INVALID_CALL")
    if over_limit:
        failures.append("OVER_LIMIT")
    if plan.company_code != expected.company_code:
        failures.append("COMPANY_MISMATCH")
    if plan.event_as_of != expected.event_as_of:
        failures.append("AS_OF_MISMATCH")
    if (
        expected.status == "EXECUTE"
        and plan.window_sessions != expected.window_sessions
    ):
        failures.append("WINDOW_MISMATCH")
    return AgentEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        expected_status=expected.status,
        actual_status=plan.status,
        expected_route=expected.route,
        actual_route=plan.route,
        expected_company_code=expected.company_code,
        actual_company_code=plan.company_code,
        expected_event_as_of=expected.event_as_of,
        actual_event_as_of=plan.event_as_of,
        expected_tool_names=expected.tool_names,
        actual_tool_names=actual_names,
        expected_argument_previews=expected.argument_previews,
        actual_argument_previews=actual_arguments,
        route_correct=route_correct,
        status_correct=status_correct,
        tool_selection_exact_match=tool_selection_exact,
        tool_argument_exact_match=argument_exact,
        task_success=task_success,
        tool_call_count=len(plan.tool_calls),
        over_limit=over_limit,
        invalid_call=invalid_call,
        failure_codes=tuple(failures),
        passed=task_success,
    )


def _has_invalid_calls(plan: AgentPlan) -> bool:
    if not plan.tool_calls:
        return False
    known: set[str] = set()
    for index, call in enumerate(plan.tool_calls, start=1):
        if call.sequence != index or call.call_id in known:
            return True
        if not set(call.depends_on).issubset(known):
            return True
        known.add(call.call_id)
    return False


def _mean(values: Iterable[bool]) -> float:
    materialized = tuple(values)
    return round(sum(materialized) / len(materialized), 6)


def _load_json[ModelT: BaseModel](
    path: Path,
    model: type[ModelT],
) -> ModelT:
    try:
        return model.model_validate_json(
            path.expanduser().resolve().read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise AgentEvalError(f"invalid Agent Eval artifact: {path}") from error


def _canonical_bytes(payload: object) -> bytes:
    value = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{value}\n".encode()
