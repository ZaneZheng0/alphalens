"""Immutable contracts for selective multimodal Evidence."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.documents import NormalizedRect
from alphalens_core.documents.ir import ARTIFACT_ID_PATTERN, BLOCK_ID_PATTERN
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

MULTIMODAL_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,159}$"
VISUAL_EVIDENCE_ID_PATTERN = r"^visual_evidence_[a-z0-9][a-z0-9_-]{2,127}$"

ArtifactType = Literal["page_image", "table", "chart"]
ArtifactVerificationStatus = Literal["VERIFIED", "FAILED"]
MultimodalTriggerReason = Literal[
    "EXPLICIT_CHART_QUERY",
    "SCANNED_PAGE",
    "LOW_TEXT_QUALITY",
    "INCOMPLETE_TABLE_STRUCTURE",
    "TEXT_EVIDENCE_INSUFFICIENT",
]
MultimodalDecisionMode = Literal["TEXT_ONLY", "TARGETED_VISUAL"]
VisualInspectionStatus = Literal["VERIFIED", "FAILED"]


class MultimodalError(ValueError):
    """Base error for M20 configuration and artifact failures."""


class MultimodalIntegrityError(MultimodalError):
    """Raised when a multimodal artifact cannot be trusted."""


class MultimodalConfigError(MultimodalError):
    """Raised when committed selective-multimodal configuration is invalid."""


class MultimodalModel(BaseModel):
    """Base model for strict immutable multimodal values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class VisualRendererConfig(MultimodalModel):
    """Pinned page renderer used only for targeted PDF regions."""

    renderer_name: Literal["PyMuPDF"]
    renderer_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    dpi: int = Field(ge=72, le=300)
    alpha: Literal[False]
    colorspace: Literal["RGB"]
    coordinate_system: Literal["normalized_top_left"]
    coordinate_precision: int = Field(ge=3, le=9)

    @property
    def fingerprint(self) -> str:
        return _fingerprint(self)


class MultimodalTriggerPolicy(MultimodalModel):
    """Text-first routing thresholds and hard call bounds."""

    explicit_chart_terms: tuple[str, ...] = Field(min_length=1)
    low_text_character_threshold: int = Field(ge=0, le=100_000)
    max_target_pages: Literal[1]
    max_visual_calls: Literal[1]

    @model_validator(mode="after")
    def validate_terms(self) -> MultimodalTriggerPolicy:
        normalized = tuple(value.strip().casefold() for value in self.explicit_chart_terms)
        if any(not value for value in normalized):
            raise ValueError("explicit chart terms cannot be empty")
        if len(normalized) != len(set(normalized)):
            raise ValueError("explicit chart terms must be unique")
        return self


class VisualProviderProfile(MultimodalModel):
    """Optional VLM boundary with an offline deterministic acceptance provider."""

    profile_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    provider_kind: Literal["deterministic_offline_acceptance"]
    provider_version: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    real_vlm_enabled: Literal[False]
    model_id: Literal["none"]
    model_snapshot: None = None
    max_calls_per_query: Literal[1]


class NumericValidationPolicy(MultimodalModel):
    """Fail-closed validation policy for visually extracted numbers."""

    exact_table_cell_match: Literal[True]
    require_unit_match: Literal[True]
    require_period_match: Literal[True]
    unverified_numbers_allowed: Literal[False]


class SelectiveMultimodalConfig(MultimodalModel):
    """Committed configuration for the bounded M20 visual path."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    renderer: VisualRendererConfig
    trigger_policy: MultimodalTriggerPolicy
    provider: VisualProviderProfile
    numeric_validation: NumericValidationPolicy
    production_approved: Literal[False]

    @property
    def fingerprint(self) -> str:
        return _fingerprint(self)


class MultimodalDocument(MultimodalModel):
    """One immutable source document accepted by the M20 slice."""

    manifest_file_name: str = Field(min_length=3, max_length=200)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=2, max_length=200)
    title: str = Field(min_length=8, max_length=500)
    document_type: str = Field(min_length=1, max_length=80)
    published_date: date
    report_period: str = Field(min_length=4, max_length=80)
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    document_ir_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_document(self) -> MultimodalDocument:
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("multimodal company_code must be uppercase")
        if not self.manifest_file_name.endswith(".json"):
            raise ValueError("multimodal manifest filename must end in .json")
        return self


class MultimodalPageSignal(MultimodalModel):
    """Deterministic observations used by the text-first trigger policy."""

    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    text_character_count: int = Field(ge=0)
    extraction_succeeded: bool
    low_text: bool
    scanned_page: bool
    table_structure_complete: bool
    text_evidence_sufficient: bool

    @model_validator(mode="after")
    def validate_page_identity(self) -> MultimodalPageSignal:
        if self.page_number != self.page_index + 1:
            raise ValueError("multimodal page number must equal page index + 1")
        if self.scanned_page and self.text_character_count > 0:
            raise ValueError("scanned-page fixture cannot expose parser text characters")
        return self


class MultimodalTriggerDecision(MultimodalModel):
    """Auditable routing decision made before a visual provider is called."""

    mode: MultimodalDecisionMode
    triggered: bool
    reason_codes: tuple[MultimodalTriggerReason, ...]
    target_page_indexes: tuple[int, ...]
    visual_call_budget: int = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_decision(self) -> MultimodalTriggerDecision:
        if self.triggered:
            if self.mode != "TARGETED_VISUAL":
                raise ValueError("triggered multimodal decisions must be targeted visual")
            if not self.reason_codes or len(self.target_page_indexes) != 1:
                raise ValueError("triggered decisions require reasons and one target page")
            if self.visual_call_budget != 1:
                raise ValueError("triggered decisions require one visual call budget")
        elif self.mode != "TEXT_ONLY" or self.reason_codes or self.target_page_indexes:
            raise ValueError("non-triggered decisions must remain text only")
        elif self.visual_call_budget != 0:
            raise ValueError("text-only decisions cannot reserve a visual call")
        return self


class VisualArtifact(MultimodalModel):
    """One content-addressed page, table, or chart image."""

    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    artifact_type: ArtifactType
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    document_ir_sha256: str = Field(pattern=SHA256_PATTERN)
    renderer_fingerprint: str = Field(pattern=SHA256_PATTERN)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    title: str = Field(min_length=3, max_length=500)
    section_path: tuple[str, ...] = Field(min_length=1)
    bbox: NormalizedRect
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    media_type: Literal["image/png"]
    object_key: str = Field(min_length=1, max_length=1024)
    asset_sha256: str = Field(pattern=SHA256_PATTERN)
    asset_size_bytes: int = Field(ge=1)
    width_px: int = Field(ge=1)
    height_px: int = Field(ge=1)
    parse_quality: float = Field(ge=0, le=1)
    verification_status: ArtifactVerificationStatus

    @model_validator(mode="after")
    def validate_artifact(self) -> VisualArtifact:
        if self.page_number != self.page_index + 1:
            raise ValueError("artifact page number must equal page index + 1")
        if len(self.source_block_ids) != len(set(self.source_block_ids)):
            raise ValueError("artifact source Block IDs must be unique")
        if any(not _matches_block(self.document_id, value) for value in self.source_block_ids):
            raise ValueError("artifact source Block does not belong to its document")
        return self


class TableCell(MultimodalModel):
    """One server-owned numeric table cell used to verify chart extraction."""

    datum_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=0)
    series_key: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    series_label: str = Field(min_length=2, max_length=200)
    period_label: str = Field(min_length=2, max_length=80)
    value: Decimal
    display_value: str = Field(min_length=1, max_length=80)
    unit: str = Field(min_length=1, max_length=120)
    source_block_id: str = Field(pattern=BLOCK_ID_PATTERN)


class TableRepresentation(MultimodalModel):
    """Structured table representation plus human-readable renderings."""

    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    title: str = Field(min_length=3, max_length=500)
    headers: tuple[str, ...] = Field(min_length=2)
    row_labels: tuple[str, ...] = Field(min_length=1)
    unit: str = Field(min_length=1, max_length=120)
    markdown: str = Field(min_length=20, max_length=20_000)
    html: str = Field(min_length=20, max_length=30_000)
    cells: tuple[TableCell, ...] = Field(min_length=1)
    row_count: int = Field(ge=1)
    column_count: int = Field(ge=2)
    structure_status: Literal["COMPLETE"]

    @model_validator(mode="after")
    def validate_table(self) -> TableRepresentation:
        if self.column_count != len(self.headers):
            raise ValueError("table column count must match headers")
        if self.row_count != len(self.row_labels):
            raise ValueError("table row count must match row labels")
        expected_cell_count = self.row_count * (self.column_count - 1)
        if len(self.cells) != expected_cell_count:
            raise ValueError("table numeric cell matrix is incomplete")
        coordinates = [(cell.row_index, cell.column_index) for cell in self.cells]
        if len(coordinates) != len(set(coordinates)):
            raise ValueError("table cell coordinates must be unique")
        if any(
            cell.row_index >= self.row_count
            or cell.column_index < 1
            or cell.column_index >= self.column_count
            for cell in self.cells
        ):
            raise ValueError("table cell coordinates are outside the matrix")
        return self


class ChartPoint(MultimodalModel):
    """One audited point in a chart series."""

    period_label: str = Field(min_length=2, max_length=80)
    value: Decimal


class ChartSeries(MultimodalModel):
    """One title/legend-bound chart series."""

    series_key: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    label: str = Field(min_length=2, max_length=200)
    legend_style: Literal["solid", "long_dash", "short_dash"]
    points: tuple[ChartPoint, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_points(self) -> ChartSeries:
        periods = [point.period_label for point in self.points]
        if len(periods) != len(set(periods)):
            raise ValueError("chart periods must be unique within a series")
        return self


class ChartRepresentation(MultimodalModel):
    """Chart title, legend, audited series, and nearby text linkage."""

    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    title: str = Field(min_length=3, max_length=500)
    subtitle: str = Field(min_length=3, max_length=800)
    x_axis_label: str = Field(min_length=2, max_length=120)
    y_axis_label: str = Field(min_length=2, max_length=120)
    unit: str = Field(min_length=1, max_length=120)
    series: tuple[ChartSeries, ...] = Field(min_length=1)
    source_table_artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    nearby_text_evidence_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)

    @model_validator(mode="after")
    def validate_series(self) -> ChartRepresentation:
        keys = [value.series_key for value in self.series]
        labels = [value.label for value in self.series]
        if len(keys) != len(set(keys)) or len(labels) != len(set(labels)):
            raise ValueError("chart series keys and labels must be unique")
        period_shapes = [
            tuple(point.period_label for point in value.points) for value in self.series
        ]
        if any(shape != period_shapes[0] for shape in period_shapes[1:]):
            raise ValueError("chart series must use the same period axis")
        return self


class MultimodalTextEvidence(MultimodalModel):
    """Text Evidence preserved before and after visual fallback."""

    evidence_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    section_path: tuple[str, ...] = Field(min_length=1)
    bbox: tuple[NormalizedRect, ...] = Field(min_length=1)
    quote: str = Field(min_length=8, max_length=5000)

    @model_validator(mode="after")
    def validate_text_evidence(self) -> MultimodalTextEvidence:
        if self.page_number != self.page_index + 1:
            raise ValueError("text Evidence page number must equal page index + 1")
        if not _matches_block(self.document_id, self.block_id):
            raise ValueError("text Evidence Block does not belong to the document")
        return self


class MultimodalArtifactSet(MultimodalModel):
    """Canonical real-source page/table/chart foundation for M20."""

    schema_version: Literal["1.0"]
    artifact_set_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    artifact_set_version: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    frozen_on: date
    document: MultimodalDocument
    config_version: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    renderer_fingerprint: str = Field(pattern=SHA256_PATTERN)
    page_signal: MultimodalPageSignal
    artifacts: tuple[VisualArtifact, ...] = Field(min_length=3)
    table: TableRepresentation
    chart: ChartRepresentation
    text_evidence: tuple[MultimodalTextEvidence, ...] = Field(min_length=1)
    answer_model_enabled: Literal[False]
    real_vlm_enabled: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return _fingerprint(self)

    @model_validator(mode="after")
    def validate_artifact_set(self) -> MultimodalArtifactSet:
        if self.page_signal.page_number != self.page_signal.page_index + 1:
            raise ValueError("artifact-set page identity is invalid")
        if self.renderer_fingerprint == self.config_fingerprint:
            raise ValueError("renderer and full config fingerprints must remain distinct")
        artifact_ids = [artifact.artifact_id for artifact in self.artifacts]
        if len(artifact_ids) != len(set(artifact_ids)):
            raise ValueError("visual Artifact IDs must be unique")
        artifact_by_id = {artifact.artifact_id: artifact for artifact in self.artifacts}
        expected_types = {artifact.artifact_type for artifact in self.artifacts}
        if expected_types != {"page_image", "table", "chart"}:
            raise ValueError("artifact set requires page_image, table, and chart")
        if self.table.artifact_id not in artifact_by_id:
            raise ValueError("table representation references an unknown Artifact")
        if artifact_by_id[self.table.artifact_id].artifact_type != "table":
            raise ValueError("table representation must reference a table Artifact")
        if self.chart.artifact_id not in artifact_by_id:
            raise ValueError("chart representation references an unknown Artifact")
        if artifact_by_id[self.chart.artifact_id].artifact_type != "chart":
            raise ValueError("chart representation must reference a chart Artifact")
        if self.chart.source_table_artifact_id != self.table.artifact_id:
            raise ValueError("chart must be verified against the accepted table Artifact")
        if self.chart.nearby_text_evidence_id not in {
            evidence.evidence_id for evidence in self.text_evidence
        }:
            raise ValueError("chart nearby text references unknown Evidence")
        for artifact in self.artifacts:
            if (
                artifact.document_id != self.document.document_id
                or artifact.source_sha256 != self.document.source_sha256
                or artifact.document_ir_sha256 != self.document.document_ir_sha256
                or artifact.renderer_fingerprint != self.renderer_fingerprint
                or artifact.page_index != self.page_signal.page_index
            ):
                raise ValueError("visual Artifact conflicts with upstream identity")
        return self


class VisualInspectionRequest(MultimodalModel):
    """Provider-neutral bounded request for one targeted chart Artifact."""

    query: str = Field(min_length=3, max_length=1000)
    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    requested_period: str = Field(min_length=2, max_length=80)
    requested_series_keys: tuple[str, ...] = Field(min_length=1)
    prediction_requested: bool


class VisualNumericValue(MultimodalModel):
    """One provider result that must resolve to an exact accepted table cell."""

    datum_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    series_key: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    series_label: str = Field(min_length=2, max_length=200)
    period_label: str = Field(min_length=2, max_length=80)
    value: Decimal
    unit: str = Field(min_length=1, max_length=120)
    source_table_artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=1)


class VisualInspectionResult(MultimodalModel):
    """Normalized optional-provider output before server validation."""

    status: VisualInspectionStatus
    provider_profile_id: str = Field(pattern=MULTIMODAL_ID_PATTERN)
    provider_kind: Literal["deterministic_offline_acceptance"]
    provider_called: Literal[True]
    model_called: Literal[False]
    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    numeric_values: tuple[VisualNumericValue, ...]
    failure_code: str | None = Field(default=None, max_length=160)
    message: str = Field(min_length=8, max_length=1000)

    @model_validator(mode="after")
    def validate_result(self) -> VisualInspectionResult:
        if self.status == "VERIFIED":
            if not self.numeric_values or self.failure_code is not None:
                raise ValueError("verified visual results require values and no failure")
        elif self.numeric_values or self.failure_code is None:
            raise ValueError("failed visual results require no numbers and a failure code")
        return self


def load_multimodal_config(path: Path) -> SelectiveMultimodalConfig:
    """Load strict UTF-8 JSON configuration."""

    payload = _load_json(path, error_type=MultimodalConfigError, label="config")
    try:
        return SelectiveMultimodalConfig.model_validate(payload)
    except ValidationError as error:
        raise MultimodalConfigError(
            "Selective multimodal config does not satisfy schema 1.0."
        ) from error


def load_multimodal_artifact_set(path: Path) -> MultimodalArtifactSet:
    """Load one canonical M20 ArtifactSet from committed JSON."""

    payload = _load_json(path, error_type=MultimodalIntegrityError, label="ArtifactSet")
    try:
        artifact_set = MultimodalArtifactSet.model_validate(payload)
    except ValidationError as error:
        raise MultimodalIntegrityError(
            "Multimodal ArtifactSet does not satisfy schema 1.0."
        ) from error
    expected = canonical_multimodal_artifact_set_bytes(artifact_set)
    actual = path.expanduser().resolve().read_bytes()
    if actual != expected:
        raise MultimodalIntegrityError("Multimodal ArtifactSet JSON is not canonical.")
    return artifact_set


def canonical_multimodal_artifact_set_bytes(
    artifact_set: MultimodalArtifactSet,
) -> bytes:
    """Serialize ArtifactSet into deterministic UTF-8 JSON bytes."""

    return _canonical_bytes(artifact_set)


def multimodal_artifact_set_sha256(artifact_set: MultimodalArtifactSet) -> str:
    """Return the canonical ArtifactSet byte identity."""

    return hashlib.sha256(canonical_multimodal_artifact_set_bytes(artifact_set)).hexdigest()


def build_visual_artifact_id(
    *,
    document_id: str,
    page_index: int,
    artifact_type: ArtifactType,
    ordinal: int,
) -> str:
    """Build a stable Artifact ID from immutable server-owned coordinates."""

    if page_index < 0 or ordinal < 0:
        raise ValueError("page_index and ordinal must be non-negative")
    return f"artifact_{document_id}_p{page_index + 1:04d}_{artifact_type}_{ordinal:02d}"


def validate_visual_numeric_values(
    result: VisualInspectionResult,
    *,
    table: TableRepresentation,
    policy: NumericValidationPolicy,
) -> tuple[VisualNumericValue, ...]:
    """Fail closed unless every provider number matches an accepted table cell."""

    if result.status == "FAILED":
        return ()
    if not policy.exact_table_cell_match:
        raise MultimodalIntegrityError("Exact table-cell validation must remain enabled.")
    cells = {cell.datum_id: cell for cell in table.cells}
    validated: list[VisualNumericValue] = []
    for value in result.numeric_values:
        cell = cells.get(value.datum_id)
        if cell is None:
            raise MultimodalIntegrityError("Visual number references an unknown table cell.")
        if (
            value.source_table_artifact_id != table.artifact_id
            or value.series_key != cell.series_key
            or value.series_label != cell.series_label
            or value.value != cell.value
            or value.row_index != cell.row_index
            or value.column_index != cell.column_index
        ):
            raise MultimodalIntegrityError("Visual number conflicts with its table cell.")
        if policy.require_period_match and value.period_label != cell.period_label:
            raise MultimodalIntegrityError("Visual number period conflicts with its table cell.")
        if policy.require_unit_match and value.unit != cell.unit:
            raise MultimodalIntegrityError("Visual number unit conflicts with its table cell.")
        validated.append(value)
    if len({value.datum_id for value in validated}) != len(validated):
        raise MultimodalIntegrityError("Visual result contains duplicate numeric identities.")
    return tuple(validated)


def _canonical_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _fingerprint(model: BaseModel) -> str:
    return hashlib.sha256(_canonical_bytes(model)).hexdigest()


def _load_json(
    path: Path,
    *,
    error_type: type[MultimodalError],
    label: str,
) -> object:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise error_type(f"Multimodal {label} {resolved} does not exist.")
    try:
        return json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise error_type(f"Multimodal {label} is not valid UTF-8 JSON.") from error


def _matches_block(document_id: str, block_id: str) -> bool:
    return block_id.startswith(f"block_{document_id}_")


def normalized_rect_from_pdf_points(
    *,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    page_width: float,
    page_height: float,
    precision: int,
) -> NormalizedRect:
    """Normalize a trusted rendered-orientation PDF rectangle."""

    if page_width <= 0 or page_height <= 0:
        raise ValueError("page dimensions must be positive")
    values = (x0 / page_width, y0 / page_height, x1 / page_width, y1 / page_height)
    if any(not math.isfinite(value) for value in values):
        raise ValueError("artifact rectangle contains a non-finite value")
    return NormalizedRect(
        x0=round(values[0], precision),
        y0=round(values[1], precision),
        x1=round(values[2], precision),
        y1=round(values[3], precision),
    )
