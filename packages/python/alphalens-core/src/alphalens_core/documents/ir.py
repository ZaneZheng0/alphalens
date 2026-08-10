"""Parser-independent contracts for deterministic PDF preflight and DocumentIR."""

import hashlib
import json
import math
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

PARSER_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"
PARSER_VERSION_PATTERN = r"^[0-9]+\.[0-9]+\.[0-9]+$"
BLOCK_ID_PATTERN = r"^block_[a-z0-9][a-z0-9_-]{2,127}_p[0-9]{4}_b[0-9]{4}$"
ARTIFACT_ID_PATTERN = r"^artifact_[a-z0-9][a-z0-9_-]{2,159}$"

CoordinateSystem = Literal["normalized_top_left"]
DocumentParseStatus = Literal[
    "PARSED",
    "PARTIALLY_PARSED",
    "FAILED",
    "QUARANTINED",
]


class ParserConfigError(ValueError):
    """Raised when a committed parser config cannot be trusted."""


class DocumentIRIntegrityError(ValueError):
    """Raised when serialized DocumentIR violates its deterministic contract."""


class DocumentIRModel(BaseModel):
    """Base model for immutable parser-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ParserQualityThresholds(DocumentIRModel):
    """Thresholds that classify deterministic structural parser health."""

    minimum_text_characters_per_page: int = Field(ge=0, le=100_000)
    maximum_low_text_page_ratio: float = Field(ge=0, le=1)
    maximum_invalid_bbox_ratio: float = Field(ge=0, le=1)


class ParserQualityWeights(DocumentIRModel):
    """Committed weights for the non-semantic parse-quality score."""

    page_success: float = Field(ge=0, le=1)
    text_coverage: float = Field(ge=0, le=1)
    bbox_validity: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_weight_sum(self) -> "ParserQualityWeights":
        total = self.page_success + self.text_coverage + self.bbox_validity
        if not math.isclose(total, 1.0, abs_tol=1e-9):
            raise ValueError("parser quality weights must sum to exactly 1.0")
        return self


class PdfParserConfig(DocumentIRModel):
    """Versioned deterministic configuration shared by Worker and API."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=PARSER_ID_PATTERN)
    parser_name: Literal["PyMuPDF"]
    parser_version: str = Field(pattern=PARSER_VERSION_PATTERN)
    extraction_mode: Literal["blocks"]
    sort_reading_order: Literal[True]
    coordinate_system: CoordinateSystem
    coordinate_precision: int = Field(ge=3, le=9)
    quality_thresholds: ParserQualityThresholds
    quality_weights: ParserQualityWeights

    @property
    def fingerprint(self) -> str:
        return build_parser_fingerprint(
            parser_name=self.parser_name,
            parser_version=self.parser_version,
            parser_config_version=self.config_version,
        )


class NormalizedRect(DocumentIRModel):
    """A non-empty rectangle in normalized top-left page coordinates."""

    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_non_empty(self) -> "NormalizedRect":
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("normalized rectangle must have positive width and height")
        return self


class PageQuality(DocumentIRModel):
    """Deterministic page-level extraction observations."""

    extraction_succeeded: bool
    failure_code: str | None = Field(default=None, max_length=120)
    text_character_count: int = Field(ge=0)
    text_block_count: int = Field(ge=0)
    image_block_count: int = Field(ge=0)
    invalid_bbox_count: int = Field(ge=0)
    unsupported_block_count: int = Field(ge=0)
    low_text: bool

    @model_validator(mode="after")
    def validate_failure_code(self) -> "PageQuality":
        if self.extraction_succeeded and self.failure_code is not None:
            raise ValueError("successful page extraction cannot have a failure code")
        if not self.extraction_succeeded and self.failure_code is None:
            raise ValueError("failed page extraction requires a failure code")
        return self


class BlockIR(DocumentIRModel):
    """One parser-normalized text or image block."""

    block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    block_type: Literal["text", "image"]
    text: str | None
    section_path: tuple[str, ...] = ()
    bbox: NormalizedRect
    reading_order: int = Field(ge=0)
    source_block_number: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_block_payload(self) -> "BlockIR":
        if self.block_type == "text" and (self.text is None or not self.text.strip()):
            raise ValueError("text blocks require non-empty normalized text")
        if self.block_type == "image" and self.text is not None:
            raise ValueError("image blocks cannot expose parser-specific text metadata")
        return self


class PageIR(DocumentIRModel):
    """One page in standardized rendered orientation."""

    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    page_label: str | None = Field(default=None, min_length=1, max_length=40)
    width: float = Field(gt=0)
    height: float = Field(gt=0)
    source_rotation: Literal[0, 90, 180, 270]
    blocks: tuple[BlockIR, ...]
    quality: PageQuality

    @model_validator(mode="after")
    def validate_page_identity(self) -> "PageIR":
        if self.page_number != self.page_index + 1:
            raise ValueError("page_number must equal page_index + 1")
        reading_orders = [block.reading_order for block in self.blocks]
        if reading_orders != list(range(len(self.blocks))):
            raise ValueError("block reading_order must be contiguous and zero-based")
        block_ids = [block.block_id for block in self.blocks]
        if len(block_ids) != len(set(block_ids)):
            raise ValueError("block IDs must be unique within a page")
        return self


class ArtifactIR(DocumentIRModel):
    """Stable future artifact contract; M3 emits no artifacts."""

    artifact_id: str = Field(pattern=ARTIFACT_ID_PATTERN)
    artifact_type: Literal["page_image", "image", "table"]
    page_index: int = Field(ge=0)
    source_block_ids: tuple[str, ...] = ()
    content_hash: str = Field(pattern=SHA256_PATTERN)
    media_type: str = Field(min_length=3, max_length=120)
    object_key: str = Field(min_length=1, max_length=1_024)


class DocumentPreflight(DocumentIRModel):
    """Fast, deterministic facts known before downstream parsing stages."""

    page_count: int = Field(ge=1)
    needs_password: Literal[False] = False
    pdf_page_label_rule_count: int = Field(ge=0)
    has_pdf_page_labels: bool

    @model_validator(mode="after")
    def validate_page_label_presence(self) -> "DocumentPreflight":
        if self.has_pdf_page_labels != (self.pdf_page_label_rule_count > 0):
            raise ValueError("page-label presence must match the PDF label-rule count")
        return self


class ParseQualityMetrics(DocumentIRModel):
    """Aggregated structural observations used to derive parse quality."""

    semantic_accuracy_evaluated: Literal[False] = False
    page_success_ratio: float = Field(ge=0, le=1)
    text_coverage_ratio: float = Field(ge=0, le=1)
    bbox_validity_ratio: float = Field(ge=0, le=1)
    failed_page_count: int = Field(ge=0)
    low_text_page_count: int = Field(ge=0)
    total_text_characters: int = Field(ge=0)
    text_block_count: int = Field(ge=0)
    image_block_count: int = Field(ge=0)
    invalid_bbox_count: int = Field(ge=0)
    unsupported_block_count: int = Field(ge=0)


class DocumentIR(DocumentIRModel):
    """Canonical parser-independent representation consumed by later milestones."""

    schema_version: Literal["1.0"]
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_hash: str = Field(pattern=SHA256_PATTERN)
    parser_name: str = Field(pattern=PARSER_ID_PATTERN)
    parser_version: str = Field(pattern=PARSER_VERSION_PATTERN)
    parser_config_version: str = Field(pattern=PARSER_ID_PATTERN)
    parser_fingerprint: str = Field(pattern=SHA256_PATTERN)
    coordinate_system: CoordinateSystem
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    preflight: DocumentPreflight
    pages: tuple[PageIR, ...]
    artifacts: tuple[ArtifactIR, ...] = ()
    parse_quality: float = Field(ge=0, le=1)
    quality_weights: ParserQualityWeights
    quality_metrics: ParseQualityMetrics

    @model_validator(mode="after")
    def validate_document_identity(self) -> "DocumentIR":
        expected_fingerprint = build_parser_fingerprint(
            parser_name=self.parser_name,
            parser_version=self.parser_version,
            parser_config_version=self.parser_config_version,
        )
        if self.parser_fingerprint != expected_fingerprint:
            raise ValueError("parser_fingerprint does not match parser identity")
        if len(self.pages) != self.preflight.page_count:
            raise ValueError("DocumentIR page count does not match preflight")
        if [page.page_index for page in self.pages] != list(
            range(self.preflight.page_count)
        ):
            raise ValueError("DocumentIR pages must be contiguous and zero-based")
        if not math.isclose(
            self.parse_quality,
            _quality_score_from_metrics(self),
            abs_tol=10 ** -(6 + 1),
        ):
            raise ValueError("parse_quality does not match committed quality metrics")
        return self


def load_pdf_parser_config(path: Path) -> PdfParserConfig:
    """Load one server-configured parser file as strict UTF-8 JSON."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise ParserConfigError(f"Parser config {resolved_path} does not exist.")
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ParserConfigError(
            f"Parser config {resolved_path} is not valid UTF-8 JSON."
        ) from error
    try:
        return PdfParserConfig.model_validate(payload)
    except ValidationError as error:
        raise ParserConfigError(
            f"Parser config {resolved_path} does not satisfy schema 1.0."
        ) from error


def build_parser_fingerprint(
    *,
    parser_name: str,
    parser_version: str,
    parser_config_version: str,
) -> str:
    """Hash an unambiguous parser identity used by derived-object keys."""

    identity = (
        f"{parser_name}\n"
        f"{parser_version}\n"
        f"{parser_config_version}\n"
    ).encode()
    return hashlib.sha256(identity).hexdigest()


def build_block_id(
    *,
    document_id: str,
    page_index: int,
    source_block_number: int,
) -> str:
    """Build a stable block ID from server-owned page and parser block identity."""

    if page_index < 0 or source_block_number < 0:
        raise ValueError("page_index and source_block_number must be non-negative")
    return (
        f"block_{document_id}_p{page_index + 1:04d}_b{source_block_number:04d}"
    )


def canonical_document_ir_bytes(document_ir: DocumentIR) -> bytes:
    """Serialize DocumentIR into stable UTF-8 bytes with no runtime timestamp."""

    payload = json.dumps(
        document_ir.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_document_ir_bytes(payload: bytes) -> DocumentIR:
    """Validate UTF-8, schema, and canonical serialization of stored DocumentIR."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DocumentIRIntegrityError("DocumentIR is not valid UTF-8.") from error
    try:
        document_ir = DocumentIR.model_validate_json(decoded)
    except ValidationError as error:
        raise DocumentIRIntegrityError(
            "DocumentIR does not satisfy schema 1.0."
        ) from error
    if canonical_document_ir_bytes(document_ir) != payload:
        raise DocumentIRIntegrityError(
            "DocumentIR bytes are valid JSON but are not canonical."
        )
    return document_ir


def document_ir_sha256(payload: bytes) -> str:
    """Return the byte-level identity of canonical DocumentIR JSON."""

    return hashlib.sha256(payload).hexdigest()


def _quality_score_from_metrics(document_ir: DocumentIR) -> float:
    """Reconstruct the configured score for model-level integrity validation."""

    metrics = document_ir.quality_metrics
    weights = document_ir.quality_weights
    return round(
        weights.page_success * metrics.page_success_ratio
        + weights.text_coverage * metrics.text_coverage_ratio
        + weights.bbox_validity * metrics.bbox_validity_ratio,
        6,
    )
