"""Public contracts for bounded correction-aware Temporal RAG."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from alphalens_core.temporal import (
    CorrectionAvailability,
    CorrectionDocumentRole,
    CorrectionRelationScope,
    CorrectionRelationType,
    CorrectionResolutionStatus,
    VersionStatus,
)
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CorrectionApiModel(BaseModel):
    """Base model for immutable camel-cased M19 API contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class CorrectionQueryRequest(CorrectionApiModel):
    """One bounded correction-aware query."""

    query: str = Field(min_length=8, max_length=1000)
    as_of: date | None = None
    company_code: str | None = Field(default=None, min_length=1, max_length=32)
    report_period: str | None = Field(default=None, min_length=4, max_length=80)
    field_path: str | None = Field(
        default=None,
        pattern=r"^[a-z][a-z0-9_.-]{2,240}$",
    )


class CorrectionRectDetail(CorrectionApiModel):
    """One server-owned normalized top-left PDF rectangle."""

    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)


class CorrectionRoutingDetail(CorrectionApiModel):
    """Deterministic company, period, field, and As-Of routing trace."""

    status: Literal["ROUTED", "NEEDS_CLARIFICATION"]
    normalized_query: str
    company_code: str
    company_source: Literal["EXPLICIT", "QUERY", "BOUNDED_DEFAULT"]
    report_period: str
    report_period_source: Literal["EXPLICIT", "QUERY", "BOUNDED_DEFAULT"]
    field_path: str
    field_label: str
    field_source: Literal["EXPLICIT", "QUERY_ALIAS", "CONFIG_DEFAULT"]
    matched_aliases: tuple[str, ...]
    requested_as_of: date | None
    as_of_source: Literal["EXPLICIT", "MISSING"]
    deterministic: Literal[True]
    answer_model_enabled: Literal[False]


class CorrectionDocumentTimelineDetail(CorrectionApiModel):
    """One immutable document and its version state at the requested cutoff."""

    document_id: str
    title: str
    document_type: str
    report_period: str
    published_date: date
    role: CorrectionDocumentRole
    availability: CorrectionAvailability
    version_status: VersionStatus
    contains_field_correction: bool
    selected_for_retrieval: bool
    content_available: bool
    content_url: str
    official_source_url: AnyHttpUrl
    source_hash: str


class CorrectionRelationDetail(CorrectionApiModel):
    """One source-backed correction-chain edge."""

    relation_id: str
    relation_type: CorrectionRelationType
    scope: CorrectionRelationScope
    source_document_id: str
    target_document_id: str
    effective_at: datetime
    availability: Literal["AVAILABLE", "NOT_YET_AVAILABLE"]
    applied: bool
    evidence_ids: tuple[str, ...]
    rationale: str


class CorrectionEvidenceDetail(CorrectionApiModel):
    """One server-owned PDF Evidence locator safe for browser rendering."""

    evidence_id: str
    document_id: str
    document_role: CorrectionDocumentRole
    document_title: str
    document_type: str
    report_period: str
    published_date: date
    content_available: bool
    content_url: str
    official_source_url: AnyHttpUrl
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...]
    block_id: str
    chunk_ids: tuple[str, ...] = Field(min_length=1)
    bbox: tuple[CorrectionRectDetail, ...] = Field(min_length=1)
    quote: str = Field(min_length=8, max_length=5000)


class CorrectionValueComparisonDetail(CorrectionApiModel):
    """Visible old/new/adopted state without leaking future correction values."""

    correction_id: str | None
    field_path: str
    field_label: str
    report_period: str
    unit: str
    old_value: Decimal | None
    corrected_value: Decimal | None
    adopted_value: Decimal | None
    adjustment: Decimal | None
    effective_at: datetime | None
    old_evidence_id: str | None
    corrected_evidence_id: str | None
    confirmation_evidence_ids: tuple[str, ...]
    value_source: Literal["NONE", "ORIGINAL", "CORRECTION", "CONFLICT"]
    rationale: str


class CorrectionConflictDetail(CorrectionApiModel):
    """One incompatible candidate retained instead of silently merging."""

    correction_id: str
    value: Decimal
    document_id: str
    evidence_id: str
    effective_at: datetime


class CorrectionPreservedFieldDetail(CorrectionApiModel):
    """One unchanged field that remains citable from the original filing."""

    field_path: str
    field_label: str
    report_period: str
    unit: str
    value: Decimal
    evidence_id: str
    rationale: str


class CorrectionResolutionDetail(CorrectionApiModel):
    """Complete correction-aware state for one field and As-Of date."""

    status: CorrectionResolutionStatus
    requested_as_of: date
    available_document_ids: tuple[str, ...]
    excluded_future_document_ids: tuple[str, ...]
    documents: tuple[CorrectionDocumentTimelineDetail, ...]
    relations: tuple[CorrectionRelationDetail, ...]
    comparison: CorrectionValueComparisonDetail
    evidence: tuple[CorrectionEvidenceDetail, ...]
    conflicts: tuple[CorrectionConflictDetail, ...]
    preserved_unchanged_fields: tuple[CorrectionPreservedFieldDetail, ...]
    field_level_correction_applied: bool
    document_level_supersession_applied: bool
    no_silent_merge: Literal[True]
    rationale: str
    assumptions: tuple[str, ...]


class CorrectionCapabilityBoundaryDetail(CorrectionApiModel):
    """Explicitly state the M19 capability and non-claims."""

    correction_aware_temporal_rag: Literal[True]
    deterministic_field_router: Literal[True]
    server_owned_evidence_locators: Literal[True]
    future_documents_excluded_from_evidence: Literal[True]
    field_level_not_document_level: Literal[True]
    no_silent_merge: Literal[True]
    answer_model_enabled: Literal[False]
    arbitrary_table_extraction: Literal[False]
    production_approved: Literal[False]


class CorrectionQueryResponse(CorrectionApiModel):
    """Bounded query result or explicit clarification state."""

    schema_version: Literal["1.0"]
    trace_id: str
    status: Literal[
        "NEEDS_CLARIFICATION",
        "NO_DOCUMENT",
        "RESOLVED",
        "CONFLICTED",
    ]
    message: str
    routing: CorrectionRoutingDetail
    resolution: CorrectionResolutionDetail | None
    capability_boundary: CorrectionCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class CorrectionEvalAggregateDetail(CorrectionApiModel):
    """Committed correction evaluation metrics."""

    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    adversarial_case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=0)
    status_accuracy: float = Field(ge=0, le=1)
    old_value_accuracy: float = Field(ge=0, le=1)
    effective_value_accuracy: float = Field(ge=0, le=1)
    adjustment_accuracy: float = Field(ge=0, le=1)
    evidence_accuracy: float = Field(ge=0, le=1)
    available_scope_accuracy: float = Field(ge=0, le=1)
    future_scope_accuracy: float = Field(ge=0, le=1)
    relation_type_accuracy: float = Field(ge=0, le=1)
    version_status_accuracy: float = Field(ge=0, le=1)
    conflict_detection_accuracy: float = Field(ge=0, le=1)
    unchanged_preservation_accuracy: float = Field(ge=0, le=1)
    no_silent_merge_accuracy: float = Field(ge=0, le=1)
    relation_scope_accuracy: float = Field(ge=0, le=1)
    future_leakage_rate: float = Field(ge=0, le=1)


class CorrectionAcceptedFieldDetail(CorrectionApiModel):
    """One manually audited field accepted by the deterministic router."""

    field_path: str
    field_label: str
    aliases: tuple[str, ...] = Field(min_length=1)
    correction_kind: Literal["CORRECTED", "UNCHANGED"]


class CorrectionEvaluationFoundationDetail(CorrectionApiModel):
    """Verified M19 corpus, config, and Eval identities."""

    status: Literal["CORRECTION_TEMPORAL_FOUNDATION_VALID"]
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str
    config_version: str
    config_fingerprint: str
    dataset_version: str
    dataset_fingerprint: str
    report_version: str
    report_fingerprint: str
    run_id: str
    executed_on: date
    document_count: int = Field(ge=2)
    relation_count: int = Field(ge=1)
    corrected_field_count: int = Field(ge=1)
    unchanged_field_count: int = Field(ge=1)
    accepted_fields: tuple[CorrectionAcceptedFieldDetail, ...] = Field(min_length=1)
    aggregate: CorrectionEvalAggregateDetail
    real_source_chain_evaluated: Literal[True]
    conflict_fixture_evaluated: Literal[True]
    future_leakage_checked: Literal[True]
    no_silent_merge_checked: Literal[True]
    answer_model_enabled: Literal[False]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)
