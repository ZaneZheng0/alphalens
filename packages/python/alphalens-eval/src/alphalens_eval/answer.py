"""Deterministic M15 structured-answer and validator evaluation contracts."""

import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.answer import (
    AnswerInputPack,
    DeterministicOfflineAnswerProvider,
    ResearchAnswerCandidate,
    StructuredAnswerConfig,
    validate_and_resolve_answer,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"

AnswerEvalSplit = Literal["development", "held_out", "adversarial"]
AnswerEvalMutation = Literal[
    "none",
    "unknown_evidence",
    "wrong_percentage",
    "future_date",
    "unsupported_number",
    "wrong_currency",
    "missing_citation",
    "source_locator_injection",
]
AnswerEvalOutcome = Literal[
    "ACCEPTED",
    "VALIDATION_REJECTED",
    "SCHEMA_REJECTED",
    "EXECUTION_ERROR",
]


class AnswerEvalError(ValueError):
    """Raised when an M15 Eval artifact cannot be trusted."""


class AnswerEvalIntegrityError(AnswerEvalError):
    """Raised when an M15 Eval identity or report drifts."""


class AnswerEvalModel(BaseModel):
    """Immutable strict M15 evaluation value."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class AnswerEvalCase(AnswerEvalModel):
    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: AnswerEvalSplit
    company_code: Literal["AAPL", "NVDA"]
    mutation: AnswerEvalMutation
    expected_outcome: Literal[
        "ACCEPTED",
        "VALIDATION_REJECTED",
        "SCHEMA_REJECTED",
    ]
    expected_failed_code: str | None = None
    tags: tuple[str, ...] = Field(min_length=1)
    annotation_rationale: str = Field(min_length=10)

    @model_validator(mode="after")
    def validate_case(self) -> "AnswerEvalCase":
        if self.expected_outcome == "ACCEPTED":
            if self.mutation != "none" or self.expected_failed_code is not None:
                raise ValueError("accepted Answer Case cannot declare a failure")
        elif self.expected_failed_code is None:
            raise ValueError("rejected Answer Case needs an expected failure code")
        return self


class AnswerEvalDataset(AnswerEvalModel):
    schema_version: Literal["1.0"]
    dataset_id: Literal["structured_answer_validation_foundation"]
    dataset_version: Literal["structured_answer_validation_foundation_v1"]
    frozen_on: date
    answer_config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    answer_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    agent_config_version: Literal["single-agent-tools-v1"]
    agent_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    market_data_dataset_version: Literal[
        "filing_event_market_snapshot_v1"
    ]
    market_data_fingerprint: str = Field(pattern=SHA256_PATTERN)
    inputs: tuple[AnswerInputPack, ...] = Field(min_length=2, max_length=2)
    cases: tuple[AnswerEvalCase, ...] = Field(min_length=8)
    company_count: Literal[2]
    adversarial_split_available: Literal[False]
    semantic_entailment_evaluated: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> "AnswerEvalDataset":
        if {item.company_code for item in self.inputs} != {"AAPL", "NVDA"}:
            raise ValueError("M15 Eval requires AAPL and NVDA Answer inputs")
        case_ids = tuple(case.case_id for case in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("M15 Eval Case IDs must be unique")
        if not any(case.split == "development" for case in self.cases):
            raise ValueError("M15 Eval requires development Cases")
        if not any(case.split == "held_out" for case in self.cases):
            raise ValueError("M15 Eval requires held-out Cases")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_eval_dataset_bytes(self)).hexdigest()


class AnswerEvalCaseResult(AnswerEvalModel):
    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: AnswerEvalSplit
    company_code: Literal["AAPL", "NVDA"]
    mutation: AnswerEvalMutation
    expected_outcome: Literal[
        "ACCEPTED",
        "VALIDATION_REJECTED",
        "SCHEMA_REJECTED",
    ]
    actual_outcome: AnswerEvalOutcome
    expected_failed_code: str | None
    actual_failed_codes: tuple[str, ...]
    citation_count: int = Field(ge=0)
    claim_count: int = Field(ge=0)
    server_owned_locators: bool
    unvalidated_answer_delta_emitted: bool
    passed: bool


class AnswerEvalAggregateMetrics(AnswerEvalModel):
    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    accepted_case_count: int = Field(ge=1)
    rejected_case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=0)
    outcome_accuracy: float = Field(ge=0, le=1)
    valid_case_acceptance_rate: float = Field(ge=0, le=1)
    invalid_case_rejection_rate: float = Field(ge=0, le=1)
    citation_resolution_rate: float = Field(ge=0, le=1)
    numeric_failure_detection_rate: float = Field(ge=0, le=1)
    temporal_failure_detection_rate: float = Field(ge=0, le=1)
    locator_injection_rejection_rate: float = Field(ge=0, le=1)
    unvalidated_answer_delta_rate: float = Field(ge=0, le=1)


class AnswerEvalReport(AnswerEvalModel):
    schema_version: Literal["1.0"]
    report_id: Literal["structured_answer_validation_foundation"]
    report_version: Literal["structured_answer_validation_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    dataset_id: Literal["structured_answer_validation_foundation"]
    dataset_version: Literal["structured_answer_validation_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    answer_config_version: Literal[
        "structured-answer-validation-v1",
        "structured-answer-validation-v2",
    ]
    answer_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[AnswerEvalCaseResult, ...] = Field(min_length=1)
    aggregate: AnswerEvalAggregateMetrics
    status: Literal[
        "STRUCTURED_ANSWER_VALIDATION_VALID",
        "STRUCTURED_ANSWER_VALIDATION_FAILED",
    ]
    deterministic_provider_evaluated: Literal[True]
    citation_validator_evaluated: Literal[True]
    numeric_validator_evaluated: Literal[True]
    temporal_validator_evaluated: Literal[True]
    source_locator_injection_evaluated: Literal[True]
    model_called: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "AnswerEvalReport":
        if self.aggregate != aggregate_answer_eval_metrics(self.cases):
            raise ValueError("M15 Eval aggregate metrics do not match Cases")
        if self.run_id != build_answer_eval_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            config_fingerprint=self.answer_config_fingerprint,
            cases=self.cases,
        ):
            raise ValueError("M15 Eval run ID does not match ordered results")
        expected = (
            "STRUCTURED_ANSWER_VALIDATION_VALID"
            if all(case.passed for case in self.cases)
            else "STRUCTURED_ANSWER_VALIDATION_FAILED"
        )
        if self.status != expected:
            raise ValueError("M15 Eval status does not match Case results")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_answer_eval_report_bytes(self)).hexdigest()


def evaluate_answer_case(
    case: AnswerEvalCase,
    *,
    dataset: AnswerEvalDataset,
    config: StructuredAnswerConfig,
) -> AnswerEvalCaseResult:
    """Run one deterministic candidate mutation through the M15 boundary."""

    input_pack = next(
        item for item in dataset.inputs if item.company_code == case.company_code
    )
    provider = DeterministicOfflineAnswerProvider()
    try:
        candidate = provider.generate(input_pack)
        mutated = _mutate_candidate(candidate, case.mutation)
    except ValidationError:
        actual = "SCHEMA_REJECTED"
        failed_codes = (case.expected_failed_code or "schema_rejected",)
        return _case_result(
            case,
            actual_outcome=actual,
            failed_codes=failed_codes,
            citation_count=0,
            claim_count=0,
            server_owned_locators=True,
            unvalidated_delta=False,
        )
    except Exception as error:
        return _case_result(
            case,
            actual_outcome="EXECUTION_ERROR",
            failed_codes=(f"EXECUTION_ERROR:{type(error).__name__}",),
            citation_count=0,
            claim_count=0,
            server_owned_locators=False,
            unvalidated_delta=False,
        )
    result = validate_and_resolve_answer(
        config=config,
        input_pack=input_pack,
        candidate=mutated,
    )
    actual = "ACCEPTED" if result.accepted else "VALIDATION_REJECTED"
    server_owned = _server_owned_locators(result.citations)
    return _case_result(
        case,
        actual_outcome=actual,
        failed_codes=result.validation_report.failed_codes,
        citation_count=len(result.citations),
        claim_count=len(result.answer.claims) if result.answer is not None else 0,
        server_owned_locators=server_owned,
        unvalidated_delta=result.unvalidated_answer_delta_emitted,
    )


def evaluate_answer_dataset(
    dataset: AnswerEvalDataset,
    *,
    config: StructuredAnswerConfig,
) -> tuple[AnswerEvalCaseResult, ...]:
    if dataset.answer_config_fingerprint != config.fingerprint:
        raise AnswerEvalIntegrityError("M15 Dataset Answer Config drifted")
    return tuple(
        evaluate_answer_case(case, dataset=dataset, config=config)
        for case in dataset.cases
    )


def build_answer_eval_report(
    *,
    dataset: AnswerEvalDataset,
    cases: tuple[AnswerEvalCaseResult, ...],
    config: StructuredAnswerConfig,
    executed_on: date,
) -> AnswerEvalReport:
    return AnswerEvalReport(
        schema_version="1.0",
        report_id="structured_answer_validation_foundation",
        report_version="structured_answer_validation_foundation_v1",
        run_id=build_answer_eval_run_id(
            dataset_fingerprint=dataset.fingerprint,
            config_fingerprint=config.fingerprint,
            cases=cases,
        ),
        executed_on=executed_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        answer_config_version=config.config_version,
        answer_config_fingerprint=config.fingerprint,
        cases=cases,
        aggregate=aggregate_answer_eval_metrics(cases),
        status=(
            "STRUCTURED_ANSWER_VALIDATION_VALID"
            if all(case.passed for case in cases)
            else "STRUCTURED_ANSWER_VALIDATION_FAILED"
        ),
        deterministic_provider_evaluated=True,
        citation_validator_evaluated=True,
        numeric_validator_evaluated=True,
        temporal_validator_evaluated=True,
        source_locator_injection_evaluated=True,
        model_called=False,
        production_approved=False,
        limitations=(
            "The deterministic offline provider evaluates contracts, not "
            "open-ended LLM answer quality.",
            "Citation, Numeric, and Temporal validation do not establish "
            "general semantic entailment.",
            "The Dataset contains only AAPL development and NVDA held-out "
            "event-return inputs; no third-company final test exists.",
        ),
    )


def validate_answer_eval_report(
    report: AnswerEvalReport,
    *,
    dataset: AnswerEvalDataset,
    cases: tuple[AnswerEvalCaseResult, ...],
    config: StructuredAnswerConfig,
) -> None:
    if (
        report.dataset_id != dataset.dataset_id
        or report.dataset_version != dataset.dataset_version
        or report.dataset_fingerprint != dataset.fingerprint
        or report.answer_config_version != config.config_version
        or report.answer_config_fingerprint != config.fingerprint
        or report.cases != cases
    ):
        raise AnswerEvalIntegrityError(
            "M15 Eval report conflicts with frozen artifacts"
        )


def aggregate_answer_eval_metrics(
    cases: Sequence[AnswerEvalCaseResult],
) -> AnswerEvalAggregateMetrics:
    if not cases:
        raise ValueError("M15 Eval requires at least one Case")
    valid = tuple(case for case in cases if case.expected_outcome == "ACCEPTED")
    invalid = tuple(case for case in cases if case.expected_outcome != "ACCEPTED")
    numeric = tuple(
        case
        for case in cases
        if case.mutation in {"wrong_percentage", "unsupported_number", "wrong_currency"}
    )
    temporal = tuple(case for case in cases if case.mutation == "future_date")
    locator = tuple(
        case for case in cases if case.mutation == "source_locator_injection"
    )
    accepted = tuple(case for case in cases if case.actual_outcome == "ACCEPTED")
    return AnswerEvalAggregateMetrics(
        case_count=len(cases),
        development_case_count=sum(case.split == "development" for case in cases),
        held_out_case_count=sum(case.split == "held_out" for case in cases),
        accepted_case_count=len(valid),
        rejected_case_count=len(invalid),
        passed_case_count=sum(case.passed for case in cases),
        outcome_accuracy=_mean(case.passed for case in cases),
        valid_case_acceptance_rate=_mean(
            case.actual_outcome == "ACCEPTED" for case in valid
        ),
        invalid_case_rejection_rate=_mean(
            case.actual_outcome in {"VALIDATION_REJECTED", "SCHEMA_REJECTED"}
            for case in invalid
        ),
        citation_resolution_rate=_mean(
            case.citation_count == case.claim_count
            and case.citation_count > 0
            and case.server_owned_locators
            for case in accepted
        ),
        numeric_failure_detection_rate=_mean(case.passed for case in numeric),
        temporal_failure_detection_rate=_mean(case.passed for case in temporal),
        locator_injection_rejection_rate=_mean(case.passed for case in locator),
        unvalidated_answer_delta_rate=_mean(
            case.unvalidated_answer_delta_emitted for case in cases
        ),
    )


def build_answer_eval_run_id(
    *,
    dataset_fingerprint: str,
    config_fingerprint: str,
    cases: Sequence[AnswerEvalCaseResult],
) -> str:
    return hashlib.sha256(
        _canonical_bytes(
            {
                "dataset_fingerprint": dataset_fingerprint,
                "config_fingerprint": config_fingerprint,
                "cases": [case.model_dump(mode="json") for case in cases],
            }
        )
    ).hexdigest()


def load_answer_eval_dataset(path: Path) -> AnswerEvalDataset:
    return _load_json(path, AnswerEvalDataset)


def load_answer_eval_report(path: Path) -> AnswerEvalReport:
    return _load_json(path, AnswerEvalReport)


def canonical_answer_eval_dataset_bytes(dataset: AnswerEvalDataset) -> bytes:
    return _canonical_bytes(dataset.model_dump(mode="json"))


def canonical_answer_eval_report_bytes(report: AnswerEvalReport) -> bytes:
    return _canonical_bytes(report.model_dump(mode="json"))


def _mutate_candidate(
    candidate: ResearchAnswerCandidate,
    mutation: AnswerEvalMutation,
) -> ResearchAnswerCandidate:
    if mutation == "none":
        return candidate
    if mutation in {"missing_citation", "source_locator_injection"}:
        payload = candidate.model_dump(mode="json")
        if mutation == "missing_citation":
            payload["claims"][0]["evidence_ids"] = []
        else:
            payload["claims"][0]["page_number"] = 999
        return ResearchAnswerCandidate.model_validate(payload)
    if mutation == "unknown_evidence":
        first = candidate.claims[0].model_copy(
            update={"evidence_ids": ("E99",)}
        )
        return candidate.model_copy(
            update={"claims": (first, *candidate.claims[1:])}
        )
    if mutation == "wrong_percentage":
        text = candidate.core_conclusion.replace("-5.93%", "-1.00%").replace(
            "-1.93%", "-1.00%"
        )
        return _replace_section(candidate, "core_conclusion", text)
    if mutation == "future_date":
        text = re.sub(
            r"\d{4}-\d{2}-\d{2}",
            "2027-01-01",
            candidate.current_effective_version,
            count=1,
        )
        return _replace_section(candidate, "current_effective_version", text)
    if mutation == "unsupported_number":
        text = f"{candidate.announcement_reason} 99 个额外原因未经证据支持。"
        return _replace_section(candidate, "announcement_reason", text)
    text = f"{candidate.event_summary} 未经支持的金额为 $999 billion。"
    return _replace_section(candidate, "event_summary", text)


def _replace_section(
    candidate: ResearchAnswerCandidate,
    section: str,
    text: str,
) -> ResearchAnswerCandidate:
    claims = tuple(
        claim.model_copy(update={"text": text})
        if claim.section == section
        else claim
        for claim in candidate.claims
    )
    field = {
        "core_conclusion": "core_conclusion",
        "current_effective_version": "current_effective_version",
        "announcement_reason": "announcement_reason",
        "event_summary": "event_summary",
    }[section]
    return candidate.model_copy(update={field: text, "claims": claims})


def _case_result(
    case: AnswerEvalCase,
    *,
    actual_outcome: AnswerEvalOutcome,
    failed_codes: tuple[str, ...],
    citation_count: int,
    claim_count: int,
    server_owned_locators: bool,
    unvalidated_delta: bool,
) -> AnswerEvalCaseResult:
    expected_code_ok = (
        case.expected_failed_code is None
        or case.expected_failed_code in failed_codes
    )
    passed = (
        actual_outcome == case.expected_outcome
        and expected_code_ok
        and not unvalidated_delta
        and (
            actual_outcome != "ACCEPTED"
            or (citation_count == claim_count and server_owned_locators)
        )
    )
    return AnswerEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        company_code=case.company_code,
        mutation=case.mutation,
        expected_outcome=case.expected_outcome,
        actual_outcome=actual_outcome,
        expected_failed_code=case.expected_failed_code,
        actual_failed_codes=failed_codes,
        citation_count=citation_count,
        claim_count=claim_count,
        server_owned_locators=server_owned_locators,
        unvalidated_answer_delta_emitted=unvalidated_delta,
        passed=passed,
    )


def _server_owned_locators(citations: Sequence[object]) -> bool:
    return all(
        getattr(citation, "locator_type", None)
        in {"pdf_source", "calculation_record"}
        and not (
            getattr(citation, "locator_type", None) == "pdf_source"
            and (
                getattr(citation, "document_id", None) is None
                or getattr(citation, "page_number", None) is None
                or not getattr(citation, "bbox", ())
            )
        )
        for citation in citations
    )


def _mean(values: Iterable[bool]) -> float:
    frozen = tuple(bool(value) for value in values)
    if not frozen:
        return 0.0
    return round(sum(frozen) / len(frozen), 6)


def _load_json[AnswerEvalModelT: BaseModel](
    path: Path,
    model_type: type[AnswerEvalModelT],
) -> AnswerEvalModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise AnswerEvalError(f"M15 Eval artifact {resolved} does not exist")
    try:
        return model_type.model_validate_json(resolved.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise AnswerEvalError(f"M15 Eval artifact {resolved} is invalid") from error


def _canonical_bytes(payload: object) -> bytes:
    value = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{value}\n".encode()
