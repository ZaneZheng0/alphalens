"""Strict M14 single-Agent, typed-tool, event, and market-data contracts."""

import hashlib
import json
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    model_validator,
)

from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

AGENT_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,159}$"
AGENT_CONFIG_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"
TASK_ID_PATTERN = r"^task_[0-9a-f]{32}$"
TOOL_CALL_ID_PATTERN = r"^call_[0-9]{2}_[a-z][a-z0-9_]{2,63}$"
EVENT_ID_PATTERN = r"^evt_[0-9a-f]{24}$"
EVIDENCE_ID_PATTERN = r"^E[1-9][0-9]*$"

ToolName = Literal[
    "search_documents",
    "inspect_document_artifact",
    "query_market_data",
    "calculate_event_return",
]
AgentTaskStatus = Literal[
    "QUEUED",
    "PLANNING",
    "RETRIEVING",
    "TOOL_RUNNING",
    "ASSEMBLING_CONTEXT",
    "GENERATING",
    "VALIDATING",
    "COMPLETED",
    "PARTIAL",
    "FAILED",
    "CANCELLED",
]
AgentEventType = Literal[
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
AgentPlanStatus = Literal[
    "EXECUTE",
    "CLARIFICATION_REQUIRED",
    "REFUSED",
    "DIRECT_RETRIEVAL",
    "ROUTE_DEFERRED",
]
ToolCallStatus = Literal[
    "PENDING",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "TIMED_OUT",
    "CANCELLED",
]


class AgentContractError(ValueError):
    """Raised when an M14 Config or domain artifact is invalid."""


class AgentModel(BaseModel):
    """Immutable strict base for M14 shared contracts."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class AgentUpstreamIdentity(AgentModel):
    controlled_retrieval_config_version: Literal[
        "controlled-online-retrieval-v1"
    ]
    controlled_retrieval_config_fingerprint: str = Field(
        pattern=SHA256_PATTERN
    )
    temporal_as_of_config_version: Literal["temporal-as-of-resolution-v1"]
    temporal_as_of_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)


class AgentPlannerPolicy(AgentModel):
    implementation: Literal["deterministic_explicit_state_machine_v1"]
    supported_route: Literal["agentic_mixed"]
    supported_intent: Literal["filing_event_return"]
    required_event_anchor: Literal["explicit_as_of"]
    default_benchmark: Literal["SPY"]
    default_window_sessions: int = Field(ge=1, le=3)
    maximum_window_sessions: int = Field(ge=1, le=5)
    maximum_tool_calls: Literal[4]
    maximum_retrieval_rounds: int = Field(ge=1, le=2)
    maximum_query_rewrites: int = Field(ge=0, le=1)
    maximum_task_seconds: int = Field(ge=1, le=60)
    answer_streaming: Literal["validated_snapshot_only"]

    @model_validator(mode="after")
    def validate_window(self) -> "AgentPlannerPolicy":
        if self.default_window_sessions > self.maximum_window_sessions:
            raise ValueError("default Agent window exceeds its maximum")
        return self


class AgentEvidenceSelectionPolicy(AgentModel):
    search_query_template: Literal["filing_share_repurchase_en_v1"]
    strategy: Literal["current_document_ranked_lexical_guard_v1"]
    required_any_terms: tuple[str, ...] = Field(min_length=4, max_length=12)
    minimum_matched_terms: int = Field(ge=1, le=4)

    @model_validator(mode="after")
    def validate_terms(self) -> "AgentEvidenceSelectionPolicy":
        normalized = tuple(
            term.strip().casefold() for term in self.required_any_terms
        )
        if any(not term for term in normalized):
            raise ValueError("Agent Evidence terms cannot be empty")
        if normalized != self.required_any_terms:
            raise ValueError(
                "Agent Evidence terms must be trimmed lowercase strings"
            )
        if len(normalized) != len(set(normalized)):
            raise ValueError("Agent Evidence terms must be unique")
        if self.minimum_matched_terms > len(normalized):
            raise ValueError(
                "minimum matched Evidence terms exceed configured terms"
            )
        return self


class AgentToolPolicy(AgentModel):
    name: ToolName
    timeout_seconds: int = Field(ge=1, le=60)
    read_only: Literal[True]
    network_access: Literal[
        "controlled_retrieval_adapter_only",
        "none",
    ]


class AgentMarketDataPolicy(AgentModel):
    dataset_path: str = Field(min_length=5, max_length=240)
    dataset_id: Literal["filing_event_market_snapshot"]
    dataset_version: Literal["filing_event_market_snapshot_v1"]
    allowed_symbols: tuple[Literal["AAPL", "NVDA"], ...] = Field(
        min_length=2,
        max_length=2,
    )
    allowed_benchmarks: tuple[Literal["SPY"], ...] = Field(
        min_length=1,
        max_length=1,
    )
    allowed_fields: tuple[Literal["adjusted_close"], ...] = Field(
        min_length=1,
        max_length=1,
    )
    maximum_calendar_span_days: int = Field(ge=3, le=31)
    event_return_method: Literal["close_to_close_after_publication_v1"]


class AgentSsePolicy(AgentModel):
    event_schema_version: Literal["1.0"]
    sequence_starts_at: Literal[1]
    replay_cursor: Literal["after_sequence_or_last_event_id"]
    duplicate_policy: Literal["ignore_task_and_sequence"]
    gap_policy: Literal["buffer_then_snapshot_refetch"]
    heartbeat_seconds: int = Field(ge=1, le=60)
    terminal_stream_close: Literal[True]


class AgentBoundaries(AgentModel):
    arbitrary_sql_enabled: Literal[False]
    arbitrary_python_enabled: Literal[False]
    shell_enabled: Literal[False]
    browser_enabled: Literal[False]
    arbitrary_network_enabled: Literal[False]
    write_tools_enabled: Literal[False]
    multimodal_enabled: Literal[False]
    answer_generation_enabled: Literal[False]
    task_persistence_across_api_restart: Literal[False]
    production_approved: Literal[False]


class SingleAgentConfig(AgentModel):
    schema_version: Literal["1.0"]
    config_version: Literal["single-agent-tools-v1"]
    purpose: Literal["BOUNDED_SINGLE_AGENT_TYPED_TOOLS"]
    upstream: AgentUpstreamIdentity
    planner: AgentPlannerPolicy
    evidence_selection: AgentEvidenceSelectionPolicy
    tools: tuple[AgentToolPolicy, ...] = Field(min_length=4, max_length=4)
    market_data: AgentMarketDataPolicy
    sse: AgentSsePolicy
    boundaries: AgentBoundaries

    @model_validator(mode="after")
    def validate_tools(self) -> "SingleAgentConfig":
        expected: tuple[ToolName, ...] = (
            "search_documents",
            "inspect_document_artifact",
            "query_market_data",
            "calculate_event_return",
        )
        names = tuple(tool.name for tool in self.tools)
        if names != expected:
            raise ValueError("Agent tools must match the fixed execution order")
        if self.tools[0].network_access != "controlled_retrieval_adapter_only":
            raise ValueError(
                "search_documents must use only the controlled retrieval Adapter"
            )
        if any(tool.network_access != "none" for tool in self.tools[1:]):
            raise ValueError("non-retrieval tools cannot use network access")
        if self.market_data.allowed_symbols != ("AAPL", "NVDA"):
            raise ValueError("M14 market symbols must preserve AAPL/NVDA order")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_agent_config_bytes(self)).hexdigest()

    def tool_policy(self, name: ToolName) -> AgentToolPolicy:
        for policy in self.tools:
            if policy.name == name:
                return policy
        raise AgentContractError(f"Agent tool {name} is not allowlisted")


class AgentPlannerRequest(AgentModel):
    raw_query: str = Field(min_length=1, max_length=2_000)
    explicit_company_code: Literal["AAPL", "NVDA"] | None = None
    document_types: tuple[Literal["10-K", "10-Q"], ...] = ()
    as_of: date | None = None
    reference_date: date
    published_from: date | None = Field(default=None, exclude=True)
    published_to: date | None = Field(default=None, exclude=True)
    event_type: Literal["share_repurchase"] | None = Field(
        default=None,
        exclude=True,
    )
    benchmark: Literal["SPY", "XLK", "SOXX"] | None = Field(
        default=None,
        exclude=True,
    )
    window_sessions: int | None = Field(
        default=None,
        ge=1,
        le=20,
        exclude=True,
    )

    @model_validator(mode="after")
    def validate_request(self) -> "AgentPlannerRequest":
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("Agent document types cannot contain duplicates")
        if (
            self.published_from is not None
            and self.published_to is not None
            and self.published_from > self.published_to
        ):
            raise ValueError("Agent published date range is reversed")
        if self.as_of is not None:
            if self.published_from is not None and self.as_of < self.published_from:
                raise ValueError("Agent As-Of precedes published_from")
            if self.published_to is not None and self.as_of > self.published_to:
                raise ValueError("Agent As-Of follows published_to")
        return self


class PlannedAgentToolCall(AgentModel):
    sequence: int = Field(ge=1, le=4)
    call_id: str = Field(pattern=TOOL_CALL_ID_PATTERN)
    tool_name: ToolName
    depends_on: tuple[str, ...]
    purpose: str = Field(min_length=4, max_length=300)
    argument_preview: dict[str, JsonValue]

    @model_validator(mode="after")
    def validate_dependencies(self) -> "PlannedAgentToolCall":
        if len(self.depends_on) != len(set(self.depends_on)):
            raise ValueError("Agent tool dependencies must be unique")
        if any(
            re.fullmatch(TOOL_CALL_ID_PATTERN, dependency) is None
            for dependency in self.depends_on
        ):
            raise ValueError("Agent tool dependency ID is invalid")
        return self


class AgentPlan(AgentModel):
    schema_version: Literal["1.0"]
    config_version: Literal["single-agent-tools-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    status: AgentPlanStatus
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
    window_sessions: int | None = Field(default=None, ge=1, le=20)
    intent: Literal["filing_event_return"] | None
    reason_codes: tuple[str, ...] = Field(min_length=1)
    user_message: str = Field(min_length=1, max_length=500)
    search_query: str | None = Field(default=None, max_length=1_200)
    tool_calls: tuple[PlannedAgentToolCall, ...]

    @model_validator(mode="after")
    def validate_plan(self) -> "AgentPlan":
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("Agent plan document types must be unique")
        if self.status == "EXECUTE":
            if (
                self.route != "agentic_mixed"
                or self.company_code is None
                or self.event_as_of is None
                or self.benchmark is None
                or self.window_sessions is None
                or self.intent is None
                or self.search_query is None
                or len(self.tool_calls) != 4
            ):
                raise ValueError("executable Agent plan is incomplete")
            if tuple(call.sequence for call in self.tool_calls) != (1, 2, 3, 4):
                raise ValueError("Agent tool plan sequence must be contiguous")
            if len({call.call_id for call in self.tool_calls}) != 4:
                raise ValueError("Agent tool call IDs must be unique")
            known: set[str] = set()
            for call in self.tool_calls:
                if not set(call.depends_on).issubset(known):
                    raise ValueError(
                        "Agent tool dependency must reference an earlier call"
                    )
                known.add(call.call_id)
        elif self.tool_calls or self.search_query is not None:
            raise ValueError("stopped Agent plan cannot expose tool execution")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_agent_plan_bytes(self)).hexdigest()


class ToolRect(AgentModel):
    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_rect(self) -> "ToolRect":
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("tool rectangle must have positive area")
        return self


class ToolSourceSpan(AgentModel):
    block_id: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)
    bbox: ToolRect

    @model_validator(mode="after")
    def validate_span(self) -> "ToolSourceSpan":
        if self.end_char <= self.start_char:
            raise ValueError("tool source span is empty or reversed")
        return self


class SearchDocumentsToolInput(AgentModel):
    query: str = Field(min_length=3, max_length=1_200)
    company_codes: tuple[Literal["AAPL", "NVDA"], ...] = Field(
        min_length=1,
        max_length=1,
    )
    as_of: date
    document_types: tuple[Literal["10-K", "10-Q"], ...] = ()


class SearchToolEvidence(AgentModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    retrieval_rank: int = Field(ge=1)
    retrieval_score: float
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    title: str
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    quote: str = Field(min_length=1)
    source_spans: tuple[ToolSourceSpan, ...] = Field(min_length=1)
    matched_event_terms: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_retrieval_evidence(self) -> "SearchToolEvidence":
        if not math.isfinite(self.retrieval_score):
            raise ValueError("search Evidence score must be finite")
        if len(self.matched_event_terms) != len(set(self.matched_event_terms)):
            raise ValueError("matched Agent Evidence terms must be unique")
        if any(
            not term or term != term.strip().casefold()
            for term in self.matched_event_terms
        ):
            raise ValueError(
                "matched Agent Evidence terms must be normalized"
            )
        return self


class SearchDocumentsToolOutput(AgentModel):
    retrieval_trace_id: str = Field(pattern=SHA256_PATTERN)
    route: Literal["temporal_rag"]
    company_code: Literal["AAPL", "NVDA"]
    current_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    current_document_published_date: date
    context_fingerprint: str = Field(pattern=SHA256_PATTERN)
    coverage_status: Literal["COVERED"]
    selected_evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    evidence_selection_strategy: Literal[
        "current_document_ranked_lexical_guard_v1"
    ]
    evidence: tuple[SearchToolEvidence, ...] = Field(min_length=1)
    assumptions: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_output(self) -> "SearchDocumentsToolOutput":
        evidence_ids = tuple(item.evidence_id for item in self.evidence)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("search tool Evidence IDs must be unique")
        retrieval_ranks = tuple(
            item.retrieval_rank for item in self.evidence
        )
        if len(retrieval_ranks) != len(set(retrieval_ranks)):
            raise ValueError("search tool retrieval ranks must be unique")
        if not any(
            item.document_id == self.current_document_id for item in self.evidence
        ):
            raise ValueError(
                "search tool must expose Evidence from the current document"
            )
        selected = next(
            (
                item
                for item in self.evidence
                if item.evidence_id == self.selected_evidence_id
            ),
            None,
        )
        if (
            selected is None
            or selected.document_id != self.current_document_id
            or not selected.matched_event_terms
        ):
            raise ValueError(
                "selected Agent Evidence must be event-relevant and current"
            )
        eligible = tuple(
            item
            for item in self.evidence
            if item.document_id == self.current_document_id
            and item.matched_event_terms
        )
        if selected.retrieval_rank != min(
            item.retrieval_rank for item in eligible
        ):
            raise ValueError(
                "selected Agent Evidence must have the best eligible rank"
            )
        return self


class InspectDocumentArtifactToolInput(AgentModel):
    search_call_id: str = Field(pattern=TOOL_CALL_ID_PATTERN)
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)


class InspectDocumentArtifactToolOutput(AgentModel):
    evidence_id: str = Field(pattern=EVIDENCE_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    block_id: str
    bbox: ToolRect
    quote: str = Field(min_length=1)
    content_url: str = Field(pattern=r"^/api/v1/documents/.+/content$")
    source_span_count: int = Field(ge=1)


class QueryMarketDataToolInput(AgentModel):
    symbol: Literal["AAPL", "NVDA"]
    benchmark: Literal["SPY", "XLK", "SOXX"]
    start_date: date
    end_date: date
    fields: tuple[Literal["adjusted_close"], ...] = ("adjusted_close",)

    @model_validator(mode="after")
    def validate_range(self) -> "QueryMarketDataToolInput":
        if self.end_date < self.start_date:
            raise ValueError("market-data date range is reversed")
        if self.fields != ("adjusted_close",):
            raise ValueError("M14 market-data fields are fixed")
        return self


class MarketDataObservation(AgentModel):
    date: date
    symbol_adjusted_close: float = Field(gt=0)
    benchmark_adjusted_close: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_prices(self) -> "MarketDataObservation":
        if not math.isfinite(
            self.symbol_adjusted_close
        ) or not math.isfinite(self.benchmark_adjusted_close):
            raise ValueError("market-data prices must be finite")
        return self


class QueryMarketDataToolOutput(AgentModel):
    dataset_id: Literal[
        "filing_event_market_snapshot",
        "market_daily_sql_foundation",
    ]
    dataset_version: Literal[
        "filing_event_market_snapshot_v1",
        "market_daily_sql_foundation_v1",
    ]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    source_name: str
    symbol: Literal["AAPL", "NVDA"]
    benchmark: Literal["SPY", "XLK", "SOXX"]
    requested_start_date: date
    requested_end_date: date
    observations: tuple[MarketDataObservation, ...] = Field(min_length=3)
    runtime_network_access: Literal[False]

    @model_validator(mode="after")
    def validate_observations(self) -> "QueryMarketDataToolOutput":
        dates = tuple(item.date for item in self.observations)
        if dates != tuple(sorted(dates)) or len(dates) != len(set(dates)):
            raise ValueError("market-data observations must be unique and ordered")
        if (
            dates[0] < self.requested_start_date
            or dates[-1] > self.requested_end_date
        ):
            raise ValueError("market-data observation exceeds requested range")
        return self


class CalculateEventReturnToolInput(AgentModel):
    market_data_call_id: str = Field(pattern=TOOL_CALL_ID_PATTERN)
    publication_date: date
    window_sessions: int = Field(ge=1, le=20)
    method: Literal["close_to_close_after_publication_v1"]


class CalculateEventReturnToolOutput(AgentModel):
    symbol: Literal["AAPL", "NVDA"]
    benchmark: Literal["SPY", "XLK", "SOXX"]
    method: Literal["close_to_close_after_publication_v1"]
    publication_date: date
    baseline_date: date
    event_session_date: date
    end_date: date
    window_sessions: int = Field(ge=1, le=20)
    symbol_start_price: float = Field(gt=0)
    symbol_end_price: float = Field(gt=0)
    benchmark_start_price: float = Field(gt=0)
    benchmark_end_price: float = Field(gt=0)
    symbol_return: float
    benchmark_return: float
    excess_return: float
    formula: Literal[
        "(end_adjusted_close / baseline_adjusted_close) - 1; "
        "excess = symbol_return - benchmark_return"
    ]
    assumptions: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_result(self) -> "CalculateEventReturnToolOutput":
        if not all(
            math.isfinite(value)
            for value in (
                self.symbol_return,
                self.benchmark_return,
                self.excess_return,
            )
        ):
            raise ValueError("event-return values must be finite")
        if self.baseline_date > self.publication_date:
            raise ValueError("baseline date cannot follow publication")
        if not (
            self.publication_date
            < self.event_session_date
            <= self.end_date
        ):
            raise ValueError("event-return trading dates are inconsistent")
        expected_excess = round(
            self.symbol_return - self.benchmark_return,
            10,
        )
        if not math.isclose(
            self.excess_return,
            expected_excess,
            rel_tol=0,
            abs_tol=1e-10,
        ):
            raise ValueError("event-return excess value does not balance")
        return self


ToolInput = (
    SearchDocumentsToolInput
    | InspectDocumentArtifactToolInput
    | QueryMarketDataToolInput
    | CalculateEventReturnToolInput
)
ToolOutput = (
    SearchDocumentsToolOutput
    | InspectDocumentArtifactToolOutput
    | QueryMarketDataToolOutput
    | CalculateEventReturnToolOutput
)


class AgentToolCallSnapshot(AgentModel):
    call_id: str = Field(pattern=TOOL_CALL_ID_PATTERN)
    sequence: int = Field(ge=1, le=4)
    tool_name: ToolName
    status: ToolCallStatus
    arguments: dict[str, JsonValue]
    result: dict[str, JsonValue] | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    duration_milliseconds: float | None = Field(default=None, ge=0)
    retry_count: int = Field(default=0, ge=0, le=2)
    error_code: str | None = None
    error_message: str | None = None

    @model_validator(mode="after")
    def validate_timestamps(self) -> "AgentToolCallSnapshot":
        for timestamp in (self.started_at, self.completed_at):
            if timestamp is not None and (
                timestamp.tzinfo is None or timestamp.utcoffset() is None
            ):
                raise ValueError("Agent tool timestamps must be timezone-aware")
        if self.status == "COMPLETED" and (
            self.result is None
            or self.started_at is None
            or self.completed_at is None
            or self.duration_milliseconds is None
        ):
            raise ValueError("completed Agent tool call is incomplete")
        if self.status in {"FAILED", "TIMED_OUT"} and self.error_code is None:
            raise ValueError("failed Agent tool call requires an error code")
        return self


class AgentTaskEvent(AgentModel):
    event_id: str = Field(pattern=EVENT_ID_PATTERN)
    trace_id: str = Field(pattern=SHA256_PATTERN)
    task_id: str = Field(pattern=TASK_ID_PATTERN)
    sequence: int = Field(ge=1)
    schema_version: Literal["1.0"]
    type: AgentEventType
    timestamp: datetime
    payload: dict[str, JsonValue]
    fingerprint: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_event(self) -> "AgentTaskEvent":
        if (
            self.timestamp.tzinfo is None
            or self.timestamp.utcoffset() is None
        ):
            raise ValueError("Agent event timestamp must be timezone-aware")
        expected = agent_event_fingerprint(
            task_id=self.task_id,
            trace_id=self.trace_id,
            sequence=self.sequence,
            event_type=self.type,
            payload=self.payload,
        )
        if self.fingerprint != expected:
            raise ValueError("Agent event fingerprint does not match its payload")
        if self.event_id != f"evt_{expected[:24]}":
            raise ValueError("Agent event ID does not match its fingerprint")
        return self


class MarketDataProvider(AgentModel):
    name: str = Field(min_length=2, max_length=120)
    normalization: Literal[
        "utc_session_date_and_adjusted_close_rounded_6dp_v1"
    ]
    raw_responses_committed: Literal[False]


class MarketDataPoint(AgentModel):
    date: date
    adjusted_close: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_price(self) -> "MarketDataPoint":
        if not math.isfinite(self.adjusted_close):
            raise ValueError("market-data adjusted close must be finite")
        return self


class MarketSeriesSegment(AgentModel):
    segment_id: str = Field(pattern=AGENT_ID_PATTERN)
    symbol: Literal["AAPL", "NVDA", "SPY"]
    currency: Literal["USD"]
    start_date: date
    end_date: date
    source_url: str = Field(pattern=r"^https://query1\.finance\.yahoo\.com/")
    source_response_sha256: str = Field(pattern=SHA256_PATTERN)
    points: tuple[MarketDataPoint, ...] = Field(min_length=3)

    @model_validator(mode="after")
    def validate_segment(self) -> "MarketSeriesSegment":
        dates = tuple(point.date for point in self.points)
        if self.end_date < self.start_date:
            raise ValueError("market-data segment range is reversed")
        if dates != tuple(sorted(dates)) or len(dates) != len(set(dates)):
            raise ValueError("market-data segment dates must be unique and ordered")
        if dates[0] != self.start_date or dates[-1] != self.end_date:
            raise ValueError("market-data segment boundaries do not match points")
        return self


class SupportedEventDocument(AgentModel):
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: Literal["AAPL", "NVDA"]
    published_date: date
    benchmark: Literal["SPY", "XLK", "SOXX"]


class MarketDataBoundaries(AgentModel):
    runtime_network_access: Literal[False]
    price_field: Literal["adjusted_close"]
    event_return_method: Literal["close_to_close_after_publication_v1"]
    intraday_publication_timestamp_available: Literal[False]
    production_market_data: Literal[False]
    investment_advice: Literal[False]


class FilingEventMarketSnapshot(AgentModel):
    schema_version: Literal["1.0"]
    dataset_id: Literal["filing_event_market_snapshot"]
    dataset_version: Literal["filing_event_market_snapshot_v1"]
    frozen_on: date
    provider: MarketDataProvider
    series_segments: tuple[MarketSeriesSegment, ...] = Field(min_length=4)
    supported_event_documents: tuple[SupportedEventDocument, ...] = Field(
        min_length=2,
        max_length=2,
    )
    boundaries: MarketDataBoundaries
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_snapshot(self) -> "FilingEventMarketSnapshot":
        segment_ids = tuple(
            segment.segment_id for segment in self.series_segments
        )
        if len(segment_ids) != len(set(segment_ids)):
            raise ValueError("market-data segment IDs must be unique")
        document_ids = tuple(
            document.document_id for document in self.supported_event_documents
        )
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("supported market event documents must be unique")
        companies = tuple(
            document.company_code for document in self.supported_event_documents
        )
        if companies != ("NVDA", "AAPL"):
            raise ValueError(
                "M14 market event documents must preserve NVDA/AAPL freeze order"
            )
        values: dict[tuple[str, date], float] = {}
        for segment in self.series_segments:
            for point in segment.points:
                key = (segment.symbol, point.date)
                previous = values.get(key)
                if previous is not None and previous != point.adjusted_close:
                    raise ValueError(
                        "overlapping market-data segments disagree on a price"
                    )
                values[key] = point.adjusted_close
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_market_snapshot_bytes(self)
        ).hexdigest()


def load_single_agent_config(path: Path) -> SingleAgentConfig:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise AgentContractError(f"Agent config {resolved} does not exist")
    try:
        return SingleAgentConfig.model_validate_json(
            resolved.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise AgentContractError(f"Agent config {resolved} is invalid") from error


def load_market_data_snapshot(path: Path) -> FilingEventMarketSnapshot:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise AgentContractError(
            f"market-data snapshot {resolved} does not exist"
        )
    try:
        return FilingEventMarketSnapshot.model_validate_json(
            resolved.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise AgentContractError(
            f"market-data snapshot {resolved} is invalid"
        ) from error


def validate_tool_input(
    tool_name: ToolName,
    payload: dict[str, JsonValue],
) -> ToolInput:
    model: type[BaseModel]
    if tool_name == "search_documents":
        model = SearchDocumentsToolInput
    elif tool_name == "inspect_document_artifact":
        model = InspectDocumentArtifactToolInput
    elif tool_name == "query_market_data":
        model = QueryMarketDataToolInput
    else:
        model = CalculateEventReturnToolInput
    try:
        value = model.model_validate(payload)
    except ValidationError as error:
        raise AgentContractError(
            f"{tool_name} input failed strict validation"
        ) from error
    return value


def validate_tool_output(
    tool_name: ToolName,
    value: BaseModel,
) -> ToolOutput:
    expected: type[BaseModel]
    if tool_name == "search_documents":
        expected = SearchDocumentsToolOutput
    elif tool_name == "inspect_document_artifact":
        expected = InspectDocumentArtifactToolOutput
    elif tool_name == "query_market_data":
        expected = QueryMarketDataToolOutput
    else:
        expected = CalculateEventReturnToolOutput
    if not isinstance(value, expected):
        raise AgentContractError(
            f"{tool_name} returned {type(value).__name__}, expected "
            f"{expected.__name__}"
        )
    return value


def canonical_agent_config_bytes(config: SingleAgentConfig) -> bytes:
    return _canonical_bytes(config.model_dump(mode="json"))


def canonical_agent_plan_bytes(plan: AgentPlan) -> bytes:
    return _canonical_bytes(plan.model_dump(mode="json"))


def canonical_market_snapshot_bytes(
    snapshot: FilingEventMarketSnapshot,
) -> bytes:
    return _canonical_bytes(snapshot.model_dump(mode="json"))


def agent_event_fingerprint(
    *,
    task_id: str,
    trace_id: str,
    sequence: int,
    event_type: AgentEventType,
    payload: dict[str, JsonValue],
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "task_id": task_id,
                "trace_id": trace_id,
                "sequence": sequence,
                "type": event_type,
                "payload": payload,
            }
        )
    ).hexdigest()


def build_agent_event(
    *,
    task_id: str,
    trace_id: str,
    sequence: int,
    event_type: AgentEventType,
    timestamp: datetime,
    payload: dict[str, JsonValue],
) -> AgentTaskEvent:
    fingerprint = agent_event_fingerprint(
        task_id=task_id,
        trace_id=trace_id,
        sequence=sequence,
        event_type=event_type,
        payload=payload,
    )
    return AgentTaskEvent(
        event_id=f"evt_{fingerprint[:24]}",
        trace_id=trace_id,
        task_id=task_id,
        sequence=sequence,
        schema_version="1.0",
        type=event_type,
        timestamp=timestamp,
        payload=payload,
        fingerprint=fingerprint,
    )


def _canonical_bytes(payload: object) -> bytes:
    value = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{value}\n".encode()
