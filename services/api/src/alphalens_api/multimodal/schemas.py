"""Public contracts for text-first selective multimodal Evidence."""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class MultimodalApiModel(BaseModel):
    """Base model for immutable camel-cased M20 API contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class MultimodalQueryRequest(MultimodalApiModel):
    """One bounded query over the committed Apple chart page."""

    query: str = Field(min_length=3, max_length=1000)
    requested_period: str | None = Field(default=None, min_length=2, max_length=80)
    requested_series_keys: tuple[str, ...] = Field(default=(), max_length=3)
    prediction_requested: bool = False


class MultimodalRectDetail(MultimodalApiModel):
    """One server-owned normalized top-left PDF rectangle."""

    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)


class MultimodalPageSignalDetail(MultimodalApiModel):
    """Deterministic observations used before any provider call."""

    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    text_character_count: int = Field(ge=0)
    extraction_succeeded: bool
    low_text: bool
    scanned_page: bool
    table_structure_complete: bool
    text_evidence_sufficient: bool


class MultimodalRoutingDetail(MultimodalApiModel):
    """Text-first trigger trace and hard visual-call boundary."""

    mode: Literal["TEXT_ONLY", "TARGETED_VISUAL"]
    triggered: bool
    reason_codes: tuple[
        Literal[
            "EXPLICIT_CHART_QUERY",
            "SCANNED_PAGE",
            "LOW_TEXT_QUALITY",
            "INCOMPLETE_TABLE_STRUCTURE",
            "TEXT_EVIDENCE_INSUFFICIENT",
        ],
        ...,
    ]
    target_page_indexes: tuple[int, ...]
    page_signal: MultimodalPageSignalDetail
    visual_call_budget: int = Field(ge=0, le=1)
    visual_call_count: int = Field(ge=0, le=1)
    deterministic: Literal[True]


class MultimodalDocumentDetail(MultimodalApiModel):
    """Source filing identity and immutable PDF links."""

    document_id: str
    company_code: str
    company_name: str
    title: str
    document_type: str
    report_period: str
    published_date: date
    source_hash: str
    document_ir_hash: str
    content_available: bool
    content_url: str
    official_source_url: AnyHttpUrl


class MultimodalArtifactDetail(MultimodalApiModel):
    """One content-addressed page, chart, or table image."""

    artifact_id: str
    artifact_type: Literal["page_image", "table", "chart"]
    title: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...]
    bbox: MultimodalRectDetail
    source_block_ids: tuple[str, ...]
    asset_hash: str
    asset_size_bytes: int = Field(ge=1)
    width_px: int = Field(ge=1)
    height_px: int = Field(ge=1)
    content_available: bool
    content_url: str
    verification_status: Literal["VERIFIED", "FAILED"]


class MultimodalTextEvidenceDetail(MultimodalApiModel):
    """Text Evidence retained before and after visual fallback."""

    evidence_id: str
    document_id: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    block_id: str
    section_path: tuple[str, ...]
    bbox: tuple[MultimodalRectDetail, ...]
    quote: str


class MultimodalTableCellDetail(MultimodalApiModel):
    """One server-owned audited table cell."""

    datum_id: str
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=1)
    series_key: str
    series_label: str
    period_label: str
    value: Decimal
    display_value: str
    unit: str
    source_block_id: str


class MultimodalTableDetail(MultimodalApiModel):
    """Structured table plus non-executable human-readable projections."""

    artifact_id: str
    title: str
    headers: tuple[str, ...]
    row_labels: tuple[str, ...]
    unit: str
    markdown: str
    html: str
    cells: tuple[MultimodalTableCellDetail, ...]
    row_count: int = Field(ge=1)
    column_count: int = Field(ge=2)
    structure_status: Literal["COMPLETE"]


class MultimodalChartPointDetail(MultimodalApiModel):
    period_label: str
    value: Decimal


class MultimodalChartSeriesDetail(MultimodalApiModel):
    series_key: str
    label: str
    legend_style: Literal["solid", "long_dash", "short_dash"]
    points: tuple[MultimodalChartPointDetail, ...]


class MultimodalChartDetail(MultimodalApiModel):
    """Audited chart title, legend, axis, series, and table linkage."""

    artifact_id: str
    title: str
    subtitle: str
    x_axis_label: str
    y_axis_label: str
    unit: str
    series: tuple[MultimodalChartSeriesDetail, ...]
    source_table_artifact_id: str
    nearby_text_evidence_id: str


class MultimodalVisualNumericDetail(MultimodalApiModel):
    """One visual value accepted only after exact table-cell validation."""

    datum_id: str
    series_key: str
    series_label: str
    period_label: str
    value: Decimal
    unit: str
    source_table_artifact_id: str
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=1)


class MultimodalProviderDetail(MultimodalApiModel):
    """Honest provider and model boundary."""

    profile_id: str
    provider_kind: Literal["deterministic_offline_acceptance"]
    provider_version: str
    real_vlm_enabled: Literal[False]
    model_id: Literal["none"]
    model_snapshot: None
    max_calls_per_query: Literal[1]


class MultimodalInspectionDetail(MultimodalApiModel):
    """Provider outcome after server-owned numeric validation."""

    status: Literal["NOT_CALLED", "VERIFIED", "FAILED"]
    provider_called: bool
    model_called: Literal[False]
    artifact_id: str | None
    requested_period: str | None
    requested_series_keys: tuple[str, ...]
    failure_code: str | None
    message: str
    numeric_values: tuple[MultimodalVisualNumericDetail, ...]
    exact_table_cell_validation: Literal[True]


class MultimodalCapabilityBoundaryDetail(MultimodalApiModel):
    """Explicitly disclose M20 capability and non-claims."""

    text_first_selective_multimodal: Literal[True]
    one_target_page_max: Literal[True]
    one_visual_call_max: Literal[True]
    server_owned_artifact_identity: Literal[True]
    exact_table_cell_numeric_validation: Literal[True]
    text_fallback_preserved: Literal[True]
    real_vlm_enabled: Literal[False]
    answer_model_enabled: Literal[False]
    visual_vector_index_enabled: Literal[False]
    arbitrary_visual_qa: Literal[False]
    production_approved: Literal[False]


class MultimodalQueryResponse(MultimodalApiModel):
    """Complete text-first visual Evidence result."""

    schema_version: Literal["1.0"]
    trace_id: str
    status: Literal["TEXT_ONLY", "VERIFIED", "FAILED"]
    message: str
    routing: MultimodalRoutingDetail
    document: MultimodalDocumentDetail
    artifacts: tuple[MultimodalArtifactDetail, ...]
    table: MultimodalTableDetail
    chart: MultimodalChartDetail
    text_evidence: tuple[MultimodalTextEvidenceDetail, ...]
    provider: MultimodalProviderDetail
    inspection: MultimodalInspectionDetail
    capability_boundary: MultimodalCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class MultimodalEvalAggregateDetail(MultimodalApiModel):
    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    adversarial_case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=0)
    trigger_precision: float = Field(ge=0, le=1)
    trigger_recall: float = Field(ge=0, le=1)
    target_page_accuracy: float = Field(ge=0, le=1)
    visual_bbox_accuracy: float = Field(ge=0, le=1)
    numeric_accuracy: float = Field(ge=0, le=1)
    status_accuracy: float = Field(ge=0, le=1)
    failure_abstention_accuracy: float = Field(ge=0, le=1)
    text_fallback_accuracy: float = Field(ge=0, le=1)
    artifact_identity_accuracy: float = Field(ge=0, le=1)
    max_visual_call_compliance: float = Field(ge=0, le=1)


class MultimodalEvaluationFoundationDetail(MultimodalApiModel):
    """Verified M20 ArtifactSet, Config, and Eval identities."""

    status: Literal["MULTIMODAL_EVIDENCE_FOUNDATION_VALID"]
    artifact_set_id: str
    artifact_set_version: str
    artifact_set_fingerprint: str
    config_version: str
    config_fingerprint: str
    renderer_fingerprint: str
    dataset_version: str
    dataset_fingerprint: str
    report_version: str
    report_fingerprint: str
    run_id: str
    executed_on: date
    document_count: Literal[1]
    artifact_count: int = Field(ge=3)
    target_page_indexes: tuple[int, ...]
    aggregate: MultimodalEvalAggregateDetail
    real_source_page_evaluated: Literal[True]
    exact_table_cell_validation_checked: Literal[True]
    text_first_fallback_checked: Literal[True]
    real_vlm_enabled: Literal[False]
    answer_model_enabled: Literal[False]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)
