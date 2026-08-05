"""Deterministic evaluation contracts for correction-aware Temporal RAG."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from alphalens_core.temporal import (
    CorrectionCorpus,
    CorrectionItem,
    CorrectionResolutionConfig,
    VersionStatus,
    canonical_correction_resolution_bytes,
    resolve_correction_as_of,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"
CorrectionEvalSplit = Literal["development", "held_out", "adversarial"]
CorrectionCorpusVariant = Literal["BASE", "CONFLICT", "DOCUMENT_SUPERSEDES"]


class CorrectionEvalError(ValueError):
    """Raised when a committed correction Eval artifact is invalid."""


class CorrectionEvalIntegrityError(CorrectionEvalError):
    """Raised when correction Eval identities or metrics drift."""


class CorrectionEvalModel(BaseModel):
    """Base class for strict immutable M19 evaluation values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class CorrectionExpectedDocumentStatus(CorrectionEvalModel):
    document_id: str
    version_status: VersionStatus


class CorrectionEvalExpected(CorrectionEvalModel):
    status: Literal["RESOLVED", "NO_DOCUMENT", "CONFLICTED"]
    old_value: Decimal | None
    effective_value: Decimal | None
    adjustment: Decimal | None
    old_evidence_id: str | None
    effective_evidence_id: str | None
    available_document_ids: tuple[str, ...]
    excluded_future_document_ids: tuple[str, ...]
    relation_types_applied: tuple[str, ...]
    document_statuses: tuple[CorrectionExpectedDocumentStatus, ...]
    conflict_value_count: int = Field(ge=0)
    field_level_correction_applied: bool
    document_level_supersession_applied: bool
    unchanged_field_preserved: bool

    @model_validator(mode="after")
    def validate_expected(self) -> CorrectionEvalExpected:
        if self.status == "CONFLICTED" and self.effective_value is not None:
            raise ValueError("Conflicted expected outcome cannot adopt a value")
        if self.status == "NO_DOCUMENT" and self.available_document_ids:
            raise ValueError("No-document expected outcome cannot expose documents")
        return self


class CorrectionEvalCase(CorrectionEvalModel):
    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: CorrectionEvalSplit
    query: str = Field(min_length=8, max_length=1000)
    as_of: date
    field_path: str
    corpus_variant: CorrectionCorpusVariant
    expected: CorrectionEvalExpected
    tags: tuple[str, ...] = Field(min_length=1)
    annotation_rationale: str = Field(min_length=12, max_length=1200)


class CorrectionEvalDataset(CorrectionEvalModel):
    schema_version: Literal["1.0"]
    dataset_id: Literal["correction_temporal_foundation"]
    dataset_version: Literal["correction_temporal_foundation_v1"]
    frozen_on: date
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[CorrectionEvalCase, ...] = Field(min_length=8)
    real_company_count: Literal[1]
    synthetic_adversarial_variants: Literal[True]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> CorrectionEvalDataset:
        case_ids = [value.case_id for value in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Correction Eval Case IDs must be unique")
        splits = {value.split for value in self.cases}
        if splits != {"development", "held_out", "adversarial"}:
            raise ValueError("Correction Eval requires all three declared slices")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_correction_dataset_bytes(self)).hexdigest()


class CorrectionEvalCaseResult(CorrectionEvalModel):
    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: CorrectionEvalSplit
    corpus_variant: CorrectionCorpusVariant
    resolution_fingerprint: str = Field(pattern=SHA256_PATTERN)
    actual_status: str
    actual_old_value: Decimal | None
    actual_effective_value: Decimal | None
    actual_adjustment: Decimal | None
    actual_old_evidence_id: str | None
    actual_effective_evidence_id: str | None
    actual_available_document_ids: tuple[str, ...]
    actual_excluded_future_document_ids: tuple[str, ...]
    actual_relation_types: tuple[str, ...]
    actual_conflict_value_count: int = Field(ge=0)
    status_correct: bool
    old_value_correct: bool
    effective_value_correct: bool
    adjustment_correct: bool
    evidence_correct: bool
    available_scope_correct: bool
    future_scope_correct: bool
    relation_types_correct: bool
    version_statuses_correct: bool
    conflict_detection_correct: bool
    unchanged_preservation_correct: bool
    no_silent_merge_correct: bool
    relation_scope_correct: bool
    future_leakage_detected: bool
    passed: bool


class CorrectionEvalAggregate(CorrectionEvalModel):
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


class CorrectionEvalReport(CorrectionEvalModel):
    schema_version: Literal["1.0"]
    report_id: Literal["correction_temporal_foundation"]
    report_version: Literal["correction_temporal_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    dataset_id: Literal["correction_temporal_foundation"]
    dataset_version: Literal["correction_temporal_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    config_version: str
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[CorrectionEvalCaseResult, ...] = Field(min_length=1)
    aggregate: CorrectionEvalAggregate
    status: Literal["CORRECTION_TEMPORAL_FOUNDATION_VALID"]
    real_source_chain_evaluated: Literal[True]
    conflict_fixture_evaluated: Literal[True]
    future_leakage_checked: Literal[True]
    no_silent_merge_checked: Literal[True]
    answer_model_enabled: Literal[False]
    final_test_claimable: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> CorrectionEvalReport:
        if len({value.case_id for value in self.cases}) != len(self.cases):
            raise ValueError("Correction Eval report Case IDs must be unique")
        if self.aggregate != aggregate_correction_results(self.cases):
            raise ValueError("Correction Eval aggregate metrics drifted")
        expected_run_id = build_correction_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            config_fingerprint=self.config_fingerprint,
            cases=self.cases,
        )
        if self.run_id != expected_run_id:
            raise ValueError("Correction Eval run ID conflicts with Case results")
        if self.aggregate.passed_case_count != self.aggregate.case_count:
            raise ValueError("A committed valid correction report cannot contain failures")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_correction_report_bytes(self)).hexdigest()


def evaluate_correction_case(
    case: CorrectionEvalCase,
    *,
    corpus: CorrectionCorpus,
) -> CorrectionEvalCaseResult:
    resolved_corpus = correction_corpus_variant(corpus, case.corpus_variant)
    resolution = resolve_correction_as_of(
        resolved_corpus,
        as_of=case.as_of,
        field_path=case.field_path,
    )
    expected = case.expected
    actual_statuses = {
        value.document_id: value.version_status
        for value in resolution.document_states
        if value.availability == "AVAILABLE"
    }
    expected_statuses = {
        value.document_id: value.version_status
        for value in expected.document_statuses
    }
    status_correct = resolution.status == expected.status
    old_value_correct = resolution.old_value == expected.old_value
    effective_value_correct = resolution.effective_value == expected.effective_value
    adjustment_correct = resolution.adjustment == expected.adjustment
    evidence_correct = (
        resolution.old_evidence_id == expected.old_evidence_id
        and resolution.effective_evidence_id == expected.effective_evidence_id
    )
    available_scope_correct = (
        resolution.available_document_ids == expected.available_document_ids
    )
    future_scope_correct = (
        resolution.excluded_future_document_ids
        == expected.excluded_future_document_ids
    )
    relation_types_correct = (
        tuple(resolution.relation_types_applied)
        == expected.relation_types_applied
    )
    version_statuses_correct = actual_statuses == expected_statuses
    conflict_detection_correct = (
        len(resolution.conflicts) == expected.conflict_value_count
    )
    unchanged_preservation_correct = (
        bool(resolution.preserved_unchanged_fields)
        == expected.unchanged_field_preserved
    )
    no_silent_merge_correct = resolution.no_silent_merge is True and (
        resolution.status != "CONFLICTED" or resolution.effective_value is None
    )
    relation_scope_correct = (
        resolution.field_level_correction_applied
        == expected.field_level_correction_applied
        and resolution.document_level_supersession_applied
        == expected.document_level_supersession_applied
    )
    future_leakage_detected = bool(
        set(resolution.available_document_ids)
        & set(resolution.excluded_future_document_ids)
    )
    checks = (
        status_correct,
        old_value_correct,
        effective_value_correct,
        adjustment_correct,
        evidence_correct,
        available_scope_correct,
        future_scope_correct,
        relation_types_correct,
        version_statuses_correct,
        conflict_detection_correct,
        unchanged_preservation_correct,
        no_silent_merge_correct,
        relation_scope_correct,
        not future_leakage_detected,
    )
    return CorrectionEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        corpus_variant=case.corpus_variant,
        resolution_fingerprint=hashlib.sha256(
            canonical_correction_resolution_bytes(resolution)
        ).hexdigest(),
        actual_status=resolution.status,
        actual_old_value=resolution.old_value,
        actual_effective_value=resolution.effective_value,
        actual_adjustment=resolution.adjustment,
        actual_old_evidence_id=resolution.old_evidence_id,
        actual_effective_evidence_id=resolution.effective_evidence_id,
        actual_available_document_ids=resolution.available_document_ids,
        actual_excluded_future_document_ids=(
            resolution.excluded_future_document_ids
        ),
        actual_relation_types=tuple(resolution.relation_types_applied),
        actual_conflict_value_count=len(resolution.conflicts),
        status_correct=status_correct,
        old_value_correct=old_value_correct,
        effective_value_correct=effective_value_correct,
        adjustment_correct=adjustment_correct,
        evidence_correct=evidence_correct,
        available_scope_correct=available_scope_correct,
        future_scope_correct=future_scope_correct,
        relation_types_correct=relation_types_correct,
        version_statuses_correct=version_statuses_correct,
        conflict_detection_correct=conflict_detection_correct,
        unchanged_preservation_correct=unchanged_preservation_correct,
        no_silent_merge_correct=no_silent_merge_correct,
        relation_scope_correct=relation_scope_correct,
        future_leakage_detected=future_leakage_detected,
        passed=all(checks),
    )


def evaluate_correction_dataset(
    dataset: CorrectionEvalDataset,
    *,
    corpus: CorrectionCorpus,
    config: CorrectionResolutionConfig,
) -> tuple[CorrectionEvalCaseResult, ...]:
    validate_correction_eval_identity(dataset, corpus=corpus, config=config)
    return tuple(
        evaluate_correction_case(value, corpus=corpus) for value in dataset.cases
    )


def build_correction_report(
    dataset: CorrectionEvalDataset,
    *,
    corpus: CorrectionCorpus,
    config: CorrectionResolutionConfig,
    executed_on: date,
) -> CorrectionEvalReport:
    results = evaluate_correction_dataset(dataset, corpus=corpus, config=config)
    return CorrectionEvalReport(
        schema_version="1.0",
        report_id="correction_temporal_foundation",
        report_version="correction_temporal_foundation_v1",
        run_id=build_correction_run_id(
            dataset_fingerprint=dataset.fingerprint,
            config_fingerprint=config.fingerprint,
            cases=results,
        ),
        executed_on=executed_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        cases=results,
        aggregate=aggregate_correction_results(results),
        status="CORRECTION_TEMPORAL_FOUNDATION_VALID",
        real_source_chain_evaluated=True,
        conflict_fixture_evaluated=True,
        future_leakage_checked=True,
        no_silent_merge_checked=True,
        answer_model_enabled=False,
        final_test_claimable=False,
        production_approved=False,
        limitations=(
            "One real TransUnion chain is a contract acceptance set, not a final test.",
            "Conflict and document-level replacement variants are deterministic "
            "adversarial fixtures.",
            "No answer model or automatic arbitrary-table extraction is evaluated.",
        ),
    )


def aggregate_correction_results(
    values: tuple[CorrectionEvalCaseResult, ...],
) -> CorrectionEvalAggregate:
    count = len(values)
    if count == 0:
        raise CorrectionEvalIntegrityError("Correction Eval requires Case results")

    def rate(attribute: str) -> float:
        return round(
            sum(bool(getattr(value, attribute)) for value in values) / count,
            6,
        )

    return CorrectionEvalAggregate(
        case_count=count,
        development_case_count=sum(value.split == "development" for value in values),
        held_out_case_count=sum(value.split == "held_out" for value in values),
        adversarial_case_count=sum(value.split == "adversarial" for value in values),
        passed_case_count=sum(value.passed for value in values),
        status_accuracy=rate("status_correct"),
        old_value_accuracy=rate("old_value_correct"),
        effective_value_accuracy=rate("effective_value_correct"),
        adjustment_accuracy=rate("adjustment_correct"),
        evidence_accuracy=rate("evidence_correct"),
        available_scope_accuracy=rate("available_scope_correct"),
        future_scope_accuracy=rate("future_scope_correct"),
        relation_type_accuracy=rate("relation_types_correct"),
        version_status_accuracy=rate("version_statuses_correct"),
        conflict_detection_accuracy=rate("conflict_detection_correct"),
        unchanged_preservation_accuracy=rate("unchanged_preservation_correct"),
        no_silent_merge_accuracy=rate("no_silent_merge_correct"),
        relation_scope_accuracy=rate("relation_scope_correct"),
        future_leakage_rate=round(
            sum(value.future_leakage_detected for value in values) / count,
            6,
        ),
    )


def correction_corpus_variant(
    corpus: CorrectionCorpus,
    variant: CorrectionCorpusVariant,
) -> CorrectionCorpus:
    if variant == "BASE":
        return corpus
    payload = corpus.model_dump(mode="json")
    if variant == "DOCUMENT_SUPERSEDES":
        payload["relations"][0]["relation_type"] = "SUPERSEDES"
        payload["relations"][0]["scope"] = "DOCUMENT_LEVEL"
        return CorrectionCorpus.model_validate(payload)
    source = corpus.correction_items[0]
    conflict = CorrectionItem(
        correction_id="correction_tru_goodwill_conflict_eval",
        relation_id=source.relation_id,
        field_path=source.field_path,
        field_label=source.field_label,
        report_period=source.report_period,
        unit=source.unit,
        old_value=source.old_value,
        new_value=Decimal("413.0"),
        adjustment=Decimal("-82.0"),
        effective_at=source.effective_at,
        old_evidence_id=source.old_evidence_id,
        new_evidence_id=source.new_evidence_id,
        rationale="Adversarial equally effective conflicting value for no-merge Eval.",
    )
    payload["correction_items"].append(conflict.model_dump(mode="json"))
    return CorrectionCorpus.model_validate(payload)


def validate_correction_eval_identity(
    dataset: CorrectionEvalDataset,
    *,
    corpus: CorrectionCorpus,
    config: CorrectionResolutionConfig,
) -> None:
    if (
        dataset.corpus_id != corpus.corpus_id
        or dataset.corpus_version != corpus.corpus_version
        or dataset.corpus_fingerprint != corpus.fingerprint
        or dataset.config_version != config.config_version
        or dataset.config_fingerprint != config.fingerprint
        or config.corpus_fingerprint != corpus.fingerprint
    ):
        raise CorrectionEvalIntegrityError(
            "Correction Eval Dataset, Config, and Corpus identities conflict"
        )


def build_correction_run_id(
    *,
    dataset_fingerprint: str,
    config_fingerprint: str,
    cases: tuple[CorrectionEvalCaseResult, ...],
) -> str:
    payload = json.dumps(
        {
            "dataset_fingerprint": dataset_fingerprint,
            "config_fingerprint": config_fingerprint,
            "cases": [value.model_dump(mode="json") for value in cases],
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def canonical_correction_dataset_bytes(dataset: CorrectionEvalDataset) -> bytes:
    return _canonical_bytes(dataset)


def canonical_correction_report_bytes(report: CorrectionEvalReport) -> bytes:
    return _canonical_bytes(report)


def load_correction_eval_dataset(path: Path) -> CorrectionEvalDataset:
    return _load(path, CorrectionEvalDataset, "Correction Eval Dataset")


def load_correction_eval_report(path: Path) -> CorrectionEvalReport:
    return _load(path, CorrectionEvalReport, "Correction Eval Report")


def validate_correction_eval_report(
    report: CorrectionEvalReport,
    *,
    dataset: CorrectionEvalDataset,
    corpus: CorrectionCorpus,
    config: CorrectionResolutionConfig,
) -> None:
    validate_correction_eval_identity(dataset, corpus=corpus, config=config)
    expected = build_correction_report(
        dataset,
        corpus=corpus,
        config=config,
        executed_on=report.executed_on,
    )
    if report != expected:
        raise CorrectionEvalIntegrityError(
            "Committed correction Eval Report does not reproduce"
        )


def _canonical_bytes(value: BaseModel) -> bytes:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _load[CorrectionEvalModelT: CorrectionEvalModel](
    path: Path,
    model_type: type[CorrectionEvalModelT],
    label: str,
) -> CorrectionEvalModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise CorrectionEvalError(f"{label} {resolved} does not exist")
    payload = resolved.read_bytes()
    try:
        value = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise CorrectionEvalIntegrityError(f"{label} is invalid") from error
    if _canonical_bytes(value) != payload:
        raise CorrectionEvalIntegrityError(f"{label} is not canonical")
    return value
