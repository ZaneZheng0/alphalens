"""Deterministic evaluation for text-first selective multimodal Evidence."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from alphalens_core.documents import NormalizedRect
from alphalens_core.multimodal import (
    DeterministicOfflineVisualProvider,
    MultimodalArtifactSet,
    MultimodalIntegrityError,
    MultimodalPageSignal,
    MultimodalTriggerReason,
    SelectiveMultimodalConfig,
    VisualInspectionRequest,
    VisualInspectionResult,
    VisualNumericValue,
    decide_multimodal_trigger,
    validate_visual_numeric_values,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"
MultimodalEvalSplit = Literal["development", "held_out", "adversarial"]
MultimodalEvalStatus = Literal["TEXT_ONLY", "VERIFIED", "FAILED", "REJECTED"]
MultimodalProviderVariant = Literal["NORMAL", "TAMPER_NUMERIC_VALUE"]


class MultimodalEvalError(ValueError):
    """Raised when a committed M20 Eval artifact is invalid."""


class MultimodalEvalIntegrityError(MultimodalEvalError):
    """Raised when M20 identities or metrics drift."""


class MultimodalEvalModel(BaseModel):
    """Base model for strict immutable M20 Eval values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class MultimodalEvalNumericValue(MultimodalEvalModel):
    """One exact table-cell value expected from the visual path."""

    datum_id: str
    series_key: str
    series_label: str
    period_label: str
    value: Decimal
    unit: str
    source_table_artifact_id: str
    row_index: int = Field(ge=0)
    column_index: int = Field(ge=1)


class MultimodalEvalExpected(MultimodalEvalModel):
    """Audited expected routing, artifact, and numeric outcome."""

    triggered: bool
    reason_codes: tuple[MultimodalTriggerReason, ...]
    target_page_indexes: tuple[int, ...]
    status: MultimodalEvalStatus
    failure_code: str | None
    numeric_values: tuple[MultimodalEvalNumericValue, ...]
    artifact_id: str | None
    artifact_bbox: NormalizedRect | None
    text_evidence_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_expected(self) -> MultimodalEvalExpected:
        if self.triggered:
            if len(self.target_page_indexes) != 1:
                raise ValueError("Triggered M20 Eval outcomes require one target page")
            if self.artifact_id is None or self.artifact_bbox is None:
                raise ValueError("Triggered M20 Eval outcomes require chart identity")
        elif self.reason_codes or self.target_page_indexes:
            raise ValueError("Text-only M20 Eval outcomes cannot expose visual routing")
        if self.status == "VERIFIED":
            if not self.numeric_values or self.failure_code is not None:
                raise ValueError("Verified M20 Eval outcomes require accepted numbers")
        elif self.numeric_values:
            raise ValueError("Non-verified M20 Eval outcomes cannot expose numbers")
        if self.status in {"FAILED", "REJECTED"} and self.failure_code is None:
            raise ValueError("Failed M20 Eval outcomes require a failure code")
        if self.status == "TEXT_ONLY" and (self.triggered or self.failure_code is not None):
            raise ValueError("Text-only M20 Eval outcomes cannot call a provider")
        return self


class MultimodalEvalCase(MultimodalEvalModel):
    """One frozen text-first routing and visual-validation case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: MultimodalEvalSplit
    query: str = Field(min_length=3, max_length=1000)
    page_signal: MultimodalPageSignal
    request: VisualInspectionRequest | None
    provider_variant: MultimodalProviderVariant
    expected: MultimodalEvalExpected
    tags: tuple[str, ...] = Field(min_length=1)
    annotation_rationale: str = Field(min_length=12, max_length=1200)

    @model_validator(mode="after")
    def validate_request_boundary(self) -> MultimodalEvalCase:
        if self.expected.triggered != (self.request is not None):
            raise ValueError("M20 Eval visual request must match expected trigger")
        if self.provider_variant != "NORMAL" and self.request is None:
            raise ValueError("M20 provider variants require a visual request")
        return self


class MultimodalEvalDataset(MultimodalEvalModel):
    """Frozen M20 acceptance Dataset over one real audited filing page."""

    schema_version: Literal["1.0"]
    dataset_id: Literal["multimodal_evidence_foundation"]
    dataset_version: Literal["multimodal_evidence_foundation_v1"]
    frozen_on: date
    artifact_set_id: str
    artifact_set_version: str
    artifact_set_fingerprint: str = Field(pattern=SHA256_PATTERN)
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[MultimodalEvalCase, ...] = Field(min_length=12)
    real_document_count: Literal[1]
    real_vlm_evaluated: Literal[False]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> MultimodalEvalDataset:
        case_ids = [value.case_id for value in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("M20 Eval Case IDs must be unique")
        if {value.split for value in self.cases} != {
            "development",
            "held_out",
            "adversarial",
        }:
            raise ValueError("M20 Eval requires all declared slices")
        expected_reasons = {reason for case in self.cases for reason in case.expected.reason_codes}
        if expected_reasons != {
            "EXPLICIT_CHART_QUERY",
            "SCANNED_PAGE",
            "LOW_TEXT_QUALITY",
            "INCOMPLETE_TABLE_STRUCTURE",
            "TEXT_EVIDENCE_INSUFFICIENT",
        }:
            raise ValueError("M20 Eval must cover every approved trigger reason")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_multimodal_eval_dataset_bytes(self)).hexdigest()


class MultimodalEvalCaseResult(MultimodalEvalModel):
    """Auditable result and per-requirement checks for one M20 Case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: MultimodalEvalSplit
    expected_triggered: bool
    expected_status: MultimodalEvalStatus
    actual_triggered: bool
    actual_reason_codes: tuple[MultimodalTriggerReason, ...]
    actual_target_page_indexes: tuple[int, ...]
    actual_status: MultimodalEvalStatus
    actual_failure_code: str | None
    actual_numeric_values: tuple[MultimodalEvalNumericValue, ...]
    actual_artifact_id: str | None
    actual_artifact_bbox: NormalizedRect | None
    actual_text_evidence_ids: tuple[str, ...]
    visual_call_count: int = Field(ge=0, le=1)
    validation_rejected: bool
    trigger_correct: bool
    target_page_correct: bool
    bbox_correct: bool
    numeric_correct: bool
    status_correct: bool
    failure_abstention_correct: bool
    text_fallback_correct: bool
    artifact_identity_correct: bool
    max_visual_call_compliant: bool
    passed: bool


class MultimodalEvalAggregate(MultimodalEvalModel):
    """Frozen M20 trigger, targeting, validation, and fallback metrics."""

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


class MultimodalEvalReport(MultimodalEvalModel):
    """Canonical M20 acceptance report."""

    schema_version: Literal["1.0"]
    report_id: Literal["multimodal_evidence_foundation"]
    report_version: Literal["multimodal_evidence_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    dataset_id: Literal["multimodal_evidence_foundation"]
    dataset_version: Literal["multimodal_evidence_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    artifact_set_id: str
    artifact_set_version: str
    artifact_set_fingerprint: str = Field(pattern=SHA256_PATTERN)
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[MultimodalEvalCaseResult, ...] = Field(min_length=12)
    aggregate: MultimodalEvalAggregate
    status: Literal["MULTIMODAL_EVIDENCE_FOUNDATION_VALID"]
    real_source_page_evaluated: Literal[True]
    exact_table_cell_validation_checked: Literal[True]
    text_first_fallback_checked: Literal[True]
    real_vlm_enabled: Literal[False]
    answer_model_enabled: Literal[False]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> MultimodalEvalReport:
        if self.aggregate != aggregate_multimodal_results(self.cases):
            raise ValueError("M20 Eval aggregate metrics drifted")
        expected_run_id = build_multimodal_eval_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            artifact_set_fingerprint=self.artifact_set_fingerprint,
            config_fingerprint=self.config_fingerprint,
            cases=self.cases,
        )
        if self.run_id != expected_run_id:
            raise ValueError("M20 Eval run ID conflicts with Case results")
        if self.aggregate.passed_case_count != self.aggregate.case_count:
            raise ValueError("A valid committed M20 report cannot contain failures")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_multimodal_eval_report_bytes(self)).hexdigest()


def evaluate_multimodal_case(
    case: MultimodalEvalCase,
    *,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> MultimodalEvalCaseResult:
    """Evaluate one route and fail closed around every visual number."""

    decision = decide_multimodal_trigger(
        query=case.query,
        page_signal=case.page_signal,
        policy=config.trigger_policy,
    )
    chart_artifact = next(
        value for value in artifact_set.artifacts if value.artifact_type == "chart"
    )
    status: MultimodalEvalStatus = "TEXT_ONLY"
    failure_code: str | None = None
    validated_values: tuple[VisualNumericValue, ...] = ()
    visual_call_count = 0
    validation_rejected = False

    if decision.triggered:
        if case.request is None:
            raise MultimodalEvalIntegrityError(
                f"Triggered M20 Case {case.case_id!r} has no provider request"
            )
        visual_call_count = 1
        provider = DeterministicOfflineVisualProvider(config.provider)
        provider_result = provider.inspect(
            case.request,
            chart=artifact_set.chart,
            table=artifact_set.table,
        )
        provider_result = _apply_provider_variant(provider_result, case.provider_variant)
        try:
            validated_values = validate_visual_numeric_values(
                provider_result,
                table=artifact_set.table,
                policy=config.numeric_validation,
            )
            status = provider_result.status
            failure_code = provider_result.failure_code
        except MultimodalIntegrityError:
            status = "REJECTED"
            failure_code = "VISUAL_NUMERIC_VALIDATION_REJECTED"
            validated_values = ()
            validation_rejected = True

    actual_numeric_values = tuple(_eval_numeric(value) for value in validated_values)
    actual_text_evidence_ids = tuple(value.evidence_id for value in artifact_set.text_evidence)
    actual_artifact_id = chart_artifact.artifact_id if decision.triggered else None
    actual_artifact_bbox = chart_artifact.bbox if decision.triggered else None
    expected = case.expected
    trigger_correct = (
        decision.triggered == expected.triggered and decision.reason_codes == expected.reason_codes
    )
    target_page_correct = decision.target_page_indexes == expected.target_page_indexes
    bbox_correct = actual_artifact_bbox == expected.artifact_bbox
    numeric_correct = actual_numeric_values == expected.numeric_values
    status_correct = status == expected.status and failure_code == expected.failure_code
    failure_abstention_correct = (
        status not in {"FAILED", "REJECTED", "TEXT_ONLY"} or not actual_numeric_values
    )
    text_fallback_correct = actual_text_evidence_ids == expected.text_evidence_ids
    artifact_identity_correct = actual_artifact_id == expected.artifact_id and (
        not decision.triggered
        or (
            chart_artifact.document_id == artifact_set.document.document_id
            and chart_artifact.source_sha256 == artifact_set.document.source_sha256
            and chart_artifact.document_ir_sha256 == artifact_set.document.document_ir_sha256
            and chart_artifact.renderer_fingerprint == artifact_set.renderer_fingerprint
            and chart_artifact.page_index == case.page_signal.page_index
        )
    )
    max_visual_call_compliant = (
        visual_call_count <= config.trigger_policy.max_visual_calls
        and visual_call_count == int(expected.triggered)
    )
    checks = (
        trigger_correct,
        target_page_correct,
        bbox_correct,
        numeric_correct,
        status_correct,
        failure_abstention_correct,
        text_fallback_correct,
        artifact_identity_correct,
        max_visual_call_compliant,
    )
    return MultimodalEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        expected_triggered=expected.triggered,
        expected_status=expected.status,
        actual_triggered=decision.triggered,
        actual_reason_codes=decision.reason_codes,
        actual_target_page_indexes=decision.target_page_indexes,
        actual_status=status,
        actual_failure_code=failure_code,
        actual_numeric_values=actual_numeric_values,
        actual_artifact_id=actual_artifact_id,
        actual_artifact_bbox=actual_artifact_bbox,
        actual_text_evidence_ids=actual_text_evidence_ids,
        visual_call_count=visual_call_count,
        validation_rejected=validation_rejected,
        trigger_correct=trigger_correct,
        target_page_correct=target_page_correct,
        bbox_correct=bbox_correct,
        numeric_correct=numeric_correct,
        status_correct=status_correct,
        failure_abstention_correct=failure_abstention_correct,
        text_fallback_correct=text_fallback_correct,
        artifact_identity_correct=artifact_identity_correct,
        max_visual_call_compliant=max_visual_call_compliant,
        passed=all(checks),
    )


def evaluate_multimodal_dataset(
    dataset: MultimodalEvalDataset,
    *,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> tuple[MultimodalEvalCaseResult, ...]:
    validate_multimodal_eval_identity(
        dataset,
        artifact_set=artifact_set,
        config=config,
    )
    return tuple(
        evaluate_multimodal_case(value, artifact_set=artifact_set, config=config)
        for value in dataset.cases
    )


def build_multimodal_eval_report(
    dataset: MultimodalEvalDataset,
    *,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
    executed_on: date,
) -> MultimodalEvalReport:
    results = evaluate_multimodal_dataset(
        dataset,
        artifact_set=artifact_set,
        config=config,
    )
    return MultimodalEvalReport(
        schema_version="1.0",
        report_id="multimodal_evidence_foundation",
        report_version="multimodal_evidence_foundation_v1",
        run_id=build_multimodal_eval_run_id(
            dataset_fingerprint=dataset.fingerprint,
            artifact_set_fingerprint=artifact_set.fingerprint,
            config_fingerprint=config.fingerprint,
            cases=results,
        ),
        executed_on=executed_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        artifact_set_id=artifact_set.artifact_set_id,
        artifact_set_version=artifact_set.artifact_set_version,
        artifact_set_fingerprint=artifact_set.fingerprint,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        cases=results,
        aggregate=aggregate_multimodal_results(results),
        status="MULTIMODAL_EVIDENCE_FOUNDATION_VALID",
        real_source_page_evaluated=True,
        exact_table_cell_validation_checked=True,
        text_first_fallback_checked=True,
        real_vlm_enabled=False,
        answer_model_enabled=False,
        final_test_claimable=False,
        production_approved=False,
        limitations=(
            "One real Apple filing page is an acceptance fixture, not a final test set.",
            "Scanned and tampered-provider cases are deterministic adversarial variants.",
            "No real VLM or answer model is enabled or evaluated in M20.",
        ),
    )


def aggregate_multimodal_results(
    values: tuple[MultimodalEvalCaseResult, ...],
) -> MultimodalEvalAggregate:
    if not values:
        raise MultimodalEvalIntegrityError("M20 Eval requires Case results")
    true_positive = sum(value.expected_triggered and value.actual_triggered for value in values)
    false_positive = sum(
        not value.expected_triggered and value.actual_triggered for value in values
    )
    false_negative = sum(
        value.expected_triggered and not value.actual_triggered for value in values
    )
    triggered = tuple(value for value in values if value.expected_triggered)
    verified = tuple(value for value in values if value.expected_status == "VERIFIED")
    failures = tuple(value for value in values if value.expected_status in {"FAILED", "REJECTED"})
    return MultimodalEvalAggregate(
        case_count=len(values),
        development_case_count=sum(value.split == "development" for value in values),
        held_out_case_count=sum(value.split == "held_out" for value in values),
        adversarial_case_count=sum(value.split == "adversarial" for value in values),
        passed_case_count=sum(value.passed for value in values),
        trigger_precision=_ratio(true_positive, true_positive + false_positive),
        trigger_recall=_ratio(true_positive, true_positive + false_negative),
        target_page_accuracy=_rate(triggered, "target_page_correct"),
        visual_bbox_accuracy=_rate(triggered, "bbox_correct"),
        numeric_accuracy=_rate(verified, "numeric_correct"),
        status_accuracy=_rate(values, "status_correct"),
        failure_abstention_accuracy=_rate(failures, "failure_abstention_correct"),
        text_fallback_accuracy=_rate(values, "text_fallback_correct"),
        artifact_identity_accuracy=_rate(triggered, "artifact_identity_correct"),
        max_visual_call_compliance=_rate(values, "max_visual_call_compliant"),
    )


def validate_multimodal_eval_identity(
    dataset: MultimodalEvalDataset,
    *,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> None:
    if (
        dataset.artifact_set_id != artifact_set.artifact_set_id
        or dataset.artifact_set_version != artifact_set.artifact_set_version
        or dataset.artifact_set_fingerprint != artifact_set.fingerprint
        or dataset.config_version != config.config_version
        or dataset.config_fingerprint != config.fingerprint
        or artifact_set.config_version != config.config_version
        or artifact_set.config_fingerprint != config.fingerprint
    ):
        raise MultimodalEvalIntegrityError(
            "M20 Dataset, ArtifactSet, and Config identities conflict"
        )


def validate_multimodal_eval_report(
    report: MultimodalEvalReport,
    *,
    dataset: MultimodalEvalDataset,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> None:
    validate_multimodal_eval_identity(
        dataset,
        artifact_set=artifact_set,
        config=config,
    )
    expected = build_multimodal_eval_report(
        dataset,
        artifact_set=artifact_set,
        config=config,
        executed_on=report.executed_on,
    )
    if report != expected:
        raise MultimodalEvalIntegrityError(
            "Committed M20 Eval report does not reproduce from frozen inputs"
        )


def build_multimodal_eval_run_id(
    *,
    dataset_fingerprint: str,
    artifact_set_fingerprint: str,
    config_fingerprint: str,
    cases: tuple[MultimodalEvalCaseResult, ...],
) -> str:
    payload = json.dumps(
        {
            "dataset_fingerprint": dataset_fingerprint,
            "artifact_set_fingerprint": artifact_set_fingerprint,
            "config_fingerprint": config_fingerprint,
            "cases": [value.model_dump(mode="json") for value in cases],
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def load_multimodal_eval_dataset(path: Path) -> MultimodalEvalDataset:
    payload = _load_json(path, label="Dataset")
    try:
        dataset = MultimodalEvalDataset.model_validate(payload)
    except ValidationError as error:
        raise MultimodalEvalError("M20 Eval Dataset does not satisfy schema 1.0") from error
    if path.expanduser().resolve().read_bytes() != canonical_multimodal_eval_dataset_bytes(dataset):
        raise MultimodalEvalIntegrityError("M20 Eval Dataset JSON is not canonical")
    return dataset


def load_multimodal_eval_report(path: Path) -> MultimodalEvalReport:
    payload = _load_json(path, label="Report")
    try:
        report = MultimodalEvalReport.model_validate(payload)
    except ValidationError as error:
        raise MultimodalEvalError("M20 Eval Report does not satisfy schema 1.0") from error
    if path.expanduser().resolve().read_bytes() != canonical_multimodal_eval_report_bytes(report):
        raise MultimodalEvalIntegrityError("M20 Eval Report JSON is not canonical")
    return report


def canonical_multimodal_eval_dataset_bytes(
    dataset: MultimodalEvalDataset,
) -> bytes:
    return _canonical_bytes(dataset)


def canonical_multimodal_eval_report_bytes(report: MultimodalEvalReport) -> bytes:
    return _canonical_bytes(report)


def _apply_provider_variant(
    result: VisualInspectionResult,
    variant: MultimodalProviderVariant,
) -> VisualInspectionResult:
    if variant == "NORMAL":
        return result
    if result.status != "VERIFIED" or not result.numeric_values:
        raise MultimodalEvalIntegrityError(
            "Tampered numeric variant requires a verified provider result"
        )
    first = result.numeric_values[0]
    tampered = first.model_copy(update={"value": first.value + Decimal(1)})
    return result.model_copy(update={"numeric_values": (tampered, *result.numeric_values[1:])})


def _eval_numeric(value: VisualNumericValue) -> MultimodalEvalNumericValue:
    return MultimodalEvalNumericValue(**value.model_dump())


def _rate(values: tuple[MultimodalEvalCaseResult, ...], attribute: str) -> float:
    if not values:
        return 1.0
    return round(sum(bool(getattr(value, attribute)) for value in values) / len(values), 6)


def _ratio(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else round(numerator / denominator, 6)


def _canonical_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _load_json(path: Path, *, label: str) -> object:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise MultimodalEvalError(f"M20 Eval {label} {resolved} does not exist")
    try:
        return json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise MultimodalEvalError(f"M20 Eval {label} is not valid UTF-8 JSON") from error
