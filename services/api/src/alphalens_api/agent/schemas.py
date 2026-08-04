"""Public M14 Agent task, typed-tool, and SSE contracts."""

from datetime import date, datetime
from typing import Literal

from alphalens_core.agent import (
    AgentPlan,
    AgentTaskEvent,
    AgentTaskStatus,
    AgentToolCallSnapshot,
)
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from pydantic.alias_generators import to_camel

from alphalens_api.research.schemas import ResearchFilters


class AgentApiModel(BaseModel):
    """Immutable camel-cased base for the Agent API."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class AgentTaskCreateRequest(AgentApiModel):
    """Create one bounded M14 task."""

    query: str = Field(min_length=1, max_length=2_000)
    filters: ResearchFilters = Field(default_factory=ResearchFilters)
    mode: Literal["user"] = "user"


class AgentTaskCreatedResponse(AgentApiModel):
    """Stable task handle returned before background execution completes."""

    task_id: str
    status: Literal["QUEUED"]
    snapshot_url: str
    events_url: str


class PlannedAgentToolCallDetail(AgentApiModel):
    sequence: int = Field(ge=1, le=4)
    call_id: str
    tool_name: Literal[
        "search_documents",
        "inspect_document_artifact",
        "query_market_data",
        "calculate_event_return",
    ]
    depends_on: tuple[str, ...]
    purpose: str
    argument_preview: dict[str, JsonValue]


class AgentPlanDetail(AgentApiModel):
    fingerprint: str
    status: Literal[
        "EXECUTE",
        "CLARIFICATION_REQUIRED",
        "REFUSED",
        "DIRECT_RETRIEVAL",
        "ROUTE_DEFERRED",
    ]
    route: Literal[
        "text_rag",
        "temporal_rag",
        "agentic_mixed",
        "multimodal",
    ]
    company_code: Literal["AAPL", "NVDA"] | None
    document_types: tuple[Literal["10-K", "10-Q"], ...]
    event_as_of: date | None
    benchmark: Literal["SPY"] | None
    window_sessions: int | None
    intent: Literal["filing_event_return"] | None
    reason_codes: tuple[str, ...]
    user_message: str
    search_query: str | None
    tool_calls: tuple[PlannedAgentToolCallDetail, ...]

    @classmethod
    def from_core(cls, plan: AgentPlan) -> "AgentPlanDetail":
        return cls(
            fingerprint=plan.fingerprint,
            status=plan.status,
            route=plan.route,
            company_code=plan.company_code,
            document_types=plan.document_types,
            event_as_of=plan.event_as_of,
            benchmark=plan.benchmark,
            window_sessions=plan.window_sessions,
            intent=plan.intent,
            reason_codes=plan.reason_codes,
            user_message=plan.user_message,
            search_query=plan.search_query,
            tool_calls=tuple(
                PlannedAgentToolCallDetail(
                    sequence=call.sequence,
                    call_id=call.call_id,
                    tool_name=call.tool_name,
                    depends_on=call.depends_on,
                    purpose=call.purpose,
                    argument_preview=call.argument_preview,
                )
                for call in plan.tool_calls
            ),
        )


class AgentToolCallDetail(AgentApiModel):
    call_id: str
    sequence: int = Field(ge=1, le=4)
    tool_name: Literal[
        "search_documents",
        "inspect_document_artifact",
        "query_market_data",
        "calculate_event_return",
    ]
    status: Literal[
        "PENDING",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "TIMED_OUT",
        "CANCELLED",
    ]
    arguments: dict[str, JsonValue]
    result: dict[str, JsonValue] | None
    started_at: datetime | None
    completed_at: datetime | None
    duration_milliseconds: float | None
    retry_count: Literal[0]
    error_code: str | None
    error_message: str | None

    @classmethod
    def from_core(
        cls,
        call: AgentToolCallSnapshot,
    ) -> "AgentToolCallDetail":
        return cls.model_validate(call.model_dump(mode="json"))


class AgentTaskEventDetail(AgentApiModel):
    event_id: str
    trace_id: str
    task_id: str
    sequence: int = Field(ge=1)
    schema_version: Literal["1.0"]
    type: Literal[
        "task.created",
        "task.started",
        "route.selected",
        "retrieval.started",
        "tool.started",
        "tool.completed",
        "tool.failed",
        "retrieval.completed",
        "context.assembled",
        "task.completed",
        "task.failed",
        "task.cancelled",
    ]
    timestamp: datetime
    payload: dict[str, JsonValue]
    fingerprint: str

    @classmethod
    def from_core(cls, event: AgentTaskEvent) -> "AgentTaskEventDetail":
        return cls.model_validate(event.model_dump(mode="json"))


class AgentTaskResultDetail(AgentApiModel):
    """Structured M14 tool result; this is not a generated ResearchAnswer."""

    outcome: Literal[
        "TOOLCHAIN_COMPLETED",
        "CLARIFICATION_REQUIRED",
        "REFUSED",
        "DIRECT_RETRIEVAL_REQUIRED",
        "ROUTE_DEFERRED",
        "FAILED",
        "CANCELLED",
    ]
    summary: str
    company_code: Literal["AAPL", "NVDA"] | None = None
    document_id: str | None = None
    document_published_date: date | None = None
    evidence_id: str | None = None
    evidence_page_number: int | None = Field(default=None, ge=1)
    symbol: Literal["AAPL", "NVDA"] | None = None
    benchmark: Literal["SPY"] | None = None
    window_sessions: int | None = Field(default=None, ge=1, le=3)
    baseline_date: date | None = None
    event_session_date: date | None = None
    end_date: date | None = None
    symbol_return: float | None = None
    benchmark_return: float | None = None
    excess_return: float | None = None
    assumptions: tuple[str, ...] = ()
    answer_generation_allowed: Literal[False] = False


class AgentCapabilityBoundaryDetail(AgentApiModel):
    single_agent_state_machine_executed: bool
    typed_tool_registry_executed: bool
    controlled_retrieval_executed: bool
    document_artifact_inspected: bool
    local_market_snapshot_queried: bool
    deterministic_calculation_executed: bool
    runtime_network_executed: Literal[False]
    arbitrary_code_execution_enabled: Literal[False]
    answer_generated: Literal[False]
    durable_restart_recovery: Literal[False]
    production_approved: Literal[False]


class AgentTaskErrorDetail(AgentApiModel):
    code: str
    message: str


class AgentTaskSnapshot(AgentApiModel):
    """Task snapshot used for refresh, recovery, and final rendering."""

    task_id: str
    trace_id: str
    schema_version: Literal["1.0"]
    config_version: Literal["single-agent-tools-v1"]
    config_fingerprint: str
    query: str
    mode: Literal["user"]
    status: AgentTaskStatus
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    plan: AgentPlanDetail | None
    tool_calls: tuple[AgentToolCallDetail, ...]
    events: tuple[AgentTaskEventDetail, ...]
    latest_sequence: int = Field(ge=1)
    cancellation_requested: bool
    result: AgentTaskResultDetail | None
    error: AgentTaskErrorDetail | None
    capability_boundary: AgentCapabilityBoundaryDetail
    task_store: Literal["process_memory_replay_v1"]
    limitations: tuple[str, ...] = Field(min_length=1)


class AgentCancelResponse(AgentApiModel):
    task_id: str
    status: AgentTaskStatus
    cancellation_requested: bool
    snapshot_url: str


__all__ = [
    "AgentCancelResponse",
    "AgentCapabilityBoundaryDetail",
    "AgentPlanDetail",
    "AgentTaskCreateRequest",
    "AgentTaskCreatedResponse",
    "AgentTaskErrorDetail",
    "AgentTaskEventDetail",
    "AgentTaskResultDetail",
    "AgentTaskSnapshot",
    "AgentToolCallDetail",
    "PlannedAgentToolCallDetail",
]
