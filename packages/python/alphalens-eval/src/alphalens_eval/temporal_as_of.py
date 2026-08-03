"""Deterministic evaluation contracts for M13 Temporal / As-Of resolution."""

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.retrieval import (
    ControlledQueryInput,
    ControlledRetrievalConfig,
    QueryResolution,
    route_controlled_query,
)
from alphalens_core.temporal import (
    TemporalAsOfConfig,
    TemporalAsOfNoDocumentError,
    TemporalAsOfResolution,
    TemporalCorpusManifest,
    TemporalDocumentDescriptor,
    TemporalRelationEvidenceLocator,
    resolve_temporal_as_of,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

SHA256_PATTERN = r"^[0-9a-f]{64}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"
DOCUMENT_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{2,127}$"

TemporalEvalStatus = Literal["RESOLVED", "NO_DOCUMENT"]
TemporalEvalSplit = Literal["development", "held_out"]
TemporalEvalMode = Literal[
    "STATE_AS_OF",
    "LATEST_STATE",
    "PROGRESSION_COMPARE",
]
TemporalEvalAsOfSource = Literal[
    "EXPLICIT_AS_OF",
    "PUBLISHED_TO",
    "REFERENCE_DATE",
]
TemporalEvalActualStatus = Literal[
    "RESOLVED",
    "NO_DOCUMENT",
    "ROUTING_STOPPED",
]


class TemporalAsOfEvalError(ValueError):
    """Raised when a committed M13 evaluation artifact is invalid."""


class TemporalAsOfEvalIntegrityError(TemporalAsOfEvalError):
    """Raised when M13 evaluation identities or metrics drift."""


class TemporalEvalModel(BaseModel):
    """Strict immutable M13 evaluation value."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class TemporalEvalRequest(TemporalEvalModel):
    """Deterministic request input used by one evaluation Case."""

    raw_query: str = Field(min_length=3, max_length=1_200)
    explicit_company_code: Literal["AAPL", "NVDA"] | None = None
    document_types: tuple[Literal["10-K", "10-Q"], ...] = ()
    published_from: date | None = None
    published_to: date | None = None
    as_of: date | None = None
    reference_date: date

    @model_validator(mode="after")
    def validate_request(self) -> "TemporalEvalRequest":
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("Temporal Eval document types must be unique")
        if (
            self.published_from is not None
            and self.published_to is not None
            and self.published_from > self.published_to
        ):
            raise ValueError("Temporal Eval published_from cannot be after published_to")
        return self

    def to_query_input(self) -> ControlledQueryInput:
        return ControlledQueryInput(
            raw_query=self.raw_query,
            explicit_company_code=self.explicit_company_code,
            document_types=self.document_types,
            published_from=self.published_from,
            published_to=self.published_to,
            as_of=self.as_of,
            reference_date=self.reference_date,
        )


class TemporalEvalExpectedOutcome(TemporalEvalModel):
    """Expected server-owned result for one temporal Case."""

    status: TemporalEvalStatus
    company_code: Literal["AAPL", "NVDA"]
    route: Literal["temporal_rag"]
    effective_as_of: date
    as_of_source: TemporalEvalAsOfSource
    mode: TemporalEvalMode | None = None
    current_document_id: str | None = Field(
        default=None,
        pattern=DOCUMENT_ID_PATTERN,
    )
    prior_document_id: str | None = Field(
        default=None,
        pattern=DOCUMENT_ID_PATTERN,
    )
    eligible_document_ids: tuple[str, ...] = ()
    retrieval_document_ids: tuple[str, ...] = ()
    excluded_future_document_ids: tuple[str, ...] = ()
    progression_relation_ids: tuple[str, ...] = ()
    relation_evidence_block_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_outcome(self) -> "TemporalEvalExpectedOutcome":
        if self.status == "RESOLVED":
            if self.mode is None or self.current_document_id is None:
                raise ValueError(
                    "resolved Temporal Eval outcomes require mode and current document"
                )
            if not self.retrieval_document_ids:
                raise ValueError(
                    "resolved Temporal Eval outcomes require retrieval documents"
                )
            if len(self.progression_relation_ids) != len(
                self.relation_evidence_block_ids
            ):
                raise ValueError(
                    "Temporal Eval relation IDs and Evidence IDs must align"
                )
        elif any(
            value
            for value in (
                self.mode,
                self.current_document_id,
                self.prior_document_id,
                self.eligible_document_ids,
                self.retrieval_document_ids,
                self.progression_relation_ids,
                self.relation_evidence_block_ids,
            )
        ):
            raise ValueError(
                "no-document Temporal Eval outcomes cannot expose a resolution"
            )
        return self


class TemporalAsOfEvalCase(TemporalEvalModel):
    """One frozen As-Of resolution Case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: TemporalEvalSplit
    request: TemporalEvalRequest
    expected: TemporalEvalExpectedOutcome
    tags: tuple[str, ...] = Field(min_length=1)
    annotation_rationale: str = Field(min_length=10)

    @model_validator(mode="after")
    def validate_case(self) -> "TemporalAsOfEvalCase":
        if self.expected.company_code != self.request.explicit_company_code and (
            self.request.explicit_company_code is not None
        ):
            raise ValueError("Case expected company conflicts with explicit request")
        return self


class TemporalAsOfEvalDataset(TemporalEvalModel):
    """Canonical, deterministic M13 Case Dataset."""

    schema_version: Literal["1.0"]
    dataset_id: Literal["temporal_as_of_resolution_foundation"]
    dataset_version: Literal["temporal_as_of_resolution_foundation_v1"]
    frozen_on: date
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_config_version: Literal["controlled-online-retrieval-v1"]
    controlled_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    temporal_config_version: Literal["temporal-as-of-resolution-v1"]
    temporal_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[TemporalAsOfEvalCase, ...] = Field(min_length=8)
    company_count: Literal[2]
    adversarial_split_available: Literal[False]
    production_approved: Literal[False]
    generalization_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> "TemporalAsOfEvalDataset":
        case_ids = tuple(case.case_id for case in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Temporal Eval Case IDs must be unique")
        if {
            case.expected.company_code for case in self.cases
        } != {"AAPL", "NVDA"}:
            raise ValueError("Temporal Eval must contain both frozen companies")
        if not any(case.split == "development" for case in self.cases):
            raise ValueError("Temporal Eval requires development Cases")
        if not any(case.split == "held_out" for case in self.cases):
            raise ValueError("Temporal Eval requires held-out Cases")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_temporal_as_of_dataset_bytes(self)).hexdigest()


class TemporalAsOfEvalCaseResult(TemporalEvalModel):
    """Recomputed result and auditable checks for one Case."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    split: TemporalEvalSplit
    expected_status: TemporalEvalStatus
    actual_status: TemporalEvalActualStatus
    route: str
    company_code: str | None
    effective_as_of: date | None
    as_of_source: str | None
    mode: str | None
    current_document_id: str | None
    prior_document_id: str | None
    eligible_document_ids: tuple[str, ...]
    retrieval_document_ids: tuple[str, ...]
    excluded_future_document_ids: tuple[str, ...]
    progression_relation_ids: tuple[str, ...]
    relation_evidence_block_ids: tuple[str, ...]
    resolution_fingerprint: str | None
    status_correct: bool
    routing_correct: bool
    current_document_correct: bool | None
    prior_document_correct: bool | None
    eligible_scope_correct: bool | None
    retrieval_scope_correct: bool | None
    future_scope_correct: bool | None
    future_leakage_detected: bool
    progression_path_correct: bool | None
    relation_evidence_correct: bool | None
    relation_evidence_coverage: float = Field(ge=0, le=1)
    boundary_flags_correct: bool | None
    passed: bool


class TemporalAsOfAggregateMetrics(TemporalEvalModel):
    """Aggregate M13 resolution metrics."""

    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    resolved_case_count: int = Field(ge=1)
    no_document_case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=1)
    current_document_accuracy: float = Field(ge=0, le=1)
    prior_document_accuracy: float = Field(ge=0, le=1)
    eligible_scope_accuracy: float = Field(ge=0, le=1)
    retrieval_scope_accuracy: float = Field(ge=0, le=1)
    future_scope_accuracy: float = Field(ge=0, le=1)
    progression_path_accuracy: float = Field(ge=0, le=1)
    relation_evidence_accuracy: float = Field(ge=0, le=1)
    relation_evidence_coverage: float = Field(ge=0, le=1)
    future_leakage_rate: float = Field(ge=0, le=1)
    no_document_handling_accuracy: float = Field(ge=0, le=1)


class TemporalAsOfEvalReport(TemporalEvalModel):
    """Canonical deterministic M13 evaluation report."""

    schema_version: Literal["1.0"]
    report_id: Literal["temporal_as_of_resolution_foundation"]
    report_version: Literal["temporal_as_of_resolution_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    dataset_id: Literal["temporal_as_of_resolution_foundation"]
    dataset_version: Literal["temporal_as_of_resolution_foundation_v1"]
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_config_version: Literal["controlled-online-retrieval-v1"]
    controlled_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    temporal_config_version: Literal["temporal-as-of-resolution-v1"]
    temporal_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    cases: tuple[TemporalAsOfEvalCaseResult, ...] = Field(min_length=1)
    aggregate: TemporalAsOfAggregateMetrics
    status: Literal["TEMPORAL_AS_OF_FOUNDATION_VALID"]
    deterministic_resolution_evaluated: Literal[True]
    future_leakage_checked: Literal[True]
    relation_evidence_checked: Literal[True]
    answer_generation_enabled: Literal[False]
    agent_tools_enabled: Literal[False]
    multimodal_enabled: Literal[False]
    production_approved: Literal[False]
    generalization_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "TemporalAsOfEvalReport":
        if len({case.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("Temporal Eval report Case IDs must be unique")
        expected_run_id = build_temporal_as_of_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            temporal_config_fingerprint=self.temporal_config_fingerprint,
            cases=self.cases,
        )
        if self.run_id != expected_run_id:
            raise ValueError("Temporal Eval run ID conflicts with Case results")
        expected_aggregate = aggregate_temporal_as_of_results(self.cases)
        if self.aggregate != expected_aggregate:
            raise ValueError("Temporal Eval aggregate metrics drifted")
        if self.aggregate.passed_case_count != self.aggregate.case_count:
            raise ValueError("A committed valid Temporal Eval report has failures")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_temporal_as_of_report_bytes(self)).hexdigest()


def evaluate_temporal_as_of_case(
    case: TemporalAsOfEvalCase,
    *,
    controlled_config: ControlledRetrievalConfig,
    temporal_config: TemporalAsOfConfig,
    corpus: TemporalCorpusManifest,
    documents: Mapping[str, TemporalDocumentDescriptor],
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator],
) -> TemporalAsOfEvalCaseResult:
    """Route and resolve one Case without embedding or Elasticsearch."""

    routed = route_controlled_query(
        case.request.to_query_input(),
        config=controlled_config,
    )
    expected = case.expected
    routing_correct = (
        routed.status == "EXECUTE"
        and routed.route == expected.route
        and routed.company_code == expected.company_code
    )
    if not routing_correct:
        return TemporalAsOfEvalCaseResult(
            case_id=case.case_id,
            split=case.split,
            expected_status=expected.status,
            actual_status="ROUTING_STOPPED",
            route=routed.route,
            company_code=routed.company_code,
            effective_as_of=None,
            as_of_source=None,
            mode=None,
            current_document_id=None,
            prior_document_id=None,
            eligible_document_ids=(),
            retrieval_document_ids=(),
            excluded_future_document_ids=(),
            progression_relation_ids=(),
            relation_evidence_block_ids=(),
            resolution_fingerprint=None,
            status_correct=False,
            routing_correct=False,
            current_document_correct=None,
            prior_document_correct=None,
            eligible_scope_correct=None,
            retrieval_scope_correct=None,
            future_scope_correct=None,
            future_leakage_detected=False,
            progression_path_correct=None,
            relation_evidence_correct=None,
            relation_evidence_coverage=0,
            boundary_flags_correct=None,
            passed=False,
        )

    try:
        resolution = resolve_temporal_as_of(
            query=routed,
            corpus=corpus,
            documents=documents,
            relation_evidence=relation_evidence,
            config=temporal_config,
            reference_date=case.request.reference_date,
        )
    except TemporalAsOfNoDocumentError:
        return _no_document_result(case, routed)
    return _resolved_result(case, routed, resolution)


def evaluate_temporal_as_of_dataset(
    dataset: TemporalAsOfEvalDataset,
    *,
    controlled_config: ControlledRetrievalConfig,
    temporal_config: TemporalAsOfConfig,
    corpus: TemporalCorpusManifest,
    documents: Mapping[str, TemporalDocumentDescriptor],
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator],
) -> tuple[TemporalAsOfEvalCaseResult, ...]:
    """Evaluate Cases in their committed order."""

    return tuple(
        evaluate_temporal_as_of_case(
            case,
            controlled_config=controlled_config,
            temporal_config=temporal_config,
            corpus=corpus,
            documents=documents,
            relation_evidence=relation_evidence,
        )
        for case in dataset.cases
    )


def build_temporal_as_of_report(
    *,
    dataset: TemporalAsOfEvalDataset,
    cases: tuple[TemporalAsOfEvalCaseResult, ...],
    executed_on: date,
) -> TemporalAsOfEvalReport:
    """Build the canonical valid report from recomputed Case results."""

    return TemporalAsOfEvalReport(
        schema_version="1.0",
        report_id="temporal_as_of_resolution_foundation",
        report_version="temporal_as_of_resolution_foundation_v1",
        run_id=build_temporal_as_of_run_id(
            dataset_fingerprint=dataset.fingerprint,
            temporal_config_fingerprint=dataset.temporal_config_fingerprint,
            cases=cases,
        ),
        executed_on=executed_on,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        corpus_id=dataset.corpus_id,
        corpus_version=dataset.corpus_version,
        corpus_fingerprint=dataset.corpus_fingerprint,
        controlled_config_version=dataset.controlled_config_version,
        controlled_config_fingerprint=dataset.controlled_config_fingerprint,
        temporal_config_version=dataset.temporal_config_version,
        temporal_config_fingerprint=dataset.temporal_config_fingerprint,
        cases=cases,
        aggregate=aggregate_temporal_as_of_results(cases),
        status="TEMPORAL_AS_OF_FOUNDATION_VALID",
        deterministic_resolution_evaluated=True,
        future_leakage_checked=True,
        relation_evidence_checked=True,
        answer_generation_enabled=False,
        agent_tools_enabled=False,
        multimodal_enabled=False,
        production_approved=False,
        generalization_claimable=False,
        limitations=(
            "This is a deterministic two-company foundation acceptance set, "
            "not a generalization or final-test quality claim.",
            "The evaluator verifies document selection, future exclusion, "
            "PROGRESSES path identity, and relation Evidence coverage.",
            "Correction, supersession, cancellation, conflict resolution, "
            "answer generation, Agent tools, and multimodal inference are "
            "outside this milestone.",
        ),
    )


def aggregate_temporal_as_of_results(
    cases: Sequence[TemporalAsOfEvalCaseResult],
) -> TemporalAsOfAggregateMetrics:
    """Compute deterministic aggregate metrics from Case results."""

    values = tuple(cases)
    if not values:
        raise ValueError("Temporal Eval requires at least one Case")
    resolved = tuple(case for case in values if case.actual_status == "RESOLVED")
    no_document = tuple(
        case for case in values if case.actual_status == "NO_DOCUMENT"
    )
    _require_non_empty(resolved, "resolved")
    _require_non_empty(no_document, "no-document")
    current_checks = _bool_values(resolved, "current_document_correct")
    prior_checks = _bool_values(resolved, "prior_document_correct")
    retrieval_checks = _bool_values(resolved, "retrieval_scope_correct")
    eligible_checks = _bool_values(resolved, "eligible_scope_correct")
    future_checks = _bool_values(resolved, "future_scope_correct")
    path_checks = _bool_values(resolved, "progression_path_correct")
    evidence_checks = _bool_values(resolved, "relation_evidence_correct")
    no_document_checks = tuple(case.status_correct for case in no_document)
    return TemporalAsOfAggregateMetrics(
        case_count=len(values),
        development_case_count=sum(
            case.split == "development" for case in values
        ),
        held_out_case_count=sum(case.split == "held_out" for case in values),
        resolved_case_count=len(resolved),
        no_document_case_count=len(no_document),
        passed_case_count=sum(case.passed for case in values),
        current_document_accuracy=_mean(current_checks),
        prior_document_accuracy=_mean(prior_checks),
        eligible_scope_accuracy=_mean(eligible_checks),
        retrieval_scope_accuracy=_mean(retrieval_checks),
        future_scope_accuracy=_mean(future_checks),
        progression_path_accuracy=_mean(path_checks),
        relation_evidence_accuracy=_mean(evidence_checks),
        relation_evidence_coverage=_mean(
            tuple(case.relation_evidence_coverage for case in resolved)
        ),
        future_leakage_rate=_mean(
            tuple(case.future_leakage_detected for case in resolved)
        ),
        no_document_handling_accuracy=_mean(no_document_checks),
    )


def build_temporal_as_of_run_id(
    *,
    dataset_fingerprint: str,
    temporal_config_fingerprint: str,
    cases: Sequence[TemporalAsOfEvalCaseResult],
) -> str:
    payload = {
        "dataset_fingerprint": dataset_fingerprint,
        "temporal_config_fingerprint": temporal_config_fingerprint,
        "cases": [
            case.model_dump(mode="json")
            for case in cases
        ],
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def load_temporal_as_of_dataset(path: Path) -> TemporalAsOfEvalDataset:
    return _load_canonical_model(
        path,
        TemporalAsOfEvalDataset,
        canonical_temporal_as_of_dataset_bytes,
        "Temporal As-Of Eval Dataset",
    )


def parse_temporal_as_of_dataset_bytes(
    payload: bytes,
) -> TemporalAsOfEvalDataset:
    return _parse_canonical_model(
        payload,
        TemporalAsOfEvalDataset,
        canonical_temporal_as_of_dataset_bytes,
        "Temporal As-Of Eval Dataset",
    )


def canonical_temporal_as_of_dataset_bytes(
    dataset: TemporalAsOfEvalDataset,
) -> bytes:
    return _canonical_pretty_json_bytes(dataset)


def load_temporal_as_of_report(path: Path) -> TemporalAsOfEvalReport:
    return _load_canonical_model(
        path,
        TemporalAsOfEvalReport,
        canonical_temporal_as_of_report_bytes,
        "Temporal As-Of Eval Report",
    )


def parse_temporal_as_of_report_bytes(
    payload: bytes,
) -> TemporalAsOfEvalReport:
    return _parse_canonical_model(
        payload,
        TemporalAsOfEvalReport,
        canonical_temporal_as_of_report_bytes,
        "Temporal As-Of Eval Report",
    )


def canonical_temporal_as_of_report_bytes(
    report: TemporalAsOfEvalReport,
) -> bytes:
    return _canonical_pretty_json_bytes(report)


def validate_temporal_as_of_report(
    report: TemporalAsOfEvalReport,
    *,
    dataset: TemporalAsOfEvalDataset,
    controlled_config: ControlledRetrievalConfig,
    temporal_config: TemporalAsOfConfig,
    cases: tuple[TemporalAsOfEvalCaseResult, ...],
) -> None:
    """Cross-check a committed report against current frozen artifacts."""

    if (
        report.dataset_id != dataset.dataset_id
        or report.dataset_version != dataset.dataset_version
        or report.dataset_fingerprint != dataset.fingerprint
        or report.corpus_id != dataset.corpus_id
        or report.corpus_version != dataset.corpus_version
        or report.corpus_fingerprint != dataset.corpus_fingerprint
        or report.controlled_config_version != controlled_config.config_version
        or report.controlled_config_fingerprint != controlled_config.fingerprint
        or report.temporal_config_version != temporal_config.config_version
        or report.temporal_config_fingerprint != temporal_config.fingerprint
        or report.cases != cases
    ):
        raise TemporalAsOfEvalIntegrityError(
            "Temporal As-Of Eval report conflicts with frozen artifacts."
        )


def _resolved_result(
    case: TemporalAsOfEvalCase,
    routed: QueryResolution,
    resolution: TemporalAsOfResolution,
) -> TemporalAsOfEvalCaseResult:
    expected = case.expected
    actual_relations = tuple(edge.relation_id for edge in resolution.progression_edges)
    actual_evidence = tuple(
        edge.evidence_block_id for edge in resolution.progression_edges
    )
    current_correct = resolution.current_document_id == expected.current_document_id
    prior_correct = resolution.prior_document_id == expected.prior_document_id
    eligible_correct = (
        resolution.eligible_document_ids == expected.eligible_document_ids
    )
    retrieval_correct = (
        resolution.retrieval_document_ids == expected.retrieval_document_ids
    )
    future_correct = (
        resolution.excluded_future_document_ids
        == expected.excluded_future_document_ids
    )
    path_correct = actual_relations == expected.progression_relation_ids
    evidence_correct = actual_evidence == expected.relation_evidence_block_ids
    future_leakage = bool(
        set(resolution.retrieval_document_ids)
        & set(resolution.excluded_future_document_ids)
    )
    evidence_coverage = (
        1.0
        if not actual_relations
        else len(
            {
                edge.evidence_block_id
                for edge in resolution.progression_edges
                if edge.evidence_block_id and edge.evidence_page_number >= 1
            }
        )
        / len(actual_relations)
    )
    boundary_correct = (
        not resolution.correction_resolution_applied
        and not resolution.supersession_resolution_applied
        and not resolution.cancellation_resolution_applied
        and not resolution.conflict_resolution_applied
        and set(resolution.relation_types_applied) <= {"PROGRESSES"}
    )
    passed = all(
        (
            expected.status == "RESOLVED",
            routed.status == "EXECUTE",
            routed.route == expected.route,
            routed.company_code == expected.company_code,
            resolution.effective_as_of == expected.effective_as_of,
            resolution.as_of_source == expected.as_of_source,
            resolution.mode == expected.mode,
            current_correct,
            prior_correct,
            eligible_correct,
            retrieval_correct,
            future_correct,
            not future_leakage,
            path_correct,
            evidence_correct,
            boundary_correct,
            evidence_coverage == 1.0,
        )
    )
    return TemporalAsOfEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        expected_status=expected.status,
        actual_status="RESOLVED",
        route=routed.route,
        company_code=routed.company_code,
        effective_as_of=resolution.effective_as_of,
        as_of_source=resolution.as_of_source,
        mode=resolution.mode,
        current_document_id=resolution.current_document_id,
        prior_document_id=resolution.prior_document_id,
        eligible_document_ids=resolution.eligible_document_ids,
        retrieval_document_ids=resolution.retrieval_document_ids,
        excluded_future_document_ids=resolution.excluded_future_document_ids,
        progression_relation_ids=actual_relations,
        relation_evidence_block_ids=actual_evidence,
        resolution_fingerprint=resolution.fingerprint,
        status_correct=expected.status == "RESOLVED",
        routing_correct=True,
        current_document_correct=current_correct,
        prior_document_correct=prior_correct,
        eligible_scope_correct=eligible_correct,
        retrieval_scope_correct=retrieval_correct,
        future_scope_correct=future_correct,
        future_leakage_detected=future_leakage,
        progression_path_correct=path_correct,
        relation_evidence_correct=evidence_correct,
        relation_evidence_coverage=evidence_coverage,
        boundary_flags_correct=boundary_correct,
        passed=passed,
    )


def _no_document_result(
    case: TemporalAsOfEvalCase,
    routed: QueryResolution,
) -> TemporalAsOfEvalCaseResult:
    expected = case.expected
    effective_as_of = (
        routed.temporal.as_of
        or routed.temporal.published_to
        or case.request.reference_date
    )
    as_of_source = _as_of_source(routed)
    passed = (
        expected.status == "NO_DOCUMENT"
        and routed.route == expected.route
        and routed.company_code == expected.company_code
        and effective_as_of == expected.effective_as_of
        and as_of_source == expected.as_of_source
    )
    return TemporalAsOfEvalCaseResult(
        case_id=case.case_id,
        split=case.split,
        expected_status=expected.status,
        actual_status="NO_DOCUMENT",
        route=routed.route,
        company_code=routed.company_code,
        effective_as_of=effective_as_of,
        as_of_source=as_of_source,
        mode=None,
        current_document_id=None,
        prior_document_id=None,
        eligible_document_ids=(),
        retrieval_document_ids=(),
        excluded_future_document_ids=(),
        progression_relation_ids=(),
        relation_evidence_block_ids=(),
        resolution_fingerprint=None,
        status_correct=expected.status == "NO_DOCUMENT",
        routing_correct=True,
        current_document_correct=None,
        prior_document_correct=None,
        eligible_scope_correct=None,
        retrieval_scope_correct=None,
        future_scope_correct=None,
        future_leakage_detected=False,
        progression_path_correct=None,
        relation_evidence_correct=None,
        relation_evidence_coverage=1.0,
        boundary_flags_correct=None,
        passed=passed,
    )


def _as_of_source(query: QueryResolution) -> str:
    if query.temporal.as_of is not None:
        return "EXPLICIT_AS_OF"
    if query.temporal.published_to is not None:
        return "PUBLISHED_TO"
    return "REFERENCE_DATE"


def _bool_values(
    cases: Sequence[TemporalAsOfEvalCaseResult],
    field: Literal[
        "current_document_correct",
        "prior_document_correct",
        "eligible_scope_correct",
        "retrieval_scope_correct",
        "future_scope_correct",
        "progression_path_correct",
        "relation_evidence_correct",
    ],
) -> tuple[bool, ...]:
    values: list[bool] = []
    for case in cases:
        value = getattr(case, field)
        if value is None:
            raise ValueError(f"Temporal Eval metric {field} is missing")
        values.append(value)
    return tuple(values)


def _mean(values: Sequence[bool | float]) -> float:
    if not values:
        raise ValueError("Cannot average an empty Temporal Eval slice")
    return round(sum(float(value) for value in values) / len(values), 6)


def _require_non_empty(
    values: Sequence[object],
    label: str,
) -> None:
    if not values:
        raise ValueError(f"Temporal Eval requires at least one {label} Case")


def _load_canonical_model[ModelT: BaseModel](
    path: Path,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise TemporalAsOfEvalIntegrityError(f"{label} {resolved} does not exist")
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise TemporalAsOfEvalIntegrityError(
            f"{label} {resolved} cannot be read"
        ) from error
    return _parse_canonical_model(payload, model_type, serializer, label)


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
    label: str,
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise TemporalAsOfEvalIntegrityError(
            f"{label} does not satisfy schema 1.0"
        ) from error
    if serializer(model) != payload:
        raise TemporalAsOfEvalIntegrityError(f"{label} bytes are not canonical")
    return model


def _canonical_pretty_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()
