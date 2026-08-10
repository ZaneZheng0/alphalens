"""Public Agent task, typed-tool, SQL market, and SSE contracts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from alphalens_core.agent import (
    AgentPlan,
    AgentTaskEvent,
    AgentTaskStatus,
    AgentToolCallSnapshot,
    NormalizedQueryBundle,
)
from alphalens_core.answer import (
    AnswerPipelineResult,
    AnswerValidationCheck,
    AnswerValidationReport,
    ResearchAnswer,
    ResolvedAnswerCitation,
    ValidatedAnswerClaim,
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


class AgentMetadataFilterDetail(AgentApiModel):
    """Typed public projection of the normalized retrieval boundary."""

    company_codes: tuple[Literal["AAPL", "NVDA"], ...]
    published_from: date | None
    published_to: date | None
    as_of: date | None
    event_types: tuple[Literal["share_repurchase"], ...]
    document_types: tuple[Literal["10-K", "10-Q"], ...]
    applicable_document_scope: Literal[
        "temporal_service_resolved_before_retrieval"
    ]


class AgentQueryBundleDetail(AgentApiModel):
    schema_version: Literal["1.0"]
    config_version: Literal["research-controls-sql-market-v1"]
    config_fingerprint: str
    fingerprint: str
    raw_query: str
    company_code: Literal["AAPL", "NVDA"] | None
    date_from: date | None
    date_to: date | None
    as_of: date | None
    event_types: tuple[Literal["share_repurchase"], ...]
    document_types: tuple[Literal["10-K", "10-Q"], ...]
    benchmark: Literal["SPY", "XLK", "SOXX"] | None
    window_sessions: int | None = Field(default=None, ge=1, le=20)
    route: Literal[
        "text_rag",
        "temporal_rag",
        "agentic_mixed",
        "multimodal",
    ]
    metadata_filter: AgentMetadataFilterDetail
    field_sources: dict[
        str,
        Literal["query", "filter", "default", "router"],
    ]
    warnings: tuple[str, ...]

    @classmethod
    def from_core(cls, value: NormalizedQueryBundle) -> AgentQueryBundleDetail:
        payload = value.model_dump(mode="python")
        metadata_filter = payload.pop("metadata_filter")
        return cls(
            **payload,
            metadata_filter=AgentMetadataFilterDetail.model_validate(
                metadata_filter
            ),
            fingerprint=value.fingerprint,
        )


class AgentTaskCreatedResponse(AgentApiModel):
    """Stable task handle returned before background execution completes."""

    task_id: str
    status: Literal["QUEUED"]
    snapshot_url: str
    events_url: str
    idempotency_reused: bool = False
    operation: Literal["CREATE", "RERUN", "RETRY_FAILED_STEP"] = "CREATE"
    parent_task_id: str | None = None
    root_task_id: str
    retry_from_call_id: str | None = None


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
    benchmark: Literal["SPY", "XLK", "SOXX"] | None
    window_sessions: int | None
    intent: Literal["filing_event_return"] | None
    reason_codes: tuple[str, ...]
    user_message: str
    search_query: str | None
    tool_calls: tuple[PlannedAgentToolCallDetail, ...]

    @classmethod
    def from_core(cls, plan: AgentPlan) -> AgentPlanDetail:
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
    retry_count: int = Field(ge=0, le=2)
    error_code: str | None
    error_message: str | None

    @classmethod
    def from_core(
        cls,
        call: AgentToolCallSnapshot,
    ) -> AgentToolCallDetail:
        return cls.model_validate(call.model_dump(mode="json"))


class AgentTaskEventDetail(AgentApiModel):
    event_id: str
    trace_id: str
    task_id: str
    sequence: int = Field(ge=1)
    schema_version: Literal["1.0"]
    type: Literal[
        "task.created",
        "task.rerun.created",
        "task.retry.created",
        "task.started",
        "task.recovered",
        "job.retrying",
        "route.selected",
        "retrieval.started",
        "tool.started",
        "tool.reused",
        "tool.completed",
        "tool.failed",
        "retrieval.completed",
        "context.assembled",
        "generation.started",
        "validation.completed",
        "citation.resolved",
        "answer.completed",
        "task.completed",
        "task.failed",
        "task.cancelled",
    ]
    timestamp: datetime
    payload: dict[str, JsonValue]
    fingerprint: str

    @classmethod
    def from_core(cls, event: AgentTaskEvent) -> AgentTaskEventDetail:
        return cls.model_validate(event.model_dump(mode="json"))


class AgentTaskResultDetail(AgentApiModel):
    """Structured M14 tool result; this is not a generated ResearchAnswer."""

    outcome: Literal[
        "TOOLCHAIN_COMPLETED",
        "ANSWER_COMPLETED",
        "ANSWER_VALIDATION_FAILED",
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
    benchmark: Literal["SPY", "XLK", "SOXX"] | None = None
    window_sessions: int | None = Field(default=None, ge=1, le=20)
    baseline_date: date | None = None
    event_session_date: date | None = None
    end_date: date | None = None
    symbol_return: float | None = None
    benchmark_return: float | None = None
    excess_return: float | None = None
    symbol_start_price: float | None = Field(default=None, gt=0)
    symbol_end_price: float | None = Field(default=None, gt=0)
    benchmark_start_price: float | None = Field(default=None, gt=0)
    benchmark_end_price: float | None = Field(default=None, gt=0)
    adjustment_type: Literal["adjusted_close"] | None = None
    formula: str | None = None
    missing_session_policy: Literal[
        "inner_join_aligned_sessions_only_v1"
    ] | None = None
    market_series: tuple[MarketEventPointDetail, ...] = ()
    market_query: MarketQueryAuditDetail | None = None
    assumptions: tuple[str, ...] = ()
    answer_generation_allowed: bool = False


class MarketEventPointDetail(AgentApiModel):
    session_index: int = Field(ge=0, le=64)
    date: date
    phase: Literal["BASELINE", "EVENT_WINDOW", "POST_WINDOW"]
    symbol_adjusted_close: float = Field(gt=0)
    benchmark_adjusted_close: float = Field(gt=0)
    symbol_cumulative_return: float
    benchmark_cumulative_return: float
    excess_return: float


class MarketQueryAuditDetail(AgentApiModel):
    audit_id: str
    query_template_id: Literal["aligned_adjusted_close_window_v1"]
    parameter_fingerprint: str
    reader_role: Literal["alphalens_market_reader"]
    transaction_read_only: Literal[True]
    statement_timeout_milliseconds: int = Field(ge=100, le=5_000)
    row_limit: int = Field(ge=25, le=128)
    rows_returned: int = Field(ge=3, le=128)
    duration_milliseconds: float = Field(ge=0)
    retry_count: int = Field(ge=0, le=2)


class AnswerRectDetail(AgentApiModel):
    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)


class ResolvedAnswerCitationDetail(AgentApiModel):
    citation_id: str
    claim_id: str
    evidence_id: str
    evidence_type: Literal["document_text", "calculation"]
    locator_type: Literal["pdf_source", "calculation_record"]
    document_id: str | None
    block_id: str | None
    page_index: int | None
    page_number: int | None
    bbox: tuple[AnswerRectDetail, ...]
    quote: str
    content_url: str | None
    calculation_method: str | None

    @classmethod
    def from_core(
        cls,
        value: ResolvedAnswerCitation,
    ) -> ResolvedAnswerCitationDetail:
        return cls.model_validate(value.model_dump(mode="json"))


class ValidatedAnswerClaimDetail(AgentApiModel):
    claim_id: str
    section: Literal[
        "event_summary",
        "core_conclusion",
        "announcement_reason",
        "event_window_performance",
        "current_effective_version",
        "risks_and_limitations",
    ]
    text: str
    evidence_ids: tuple[str, ...]
    citation_ids: tuple[str, ...]
    support_status: Literal["SUPPORTED"]

    @classmethod
    def from_core(
        cls,
        value: ValidatedAnswerClaim,
    ) -> ValidatedAnswerClaimDetail:
        return cls.model_validate(value.model_dump(mode="json"))


class ResearchAnswerDetail(AgentApiModel):
    schema_version: Literal["1.0"]
    status: Literal["ANSWERABLE"]
    event_summary: str
    core_conclusion: str
    announcement_reason: str
    event_window_performance: str
    current_effective_version: str
    risks_and_limitations: tuple[str, ...]
    claims: tuple[ValidatedAnswerClaimDetail, ...]
    assumptions: tuple[str, ...]
    conflicts: tuple[str, ...]

    @classmethod
    def from_core(cls, value: ResearchAnswer) -> ResearchAnswerDetail:
        return cls(
            schema_version=value.schema_version,
            status=value.status,
            event_summary=value.event_summary,
            core_conclusion=value.core_conclusion,
            announcement_reason=value.announcement_reason,
            event_window_performance=value.event_window_performance,
            current_effective_version=value.current_effective_version,
            risks_and_limitations=value.risks_and_limitations,
            claims=tuple(
                ValidatedAnswerClaimDetail.from_core(claim)
                for claim in value.claims
            ),
            assumptions=value.assumptions,
            conflicts=value.conflicts,
        )


class AnswerValidationCheckDetail(AgentApiModel):
    validator: Literal["schema", "citation", "numeric", "temporal", "resolver"]
    code: str
    status: Literal["PASS", "FAIL"]
    message: str
    claim_id: str | None
    evidence_id: str | None

    @classmethod
    def from_core(
        cls,
        value: AnswerValidationCheck,
    ) -> AnswerValidationCheckDetail:
        return cls.model_validate(value.model_dump(mode="json"))


class AnswerValidationReportDetail(AgentApiModel):
    schema_version: Literal["1.0"]
    status: Literal["PASS", "FAIL"]
    config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    config_fingerprint: str
    input_fingerprint: str
    candidate_fingerprint: str
    checks: tuple[AnswerValidationCheckDetail, ...]
    failed_codes: tuple[str, ...]
    fingerprint: str

    @classmethod
    def from_core(
        cls,
        value: AnswerValidationReport,
    ) -> AnswerValidationReportDetail:
        return cls(
            schema_version=value.schema_version,
            status=value.status,
            config_version=value.config_version,
            config_fingerprint=value.config_fingerprint,
            input_fingerprint=value.input_fingerprint,
            candidate_fingerprint=value.candidate_fingerprint,
            checks=tuple(
                AnswerValidationCheckDetail.from_core(check)
                for check in value.checks
            ),
            failed_codes=value.failed_codes,
            fingerprint=value.fingerprint,
        )


class AnswerRuntimeDetail(AgentApiModel):
    config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    config_fingerprint: str
    provider_id: Literal["deterministic-offline-template-v1"]
    model_called: Literal[False]
    runtime_network_access: Literal[False]
    unvalidated_answer_delta_emitted: Literal[False]
    input_fingerprint: str
    candidate_fingerprint: str
    result_fingerprint: str

    @classmethod
    def from_core(
        cls,
        value: AnswerPipelineResult,
    ) -> AnswerRuntimeDetail:
        return cls(
            config_version=value.validation_report.config_version,
            config_fingerprint=value.validation_report.config_fingerprint,
            provider_id=value.provider_id,
            model_called=value.model_called,
            runtime_network_access=value.runtime_network_access,
            unvalidated_answer_delta_emitted=(
                value.unvalidated_answer_delta_emitted
            ),
            input_fingerprint=value.input_fingerprint,
            candidate_fingerprint=value.candidate_fingerprint,
            result_fingerprint=value.fingerprint,
        )


class AgentCapabilityBoundaryDetail(AgentApiModel):
    single_agent_state_machine_executed: bool
    typed_tool_registry_executed: bool
    controlled_retrieval_executed: bool
    document_artifact_inspected: bool
    local_market_snapshot_queried: bool
    query_bundle_normalized: bool = False
    sql_market_query_executed: bool = False
    task_lineage_available: bool = False
    failed_step_checkpoint_reuse: bool = False
    deterministic_calculation_executed: bool
    runtime_network_executed: Literal[False]
    arbitrary_code_execution_enabled: Literal[False]
    answer_provider_executed: bool
    citation_validation_completed: bool
    numeric_validation_completed: bool
    temporal_validation_completed: bool
    answer_generated: bool
    unvalidated_answer_delta_emitted: Literal[False]
    durable_restart_recovery: bool
    production_approved: Literal[False]


class AgentTaskErrorDetail(AgentApiModel):
    code: str
    message: str
    trace_id: str | None = None


class AgentTaskJobDetail(AgentApiModel):
    status: Literal[
        "QUEUED",
        "RUNNING",
        "RETRYING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
    ]
    attempts: int = Field(ge=0, le=3)
    max_attempts: int = Field(ge=1, le=3)
    recovery_count: int = Field(ge=0, le=2)


class AgentTaskSummaryDetail(AgentApiModel):
    task_id: str
    trace_id: str
    query: str
    status: AgentTaskStatus
    created_at: datetime
    completed_at: datetime | None
    latest_sequence: int = Field(ge=1)
    job_status: Literal[
        "QUEUED",
        "RUNNING",
        "RETRYING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
    ]
    attempts: int = Field(ge=0, le=3)
    max_attempts: int = Field(ge=1, le=3)
    operation: Literal["CREATE", "RERUN", "RETRY_FAILED_STEP"] = "CREATE"
    parent_task_id: str | None = None
    root_task_id: str
    retry_from_call_id: str | None = None
    submitted_filters: ResearchFilters
    query_bundle: AgentQueryBundleDetail | None = None
    outcome: str | None = None
    error_code: str | None = None


class AgentTaskHistoryResponse(AgentApiModel):
    tasks: tuple[AgentTaskSummaryDetail, ...]
    returned: int = Field(ge=0, le=100)
    task_store: Literal[
        "process_memory_replay_v1",
        "postgresql_job_table_v1",
    ]


class AgentTaskSnapshot(AgentApiModel):
    """Task snapshot used for refresh, recovery, and final rendering."""

    task_id: str
    trace_id: str
    schema_version: Literal["1.0"]
    config_version: Literal["single-agent-tools-v1"]
    config_fingerprint: str
    query: str
    mode: Literal["user"]
    operation: Literal["CREATE", "RERUN", "RETRY_FAILED_STEP"] = "CREATE"
    parent_task_id: str | None = None
    root_task_id: str
    retry_from_call_id: str | None = None
    submitted_filters: ResearchFilters
    query_bundle: AgentQueryBundleDetail | None = None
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
    answer: ResearchAnswerDetail | None
    citations: tuple[ResolvedAnswerCitationDetail, ...]
    validation: AnswerValidationReportDetail | None
    answer_runtime: AnswerRuntimeDetail | None
    error: AgentTaskErrorDetail | None
    job: AgentTaskJobDetail | None = None
    capability_boundary: AgentCapabilityBoundaryDetail
    task_store: Literal[
        "process_memory_replay_v1",
        "postgresql_job_table_v1",
    ]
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
    "AgentTaskHistoryResponse",
    "AgentTaskJobDetail",
    "AgentTaskResultDetail",
    "AgentTaskSnapshot",
    "AgentTaskSummaryDetail",
    "AgentToolCallDetail",
    "AnswerRectDetail",
    "AnswerRuntimeDetail",
    "AnswerValidationCheckDetail",
    "AnswerValidationReportDetail",
    "PlannedAgentToolCallDetail",
    "ResearchAnswerDetail",
    "ResolvedAnswerCitationDetail",
    "ValidatedAnswerClaimDetail",
]
