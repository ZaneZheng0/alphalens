"""Public M12 controlled online retrieval and ContextPack contracts."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


class OnlineRetrievalApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class ControlledQueryRequest(OnlineRetrievalApiModel):
    query: str = Field(min_length=1, max_length=2_000)
    company_code: Literal["AAPL", "NVDA"] | None = None
    document_types: tuple[Literal["10-K", "10-Q"], ...] = ()
    published_from: date | None = None
    published_to: date | None = None
    as_of: date | None = None
    debug: bool = True

    @model_validator(mode="after")
    def validate_request(self) -> "ControlledQueryRequest":
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("documentTypes cannot contain duplicates")
        if (
            self.published_from is not None
            and self.published_to is not None
            and self.published_from > self.published_to
        ):
            raise ValueError("publishedFrom cannot be after publishedTo")
        return self


class ControlledTemporalDetail(OnlineRetrievalApiModel):
    as_of: date | None
    published_from: date | None
    published_to: date | None
    report_year: int | None
    latest_only: bool
    date_mentions: tuple[str, ...]
    sort_constraint: Literal["relevance", "published_date_desc"]


class ControlledQueryDetail(OnlineRetrievalApiModel):
    execution_status: Literal[
        "EXECUTE",
        "CLARIFICATION_REQUIRED",
        "REFUSED",
        "ROUTE_DEFERRED",
    ]
    raw_query: str
    normalized_query: str
    language: Literal["en", "zh-CN"]
    route: Literal["text_rag", "temporal_rag", "agentic_mixed", "multimodal"]
    company_code: str | None
    detected_company_codes: tuple[str, ...]
    document_types: tuple[str, ...]
    event_type: Literal["share_repurchase"] | None
    temporal: ControlledTemporalDetail
    reason_codes: tuple[str, ...] = Field(min_length=1)
    user_message: str


class ControlledFilterDetail(OnlineRetrievalApiModel):
    company_codes: tuple[str, ...]
    document_ids: tuple[str, ...]
    document_types: tuple[str, ...]
    published_from: date | None
    published_to: date | None
    as_of: date | None
    latest_document_only: bool
    hard_filter_applied: bool


class ControlledRuntimeDetail(OnlineRetrievalApiModel):
    candidate_id: Literal["qwen3-embedding-0.6b"] | None
    runtime_fingerprint: str | None
    query_token_count: int | None = Field(default=None, ge=1, le=1024)
    model_loaded_in_api: bool
    reranker_decision: Literal["NO_RERANKER_PASSED"]
    reranker_fallback: Literal["rrf"]


class TemporalDocumentStateDetail(OnlineRetrievalApiModel):
    document_id: str
    document_type: str
    report_period: str | None
    published_date: date
    availability: Literal["AVAILABLE", "NOT_YET_AVAILABLE"]
    role: Literal[
        "CURRENT",
        "PRIOR",
        "HISTORICAL",
        "FILTERED_OUT",
        "FUTURE",
    ]
    eligible_for_query: bool
    selected_for_retrieval: bool


class TemporalProgressionEdgeDetail(OnlineRetrievalApiModel):
    relation_id: str
    relation_type: Literal["PROGRESSES"]
    source_document_id: str
    target_document_id: str
    source_published_date: date
    target_published_date: date
    effective_at: datetime
    evidence_block_id: str
    evidence_page_number: int = Field(ge=1)
    evidence_chunk_ids: tuple[str, ...] = Field(min_length=1)
    rationale: str


class TemporalAsOfResolutionDetail(OnlineRetrievalApiModel):
    schema_version: Literal["1.0"]
    fingerprint: str
    config_version: Literal["temporal-as-of-resolution-v1"]
    config_fingerprint: str
    mode: Literal["STATE_AS_OF", "LATEST_STATE", "PROGRESSION_COMPARE"]
    company_code: str
    event_id: str
    event_status: Literal["IN_PROGRESS", "COMPLETED", "UNKNOWN"]
    requested_as_of: date | None
    effective_as_of: date
    as_of_source: Literal[
        "EXPLICIT_AS_OF",
        "PUBLISHED_TO",
        "REFERENCE_DATE",
    ]
    available_document_ids: tuple[str, ...] = Field(min_length=1)
    eligible_document_ids: tuple[str, ...] = Field(min_length=1)
    excluded_future_document_ids: tuple[str, ...]
    current_document_id: str
    prior_document_id: str | None
    retrieval_document_ids: tuple[str, ...] = Field(min_length=1, max_length=2)
    document_states: tuple[TemporalDocumentStateDetail, ...] = Field(
        min_length=2
    )
    progression_edges: tuple[TemporalProgressionEdgeDetail, ...]
    relation_types_applied: tuple[Literal["PROGRESSES"], ...]
    correction_resolution_applied: Literal[False]
    supersession_resolution_applied: Literal[False]
    cancellation_resolution_applied: Literal[False]
    conflict_resolution_applied: Literal[False]
    assumptions: tuple[str, ...] = Field(min_length=1)


class OnlineRectDetail(OnlineRetrievalApiModel):
    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)


class OnlineSourceSpanDetail(OnlineRetrievalApiModel):
    block_id: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)
    bbox: OnlineRectDetail
    overlap_from_previous: bool


class OnlineContributionDetail(OnlineRetrievalApiModel):
    source: Literal["bm25", "dense"]
    source_rank: int = Field(ge=1)
    source_score: float
    weight: float = Field(gt=0)
    contribution: float = Field(gt=0)


class OnlineResultDetail(OnlineRetrievalApiModel):
    rank: int = Field(ge=1)
    score: float
    chunk_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    document_type: str
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    content_hash: str
    content_excerpt: str
    source_spans: tuple[OnlineSourceSpanDetail, ...] = Field(min_length=1)
    contributions: tuple[OnlineContributionDetail, ...] = ()


class OnlineLaneDetail(OnlineRetrievalApiModel):
    strategy: Literal["bm25", "dense", "rrf"]
    top_k: int = Field(ge=1)
    engine_milliseconds: int | None = Field(default=None, ge=0)
    wall_milliseconds: float = Field(ge=0)
    results: tuple[OnlineResultDetail, ...]


class ContextCoverageDetail(OnlineRetrievalApiModel):
    requirement: Literal["query_evidence"]
    status: Literal["COVERED", "MISSING"]
    evidence_ids: tuple[str, ...]
    note: str


class ContextEvidenceDetail(OnlineRetrievalApiModel):
    evidence_id: str
    retrieval_rank: int = Field(ge=1)
    retrieval_score: float
    chunk_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    title: str
    document_type: str
    report_period: str | None
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    quote: str
    source_spans: tuple[OnlineSourceSpanDetail, ...] = Field(min_length=1)


class ContextEvidenceGroupDetail(OnlineRetrievalApiModel):
    group_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    title: str
    document_type: str
    report_period: str | None
    published_date: date
    section_path: tuple[str, ...] = Field(min_length=1)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    context_mode: Literal["parent_full", "child_window", "child_only"]
    context_text: str
    context_units: int = Field(ge=1)
    neighbor_child_ids: tuple[str, ...]
    evidence: tuple[ContextEvidenceDetail, ...] = Field(min_length=1)


class ContextBudgetDetail(OnlineRetrievalApiModel):
    unit_name: Literal["unicode-budget"]
    unit_version: Literal["1.0"]
    maximum_units: int = Field(ge=1)
    used_units: int = Field(ge=0)
    remaining_units: int = Field(ge=0)
    exact_model_tokens: Literal[False]


class ContextPackDetail(OnlineRetrievalApiModel):
    schema_version: Literal["1.0"]
    fingerprint: str
    query: str
    route: Literal["text_rag", "temporal_rag"]
    company_code: str
    coverage: tuple[ContextCoverageDetail, ...] = Field(min_length=1)
    evidence_groups: tuple[ContextEvidenceGroupDetail, ...]
    assumptions: tuple[str, ...]
    allowed_citation_ids: tuple[str, ...]
    budget: ContextBudgetDetail
    reranker_applied: Literal[False]
    temporal_relation_resolution_applied: bool
    answer_generation_allowed: Literal[False]


class ControlledTimingDetail(OnlineRetrievalApiModel):
    router_milliseconds: float = Field(ge=0)
    corpus_milliseconds: float = Field(ge=0)
    temporal_resolution_milliseconds: float = Field(ge=0)
    query_embedding_milliseconds: float = Field(ge=0)
    bm25_wall_milliseconds: float = Field(ge=0)
    bm25_engine_milliseconds: int | None = Field(default=None, ge=0)
    dense_wall_milliseconds: float = Field(ge=0)
    dense_engine_milliseconds: int | None = Field(default=None, ge=0)
    fusion_milliseconds: float = Field(ge=0)
    context_compiler_milliseconds: float = Field(ge=0)
    total_milliseconds: float = Field(ge=0)


class ControlledTraceStepDetail(OnlineRetrievalApiModel):
    sequence: int = Field(ge=1)
    code: str
    label: str
    detail: str
    status: Literal["COMPLETED", "SKIPPED", "STOPPED"]


class ControlledCapabilityBoundaryDetail(OnlineRetrievalApiModel):
    controlled_online_query_available: Literal[True]
    live_query_executed: bool
    query_router_executed: Literal[True]
    selected_embedding_loaded: bool
    bm25_executed: bool
    dense_executed: bool
    rrf_executed: bool
    reranker_executed: Literal[False]
    context_pack_compiled: bool
    temporal_relation_resolution_executed: bool
    agent_tools_executed: Literal[False]
    multimodal_model_executed: Literal[False]
    answer_generated: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]


class ControlledRetrievalResponse(OnlineRetrievalApiModel):
    status: Literal[
        "ONLINE_RETRIEVAL_COMPLETED",
        "CLARIFICATION_REQUIRED",
        "REFUSED",
        "ROUTE_DEFERRED",
    ]
    trace_id: str
    config_version: Literal["controlled-online-retrieval-v1"]
    config_fingerprint: str
    temporal_config_version: Literal["temporal-as-of-resolution-v1"]
    temporal_config_fingerprint: str
    index_alias: str
    query: ControlledQueryDetail
    filters: ControlledFilterDetail
    temporal_resolution: TemporalAsOfResolutionDetail | None
    runtime: ControlledRuntimeDetail
    lanes: tuple[OnlineLaneDetail, ...]
    context_pack: ContextPackDetail | None
    timing: ControlledTimingDetail
    trace: tuple[ControlledTraceStepDetail, ...] = Field(min_length=1)
    capability_boundary: ControlledCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_response(self) -> "ControlledRetrievalResponse":
        executed = self.status == "ONLINE_RETRIEVAL_COMPLETED"
        if executed:
            if (
                len(self.lanes) != 3
                or self.context_pack is None
                or not self.capability_boundary.live_query_executed
            ):
                raise ValueError(
                    "completed online retrieval requires three lanes and ContextPack"
                )
            temporal = self.query.route == "temporal_rag"
            if temporal and (
                self.temporal_resolution is None
                or not self.capability_boundary
                .temporal_relation_resolution_executed
                or not self.context_pack.temporal_relation_resolution_applied
            ):
                raise ValueError(
                    "completed temporal retrieval requires As-Of resolution"
                )
            if not temporal and (
                self.temporal_resolution is not None
                or self.capability_boundary
                .temporal_relation_resolution_executed
                or self.context_pack.temporal_relation_resolution_applied
            ):
                raise ValueError(
                    "text retrieval cannot claim temporal relation resolution"
                )
        elif (
            self.lanes
            or self.context_pack is not None
            or self.temporal_resolution is not None
            or self.capability_boundary.live_query_executed
            or self.capability_boundary.temporal_relation_resolution_executed
        ):
            raise ValueError(
                "non-executable response cannot expose search results or ContextPack"
            )
        return self
