"""Strict M15 structured-answer, Evidence, Citation, and validation contracts."""

import hashlib
import json
import math
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

ANSWER_CLAIM_ID_PATTERN = r"^claim_[a-z][a-z0-9_]{2,79}$"
ANSWER_CITATION_ID_PATTERN = r"^citation_[0-9a-f]{24}$"
DOCUMENT_EVIDENCE_ID_PATTERN = r"^E[1-9][0-9]*$"
CALCULATION_EVIDENCE_ID_PATTERN = r"^C[1-9][0-9]*$"

AnswerSection = Literal[
    "event_summary",
    "core_conclusion",
    "announcement_reason",
    "event_window_performance",
    "current_effective_version",
    "risks_and_limitations",
]
ANSWER_SECTION_ORDER: tuple[AnswerSection, ...] = (
    "event_summary",
    "core_conclusion",
    "announcement_reason",
    "event_window_performance",
    "current_effective_version",
    "risks_and_limitations",
)
AnswerInputMode = Literal[
    "agent_event_return",
    "text_retrieval",
    "temporal_retrieval",
]
AnswerStatus = Literal["ANSWERABLE", "PARTIAL", "UNANSWERABLE"]


class AnswerContractError(ValueError):
    """Raised when an M15 Config or answer artifact is invalid."""


class AnswerModel(BaseModel):
    """Immutable strict base for M15 shared contracts."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
    )


class AnswerUpstreamIdentity(AnswerModel):
    agent_config_version: Literal["single-agent-tools-v1"]
    agent_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    market_data_dataset_version: Literal[
        "filing_event_market_snapshot_v1",
        "market_daily_sql_foundation_v1",
    ]
    market_data_fingerprint: str = Field(pattern=SHA256_PATTERN)


class AnswerProviderPolicy(AnswerModel):
    provider_id: Literal["deterministic-offline-template-v1"]
    implementation: Literal["deterministic_offline_template_v1"]
    model_called: Literal[False]
    runtime_network_access: Literal[False]
    timeout_seconds: int = Field(ge=1, le=30)


class AnswerSchemaPolicy(AnswerModel):
    required_sections: tuple[AnswerSection, ...] = Field(
        min_length=6,
        max_length=6,
    )
    maximum_claims: int = Field(ge=1, le=20)
    maximum_evidence_per_claim: int = Field(ge=1, le=5)
    maximum_limitations: int = Field(ge=1, le=12)
    allowed_evidence_prefixes: tuple[Literal["E", "C", "V"], ...] = Field(
        min_length=3,
        max_length=3,
    )

    @model_validator(mode="after")
    def validate_schema_policy(self) -> "AnswerSchemaPolicy":
        if self.required_sections != ANSWER_SECTION_ORDER:
            raise ValueError("Answer sections must preserve the fixed order")
        if self.allowed_evidence_prefixes != ("E", "C", "V"):
            raise ValueError("Answer Evidence prefixes must preserve E/C/V order")
        return self


class AnswerValidationPolicy(AnswerModel):
    citation_allowlist_required: Literal[True]
    claim_citation_completeness_required: Literal[True]
    numeric_validation_required: Literal[True]
    temporal_validation_required: Literal[True]
    quote_resolution: Literal["server_owned"]
    percentage_decimal_places: Literal[2]
    percentage_tolerance: float = Field(gt=0, le=0.001)
    fail_closed: Literal[True]


class AnswerStreamingPolicy(AnswerModel):
    emit_unvalidated_answer_delta: Literal[False]
    terminal_answer_event: Literal["answer.completed"]
    atomic_validated_snapshot_only: Literal[True]


class AnswerBoundaries(AnswerModel):
    cloud_model_enabled: Literal[False]
    local_generation_model_enabled: Literal[False]
    provider_generated_source_locator_allowed: Literal[False]
    semantic_entailment_validator_enabled: Literal[False]
    multimodal_evidence_enabled: Literal[False]
    production_approved: Literal[False]


class StructuredAnswerConfig(AnswerModel):
    schema_version: Literal["1.0"]
    config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    purpose: Literal["VALIDATED_STRUCTURED_RESEARCH_ANSWER"]
    upstream: AnswerUpstreamIdentity
    provider: AnswerProviderPolicy
    answer_schema: AnswerSchemaPolicy = Field(alias="schema")
    validation: AnswerValidationPolicy
    streaming: AnswerStreamingPolicy
    boundaries: AnswerBoundaries

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_config_bytes(self)).hexdigest()


class AnswerRect(AnswerModel):
    x0: float = Field(ge=0, le=1)
    y0: float = Field(ge=0, le=1)
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_rect(self) -> "AnswerRect":
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("Answer Citation rectangle must have positive area")
        return self


class AnswerSourceSpan(AnswerModel):
    block_id: str = Field(min_length=3, max_length=240)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)
    bbox: AnswerRect

    @model_validator(mode="after")
    def validate_span(self) -> "AnswerSourceSpan":
        if self.end_char <= self.start_char:
            raise ValueError("Answer Citation source span is empty or reversed")
        if self.page_number != self.page_index + 1:
            raise ValueError("Answer Citation page index and number disagree")
        return self


class DocumentAnswerEvidence(AnswerModel):
    evidence_id: str = Field(pattern=DOCUMENT_EVIDENCE_ID_PATTERN)
    evidence_type: Literal["document_text"] = "document_text"
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: Literal["AAPL", "NVDA"]
    title: str = Field(min_length=3, max_length=300)
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=12_000)
    content_url: str = Field(pattern=r"^/api/v1/documents/.+/content$")
    source_spans: tuple[AnswerSourceSpan, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_document_evidence(self) -> "DocumentAnswerEvidence":
        if not any(
            span.page_number == self.page_number for span in self.source_spans
        ):
            raise ValueError("document Evidence page is absent from source spans")
        block_ids = tuple(span.block_id for span in self.source_spans)
        if len(block_ids) != len(set(block_ids)):
            raise ValueError("document Evidence source Blocks must be unique")
        return self


class CalculationAnswerEvidence(AnswerModel):
    evidence_id: str = Field(pattern=CALCULATION_EVIDENCE_ID_PATTERN)
    evidence_type: Literal["calculation"] = "calculation"
    symbol: Literal["AAPL", "NVDA"]
    benchmark: Literal["SPY", "XLK", "SOXX"]
    method: Literal["close_to_close_after_publication_v1"]
    market_data_dataset_version: Literal[
        "filing_event_market_snapshot_v1",
        "market_daily_sql_foundation_v1",
    ]
    market_data_fingerprint: str = Field(pattern=SHA256_PATTERN)
    publication_date: date
    baseline_date: date
    event_session_date: date
    end_date: date
    window_sessions: int = Field(ge=1, le=20)
    symbol_return: float
    benchmark_return: float
    excess_return: float
    formula: str = Field(min_length=10, max_length=500)
    assumptions: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_calculation_evidence(self) -> "CalculationAnswerEvidence":
        if not all(
            math.isfinite(value)
            for value in (
                self.symbol_return,
                self.benchmark_return,
                self.excess_return,
            )
        ):
            raise ValueError("calculation Evidence contains non-finite returns")
        if self.baseline_date > self.publication_date:
            raise ValueError("calculation baseline cannot follow publication")
        if self.event_session_date <= self.publication_date:
            raise ValueError("event session must follow publication")
        if self.end_date < self.event_session_date:
            raise ValueError("calculation end date precedes event session")
        if not math.isclose(
            self.symbol_return - self.benchmark_return,
            self.excess_return,
            rel_tol=0,
            abs_tol=1e-9,
        ):
            raise ValueError("calculation Evidence excess return does not balance")
        return self


class AnswerInputPack(AnswerModel):
    schema_version: Literal["1.0"]
    input_mode: AnswerInputMode
    query: str = Field(min_length=1, max_length=2_000)
    company_code: Literal["AAPL", "NVDA"]
    as_of: date
    current_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    current_document_published_date: date
    context_fingerprint: str = Field(pattern=SHA256_PATTERN)
    agent_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    document_evidence: tuple[DocumentAnswerEvidence, ...] = Field(min_length=1)
    calculation_evidence: tuple[CalculationAnswerEvidence, ...] = ()
    allowed_evidence_ids: tuple[str, ...] = Field(min_length=1)
    assumptions: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_input_pack(self) -> "AnswerInputPack":
        evidence_ids = tuple(
            item.evidence_id for item in self.document_evidence
        ) + tuple(item.evidence_id for item in self.calculation_evidence)
        if evidence_ids != self.allowed_evidence_ids:
            raise ValueError(
                "AnswerInputPack allowlist must match Evidence order exactly"
            )
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("AnswerInputPack Evidence IDs must be unique")
        if self.current_document_published_date > self.as_of:
            raise ValueError("current Answer document is unavailable at As-Of")
        current = tuple(
            item
            for item in self.document_evidence
            if item.document_id == self.current_document_id
        )
        if not current:
            raise ValueError("AnswerInputPack lacks current-document Evidence")
        if any(item.published_date > self.as_of for item in self.document_evidence):
            raise ValueError("AnswerInputPack contains future document Evidence")
        if self.input_mode == "agent_event_return":
            if len(self.calculation_evidence) != 1:
                raise ValueError("event-return Answer input requires one calculation")
            calculation = self.calculation_evidence[0]
            if (
                calculation.symbol != self.company_code
                or calculation.publication_date
                != self.current_document_published_date
            ):
                raise ValueError(
                    "Answer calculation does not match current Filing identity"
                )
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_input_bytes(self)).hexdigest()


class AnswerClaimCandidate(AnswerModel):
    claim_id: str = Field(pattern=ANSWER_CLAIM_ID_PATTERN)
    section: AnswerSection
    text: str = Field(min_length=1, max_length=2_000)
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=5)

    @model_validator(mode="after")
    def validate_candidate_claim(self) -> "AnswerClaimCandidate":
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("candidate Claim Evidence IDs must be unique")
        return self


class ResearchAnswerCandidate(AnswerModel):
    schema_version: Literal["1.0"]
    provider_id: Literal["deterministic-offline-template-v1"]
    status: AnswerStatus
    event_summary: str = Field(min_length=1, max_length=2_000)
    core_conclusion: str = Field(min_length=1, max_length=2_000)
    announcement_reason: str = Field(min_length=1, max_length=2_000)
    event_window_performance: str = Field(min_length=1, max_length=2_000)
    current_effective_version: str = Field(min_length=1, max_length=2_000)
    risks_and_limitations: tuple[str, ...] = Field(min_length=1, max_length=12)
    claims: tuple[AnswerClaimCandidate, ...] = Field(min_length=1, max_length=20)
    conflicts: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_candidate(self) -> "ResearchAnswerCandidate":
        claim_ids = tuple(claim.claim_id for claim in self.claims)
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("candidate Claim IDs must be unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_candidate_bytes(self)).hexdigest()


class ValidatedAnswerClaim(AnswerModel):
    claim_id: str = Field(pattern=ANSWER_CLAIM_ID_PATTERN)
    section: AnswerSection
    text: str = Field(min_length=1, max_length=2_000)
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=5)
    citation_ids: tuple[str, ...] = Field(min_length=1, max_length=5)
    support_status: Literal["SUPPORTED"]

    @model_validator(mode="after")
    def validate_validated_claim(self) -> "ValidatedAnswerClaim":
        if len(self.evidence_ids) != len(self.citation_ids):
            raise ValueError("validated Claim Evidence and Citation counts differ")
        return self


class ResearchAnswer(AnswerModel):
    schema_version: Literal["1.0"]
    status: Literal["ANSWERABLE"]
    event_summary: str
    core_conclusion: str
    announcement_reason: str
    event_window_performance: str
    current_effective_version: str
    risks_and_limitations: tuple[str, ...]
    claims: tuple[ValidatedAnswerClaim, ...]
    assumptions: tuple[str, ...]
    conflicts: tuple[str, ...]


class ResolvedAnswerCitation(AnswerModel):
    citation_id: str = Field(pattern=ANSWER_CITATION_ID_PATTERN)
    claim_id: str = Field(pattern=ANSWER_CLAIM_ID_PATTERN)
    evidence_id: str
    evidence_type: Literal["document_text", "calculation"]
    locator_type: Literal["pdf_source", "calculation_record"]
    document_id: str | None = None
    block_id: str | None = None
    page_index: int | None = Field(default=None, ge=0)
    page_number: int | None = Field(default=None, ge=1)
    bbox: tuple[AnswerRect, ...] = ()
    quote: str = Field(min_length=1, max_length=12_000)
    content_url: str | None = None
    calculation_method: str | None = None

    @model_validator(mode="after")
    def validate_citation(self) -> "ResolvedAnswerCitation":
        if self.locator_type == "pdf_source":
            if (
                self.evidence_type != "document_text"
                or self.document_id is None
                or self.block_id is None
                or self.page_index is None
                or self.page_number is None
                or not self.bbox
                or self.content_url is None
                or self.calculation_method is not None
            ):
                raise ValueError("PDF Citation locator is incomplete")
        elif (
            self.evidence_type != "calculation"
            or self.document_id is not None
            or self.block_id is not None
            or self.page_index is not None
            or self.page_number is not None
            or self.bbox
            or self.content_url is not None
            or self.calculation_method is None
        ):
            raise ValueError("calculation Citation locator is invalid")
        return self


class AnswerValidationCheck(AnswerModel):
    validator: Literal["schema", "citation", "numeric", "temporal", "resolver"]
    code: str = Field(min_length=3, max_length=120)
    status: Literal["PASS", "FAIL"]
    message: str = Field(min_length=3, max_length=500)
    claim_id: str | None = None
    evidence_id: str | None = None


class AnswerValidationReport(AnswerModel):
    schema_version: Literal["1.0"]
    status: Literal["PASS", "FAIL"]
    config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    input_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_fingerprint: str = Field(pattern=SHA256_PATTERN)
    checks: tuple[AnswerValidationCheck, ...] = Field(min_length=1)
    failed_codes: tuple[str, ...]

    @model_validator(mode="after")
    def validate_report(self) -> "AnswerValidationReport":
        failed = tuple(
            check.code for check in self.checks if check.status == "FAIL"
        )
        if failed != self.failed_codes:
            raise ValueError("Validation Report failed-code ledger drifted")
        if (self.status == "PASS") != (not failed):
            raise ValueError("Validation Report status does not match checks")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_validation_report_bytes(self)).hexdigest()


class AnswerPipelineResult(AnswerModel):
    schema_version: Literal["1.0"]
    accepted: bool
    provider_id: Literal["deterministic-offline-template-v1"]
    model_called: Literal[False]
    runtime_network_access: Literal[False]
    unvalidated_answer_delta_emitted: Literal[False]
    input_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_fingerprint: str = Field(pattern=SHA256_PATTERN)
    validation_report: AnswerValidationReport
    answer: ResearchAnswer | None
    citations: tuple[ResolvedAnswerCitation, ...]

    @model_validator(mode="after")
    def validate_pipeline_result(self) -> "AnswerPipelineResult":
        if self.accepted:
            if (
                self.validation_report.status != "PASS"
                or self.answer is None
                or not self.citations
            ):
                raise ValueError("accepted Answer result is incomplete")
        elif self.answer is not None or self.citations:
            raise ValueError("rejected Answer result cannot expose validated output")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_result_bytes(self)).hexdigest()


def load_structured_answer_config(path: Path) -> StructuredAnswerConfig:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise AnswerContractError(f"Answer Config {resolved} does not exist")
    try:
        return StructuredAnswerConfig.model_validate_json(
            resolved.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise AnswerContractError(f"Answer Config {resolved} is invalid") from error


def canonical_answer_config_bytes(config: StructuredAnswerConfig) -> bytes:
    return _canonical_bytes(config.model_dump(mode="json", by_alias=True))


def canonical_answer_input_bytes(value: AnswerInputPack) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def canonical_answer_candidate_bytes(value: ResearchAnswerCandidate) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def canonical_validation_report_bytes(value: AnswerValidationReport) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def canonical_answer_result_bytes(value: AnswerPipelineResult) -> bytes:
    return _canonical_bytes(value.model_dump(mode="json"))


def _canonical_bytes(payload: object) -> bytes:
    value = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{value}\n".encode()
