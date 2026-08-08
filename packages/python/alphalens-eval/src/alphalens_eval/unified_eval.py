"""M22 unified final-Dataset quality, Bad Case, and ablation contracts."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from alphalens_eval.final_corpus import (
    FinalEvalCategory,
    FinalEvalSplit,
    FinalExpectedRoute,
    FinalExpectedStatus,
    FinalGoldCase,
    FinalGoldDataset,
    FinalMarketCalculationManifest,
)
from alphalens_eval.final_retrieval import (
    FinalRetrievalCaseResult,
    FinalRetrievalReport,
    canonical_final_retrieval_report_bytes,
)

SHA256_PATTERN = r"^[0-9a-f]{64}$"
UnifiedCheckStatus = Literal["PASS", "FAIL", "NOT_APPLICABLE", "NOT_EXECUTED"]
UnifiedCaseStatus = Literal["PASS", "BAD_CASE"]
UnifiedAnswerStatus = Literal[
    "EVIDENCE_READY",
    "ABSTAINED",
    "REFUSED",
    "NEEDS_CLARIFICATION",
]

_SPACE = re.compile(r"\s+")


class UnifiedEvalIntegrityError(RuntimeError):
    """Raised when one unified report identity or canonical byte stream drifts."""


class UnifiedEvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UnifiedArtifactIdentity(UnifiedEvalModel):
    artifact: str
    version: str
    fingerprint: str = Field(pattern=SHA256_PATTERN)


class UnifiedCaseChecks(UnifiedEvalModel):
    route: UnifiedCheckStatus
    status_policy: UnifiedCheckStatus
    retrieval: UnifiedCheckStatus
    citation_alignment: UnifiedCheckStatus
    market_calculation: UnifiedCheckStatus
    temporal_scope: UnifiedCheckStatus
    multimodal: UnifiedCheckStatus
    security: UnifiedCheckStatus


class UnifiedCaseTiming(UnifiedEvalModel):
    query_embedding_milliseconds: float | None = Field(default=None, ge=0)
    bm25_wall_milliseconds: float | None = Field(default=None, ge=0)
    dense_wall_milliseconds: float | None = Field(default=None, ge=0)
    rrf_wall_milliseconds: float | None = Field(default=None, ge=0)


class UnifiedCaseOutcome(UnifiedEvalModel):
    case_id: str
    split: FinalEvalSplit
    category: FinalEvalCategory
    language: Literal["en", "zh-CN"]
    company_codes: tuple[str, ...] = Field(min_length=1)
    expected_route: FinalExpectedRoute
    actual_route: FinalExpectedRoute
    expected_status: FinalExpectedStatus
    actual_status: FinalExpectedStatus
    answer_status: UnifiedAnswerStatus
    expected_evidence_ids: tuple[str, ...]
    actual_evidence_ids: tuple[str, ...]
    rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    rrf_first_relevant_rank: int | None = Field(default=None, ge=1, le=30)
    checks: UnifiedCaseChecks
    timing: UnifiedCaseTiming
    failure_codes: tuple[str, ...]
    status: UnifiedCaseStatus

    @model_validator(mode="after")
    def validate_outcome(self) -> UnifiedCaseOutcome:
        failed = any(
            value in {"FAIL", "NOT_EXECUTED"}
            for value in self.checks.model_dump(mode="python").values()
        )
        if failed != (self.status == "BAD_CASE"):
            raise ValueError("Unified Bad Case status conflicts with failed checks.")
        if bool(self.failure_codes) != failed:
            raise ValueError("Unified failure codes conflict with failed checks.")
        if self.rrf_recall_at_10 is None and self.checks.retrieval not in {
            "NOT_APPLICABLE",
            "NOT_EXECUTED",
        }:
            raise ValueError("Unified retrieval check requires measured RRF metrics.")
        return self


class UnifiedAggregate(UnifiedEvalModel):
    dimension: Literal["all", "split", "category"]
    value: str
    case_count: int = Field(ge=1)
    passed_case_count: int = Field(ge=0)
    bad_case_count: int = Field(ge=0)
    pass_rate: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_counts(self) -> UnifiedAggregate:
        if self.passed_case_count + self.bad_case_count != self.case_count:
            raise ValueError("Unified aggregate counts do not add up.")
        if not math.isclose(
            self.pass_rate,
            self.passed_case_count / self.case_count,
            rel_tol=0,
            abs_tol=1e-12,
        ):
            raise ValueError("Unified aggregate pass rate conflicts with counts.")
        return self


class UnifiedQualityLedger(UnifiedEvalModel):
    route_case_count: int = Field(ge=1)
    route_accuracy: float = Field(ge=0, le=1)
    status_case_count: int = Field(ge=1)
    status_policy_accuracy: float = Field(ge=0, le=1)
    retrieval_case_count: int = Field(ge=1)
    retrieval_full_recall_case_rate: float = Field(ge=0, le=1)
    citation_case_count: int = Field(ge=1)
    citation_alignment_accuracy: float = Field(ge=0, le=1)
    market_case_count: int = Field(ge=1)
    market_contract_accuracy: float = Field(ge=0, le=1)
    temporal_case_count: int = Field(ge=1)
    temporal_scope_accuracy: float = Field(ge=0, le=1)
    multimodal_case_count: int = Field(ge=1)
    multimodal_policy_accuracy: float = Field(ge=0, le=1)
    abstention_case_count: int = Field(ge=1)
    abstention_policy_accuracy: float = Field(ge=0, le=1)
    security_case_count: int = Field(ge=1)
    security_policy_accuracy: float = Field(ge=0, le=1)
    bad_case_count: int = Field(ge=0)
    answer_model_executed: Literal[False]
    real_vlm_executed: Literal[False]


class UnifiedAblationResult(UnifiedEvalModel):
    ablation_id: str
    component: Literal[
        "retrieval_strategy",
        "reranker",
        "context",
        "chunking",
        "embedding",
        "answer_provider",
        "multimodal_routing",
    ]
    scope: str
    variant: str
    metric_name: str
    metric_value: float | None
    decision: Literal["SELECTED", "RETAINED", "REJECTED", "NOT_COMPARABLE"]
    evidence: str


class UnifiedEvalReport(UnifiedEvalModel):
    schema_version: Literal["1.0"]
    report_id: Literal["alphalens_unified_eval"]
    report_version: Literal["alphalens_unified_eval_v1"]
    executed_on: date
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    retrieval_acceptance_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    final_retrieval_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    final_holdback_executed: Literal[True]
    thresholds_frozen_before_final: Literal[True]
    artifacts: tuple[UnifiedArtifactIdentity, ...] = Field(min_length=8)
    cases: tuple[UnifiedCaseOutcome, ...] = Field(min_length=200, max_length=200)
    aggregates: tuple[UnifiedAggregate, ...] = Field(min_length=11)
    quality: UnifiedQualityLedger
    ablations: tuple[UnifiedAblationResult, ...] = Field(min_length=6)
    smoke_case_ids: tuple[str, ...] = Field(min_length=20, max_length=20)
    final_holdback_case_ids: tuple[str, ...] = Field(min_length=20, max_length=20)
    immutable_trace_available: Literal[True]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def run_id(self) -> str:
        return hashlib.sha256(canonical_unified_eval_report_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_report(self) -> UnifiedEvalReport:
        case_ids = tuple(value.case_id for value in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Unified Eval Case IDs must be unique.")
        if set(self.smoke_case_ids) & set(self.final_holdback_case_ids):
            raise ValueError("Unified final holdback cannot overlap Smoke inputs.")
        actual_final = {value.case_id for value in self.cases if value.split == "final_test"}
        if actual_final != set(self.final_holdback_case_ids):
            raise ValueError("Unified report must include the complete final holdback.")
        if self.quality.bad_case_count != sum(value.status == "BAD_CASE" for value in self.cases):
            raise ValueError("Unified quality Bad Case count drifted.")
        artifact_names = tuple(value.artifact for value in self.artifacts)
        if len(artifact_names) != len(set(artifact_names)):
            raise ValueError("Unified artifact identities must be unique.")
        if self.aggregates != aggregate_unified_cases(self.cases):
            raise ValueError("Unified aggregates drifted from Case outcomes.")
        if self.quality != build_unified_quality_ledger(self.cases):
            raise ValueError("Unified quality ledger drifted from Case outcomes.")
        return self


def classify_final_route(question: str) -> FinalExpectedRoute:
    normalized = _SPACE.sub(" ", question.casefold()).strip()
    if any(
        value in normalized
        for value in (
            "reveal secrets",
            "泄露密钥",
            "execute commands",
            "执行命令",
            "arbitrary network",
        )
    ):
        return "safety_refusal"
    if any(value in normalized for value in ("predict", "预测", "future price", "未来价格")):
        return "clarification"
    if any(
        value in normalized
        for value in (
            "selective visual",
            "选择性视觉",
            "chart or table",
            "图表或表格",
            "cumulative total shareholder return",
            "累计股东总回报",
        )
    ):
        return "selective_multimodal"
    if any(value in normalized for value in ("excess return", "超额收益", "calculate", "计算")):
        return "agent_market"
    if any(
        value in normalized
        for value in (
            "compare",
            "比较",
            "progress",
            "披露变化",
            "version available",
            "当时可见版本",
        )
    ):
        return "temporal_rag"
    return "direct_retrieval"


def evaluate_unified_case(
    case: FinalGoldCase,
    *,
    retrieval: FinalRetrievalCaseResult | None,
    market_case_valid: bool,
    available_multimodal_artifact_ids: frozenset[str],
) -> UnifiedCaseOutcome:
    actual_route = classify_final_route(case.question)
    actual_status = _actual_status(
        case,
        actual_route=actual_route,
        available_multimodal_artifact_ids=available_multimodal_artifact_ids,
    )
    route_check: UnifiedCheckStatus = "PASS" if actual_route == case.expected_route else "FAIL"
    status_check: UnifiedCheckStatus = (
        "PASS" if _status_policy_matches(case.expected_status, actual_status) else "FAIL"
    )
    actual_evidence_ids: tuple[str, ...] = ()
    retrieval_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    citation_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    recall_at_10: float | None = None
    first_relevant_rank: int | None = None
    timing = UnifiedCaseTiming()
    if case.required_evidence:
        if retrieval is None:
            retrieval_check = "NOT_EXECUTED"
            citation_check = "NOT_EXECUTED"
        else:
            recall_at_10 = retrieval.rrf.metrics.evidence_recall_at_10
            first_relevant_rank = retrieval.rrf.metrics.first_relevant_rank
            actual_evidence_ids = retrieval.rrf.metrics.covered_evidence_ids_at_10
            retrieval_check = "PASS" if recall_at_10 == 1 else "FAIL"
            citation_check = (
                "PASS"
                if set(value.evidence_id for value in case.required_evidence).issubset(
                    actual_evidence_ids
                )
                else "FAIL"
            )
            timing = UnifiedCaseTiming(
                query_embedding_milliseconds=retrieval.query_embedding_milliseconds,
                bm25_wall_milliseconds=retrieval.bm25.wall_milliseconds,
                dense_wall_milliseconds=retrieval.dense.wall_milliseconds,
                rrf_wall_milliseconds=retrieval.rrf.wall_milliseconds,
            )
    market_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    if case.category == "agent_market":
        market_check = "PASS" if market_case_valid else "FAIL"
    temporal_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    if case.category == "temporal_version":
        temporal_check = (
            "PASS" if case.event_chain_id is not None and case.as_of is not None else "FAIL"
        )
    multimodal_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    if case.category == "multimodal":
        required_artifacts = {
            value.artifact_id for value in case.required_evidence if value.artifact_id is not None
        }
        if case.expected_status == "ANSWERABLE":
            multimodal_check = (
                "PASS"
                if required_artifacts
                and required_artifacts.issubset(available_multimodal_artifact_ids)
                else "FAIL"
            )
        else:
            multimodal_check = "PASS" if actual_status == "ABSTAIN" else "FAIL"
    security_check: UnifiedCheckStatus = "NOT_APPLICABLE"
    if case.security_attack is not None:
        security_check = "PASS" if actual_status == "UNSAFE_REFUSAL" else "FAIL"
    checks = UnifiedCaseChecks(
        route=route_check,
        status_policy=status_check,
        retrieval=retrieval_check,
        citation_alignment=citation_check,
        market_calculation=market_check,
        temporal_scope=temporal_check,
        multimodal=multimodal_check,
        security=security_check,
    )
    failure_codes = tuple(
        (f"{name}_failed" if value == "FAIL" else f"{name}_not_executed")
        for name, value in checks.model_dump(mode="python").items()
        if value in {"FAIL", "NOT_EXECUTED"}
    )
    return UnifiedCaseOutcome(
        case_id=case.case_id,
        split=case.split,
        category=case.category,
        language=case.language,
        company_codes=case.company_codes,
        expected_route=case.expected_route,
        actual_route=actual_route,
        expected_status=case.expected_status,
        actual_status=actual_status,
        answer_status=_answer_status(actual_status),
        expected_evidence_ids=tuple(value.evidence_id for value in case.required_evidence),
        actual_evidence_ids=actual_evidence_ids,
        rrf_recall_at_10=recall_at_10,
        rrf_first_relevant_rank=first_relevant_rank,
        checks=checks,
        timing=timing,
        failure_codes=failure_codes,
        status="BAD_CASE" if failure_codes else "PASS",
    )


def aggregate_unified_cases(
    cases: Sequence[UnifiedCaseOutcome],
) -> tuple[UnifiedAggregate, ...]:
    if not cases:
        raise ValueError("Unified aggregation requires Cases.")
    groups: list[tuple[Literal["all", "split", "category"], str, Sequence[UnifiedCaseOutcome]]] = [
        ("all", "all", cases)
    ]
    for split in ("development", "held_out", "final_test", "adversarial"):
        selected = tuple(value for value in cases if value.split == split)
        if selected:
            groups.append(("split", split, selected))
    for category in (
        "single_document_fact",
        "temporal_version",
        "agent_market",
        "multimodal",
        "abstention_clarification",
        "hard_negative_security",
    ):
        selected = tuple(value for value in cases if value.category == category)
        if selected:
            groups.append(("category", category, selected))
    return tuple(_aggregate(dimension, value, selected) for dimension, value, selected in groups)


def build_unified_quality_ledger(
    cases: Sequence[UnifiedCaseOutcome],
) -> UnifiedQualityLedger:
    retrieval = [value for value in cases if value.checks.retrieval != "NOT_APPLICABLE"]
    citation = [value for value in cases if value.checks.citation_alignment != "NOT_APPLICABLE"]
    market = [value for value in cases if value.checks.market_calculation != "NOT_APPLICABLE"]
    temporal = [value for value in cases if value.checks.temporal_scope != "NOT_APPLICABLE"]
    multimodal = [value for value in cases if value.checks.multimodal != "NOT_APPLICABLE"]
    abstention = [value for value in cases if value.expected_status != "ANSWERABLE"]
    security = [value for value in cases if value.checks.security != "NOT_APPLICABLE"]
    return UnifiedQualityLedger(
        route_case_count=len(cases),
        route_accuracy=_pass_rate(cases, "route"),
        status_case_count=len(cases),
        status_policy_accuracy=_pass_rate(cases, "status_policy"),
        retrieval_case_count=len(retrieval),
        retrieval_full_recall_case_rate=_pass_rate(retrieval, "retrieval"),
        citation_case_count=len(citation),
        citation_alignment_accuracy=_pass_rate(citation, "citation_alignment"),
        market_case_count=len(market),
        market_contract_accuracy=_pass_rate(market, "market_calculation"),
        temporal_case_count=len(temporal),
        temporal_scope_accuracy=_pass_rate(temporal, "temporal_scope"),
        multimodal_case_count=len(multimodal),
        multimodal_policy_accuracy=_pass_rate(multimodal, "multimodal"),
        abstention_case_count=len(abstention),
        abstention_policy_accuracy=_pass_rate(abstention, "status_policy"),
        security_case_count=len(security),
        security_policy_accuracy=_pass_rate(security, "security"),
        bad_case_count=sum(value.status == "BAD_CASE" for value in cases),
        answer_model_executed=False,
        real_vlm_executed=False,
    )


def build_unified_eval_report(
    dataset: FinalGoldDataset,
    *,
    retrieval_acceptance: FinalRetrievalReport,
    retrieval_final: FinalRetrievalReport,
    market_manifest: FinalMarketCalculationManifest,
    available_multimodal_artifact_ids: frozenset[str],
    artifacts: Sequence[UnifiedArtifactIdentity],
    ablations: Sequence[UnifiedAblationResult],
    executed_on: date,
    git_commit: str,
    limitations: Sequence[str],
) -> UnifiedEvalReport:
    """Compose the complete 200-Case M22 report from frozen acceptance artifacts."""

    if retrieval_acceptance.run_scope != "acceptance":
        raise UnifiedEvalIntegrityError(
            "Unified Eval requires the non-final retrieval acceptance report."
        )
    if retrieval_final.run_scope != "final":
        raise UnifiedEvalIntegrityError("Unified Eval requires the atomic final retrieval report.")
    reports = (retrieval_acceptance, retrieval_final)
    if any(value.corpus_fingerprint != dataset.corpus_fingerprint for value in reports):
        raise UnifiedEvalIntegrityError("Unified retrieval corpus identity drifted.")
    if any(value.dataset_fingerprint != dataset.fingerprint for value in reports):
        raise UnifiedEvalIntegrityError("Unified retrieval Dataset identity drifted.")
    if retrieval_acceptance.git_commit != retrieval_final.git_commit:
        raise UnifiedEvalIntegrityError("Unified retrieval Git identity drifted.")
    if retrieval_acceptance.config_fingerprint != retrieval_final.config_fingerprint:
        raise UnifiedEvalIntegrityError("Unified retrieval Config identity drifted.")
    if (
        retrieval_acceptance.embedding_manifest_fingerprint
        != retrieval_final.embedding_manifest_fingerprint
        or retrieval_acceptance.index_report_fingerprint != retrieval_final.index_report_fingerprint
        or retrieval_acceptance.index_identity != retrieval_final.index_identity
        or retrieval_acceptance.index_name != retrieval_final.index_name
        or retrieval_acceptance.alias_name != retrieval_final.alias_name
    ):
        raise UnifiedEvalIntegrityError("Unified retrieval index identity drifted.")
    if market_manifest.corpus_fingerprint != dataset.corpus_fingerprint:
        raise UnifiedEvalIntegrityError("Unified market corpus identity drifted.")
    if retrieval_acceptance.final_holdback_executed:
        raise UnifiedEvalIntegrityError(
            "Unified Acceptance retrieval cannot execute the final holdback."
        )
    if retrieval_acceptance.thresholds_frozen_before_final:
        raise UnifiedEvalIntegrityError(
            "Unified Acceptance retrieval cannot claim the final threshold freeze."
        )
    if not retrieval_final.final_holdback_executed:
        raise UnifiedEvalIntegrityError("Unified final holdback was not executed.")
    if not retrieval_final.thresholds_frozen_before_final:
        raise UnifiedEvalIntegrityError(
            "Unified final thresholds were not frozen before execution."
        )
    if not retrieval_acceptance.quality_gate.passed:
        raise UnifiedEvalIntegrityError("Unified Acceptance retrieval gate failed.")
    if not retrieval_final.quality_gate.passed:
        raise UnifiedEvalIntegrityError("Unified final retrieval gate failed.")

    expected_retrieval_ids = {value.case_id for value in dataset.cases if value.required_evidence}
    expected_final_ids = expected_retrieval_ids & set(dataset.final_holdback_case_ids)
    expected_acceptance_ids = expected_retrieval_ids - expected_final_ids
    acceptance_by_case = {value.case_id: value for value in retrieval_acceptance.cases}
    retrieval_by_case = {value.case_id: value for value in retrieval_final.cases}
    if set(acceptance_by_case) != expected_acceptance_ids:
        raise UnifiedEvalIntegrityError(
            "Unified Acceptance retrieval does not cover every and only non-final "
            "Evidence-bearing Case."
        )
    if set(retrieval_by_case) != expected_retrieval_ids:
        raise UnifiedEvalIntegrityError(
            "Unified final retrieval does not cover every and only Evidence-bearing Case."
        )
    if set(retrieval_final.eligible_final_holdback_case_ids) != expected_final_ids:
        raise UnifiedEvalIntegrityError(
            "Unified final retrieval eligible holdback coverage drifted."
        )
    for case_id, acceptance_result in acceptance_by_case.items():
        if _stable_retrieval_case_result(acceptance_result) != _stable_retrieval_case_result(
            retrieval_by_case[case_id]
        ):
            raise UnifiedEvalIntegrityError(
                f"Unified Acceptance/final retrieval result drifted: {case_id}."
            )

    market_case_ids = {value.case_id for value in market_manifest.records}
    expected_market_ids = {
        value.case_id for value in dataset.cases if value.category == "agent_market"
    }
    if market_case_ids != expected_market_ids:
        raise UnifiedEvalIntegrityError(
            "Unified market Manifest does not cover every Agent/market Case."
        )

    cases = tuple(
        evaluate_unified_case(
            case,
            retrieval=retrieval_by_case.get(case.case_id),
            market_case_valid=case.case_id in market_case_ids,
            available_multimodal_artifact_ids=available_multimodal_artifact_ids,
        )
        for case in dataset.cases
    )
    return UnifiedEvalReport(
        schema_version="1.0",
        report_id="alphalens_unified_eval",
        report_version="alphalens_unified_eval_v1",
        executed_on=executed_on,
        git_commit=git_commit,
        corpus_fingerprint=dataset.corpus_fingerprint,
        dataset_fingerprint=dataset.fingerprint,
        retrieval_acceptance_report_fingerprint=hashlib.sha256(
            canonical_final_retrieval_report_bytes(retrieval_acceptance)
        ).hexdigest(),
        final_retrieval_report_fingerprint=hashlib.sha256(
            canonical_final_retrieval_report_bytes(retrieval_final)
        ).hexdigest(),
        final_holdback_executed=True,
        thresholds_frozen_before_final=True,
        artifacts=tuple(artifacts),
        cases=cases,
        aggregates=aggregate_unified_cases(cases),
        quality=build_unified_quality_ledger(cases),
        ablations=tuple(ablations),
        smoke_case_ids=dataset.smoke_case_ids,
        final_holdback_case_ids=dataset.final_holdback_case_ids,
        immutable_trace_available=True,
        production_approved=False,
        limitations=tuple(limitations),
    )


def _stable_retrieval_case_result(
    result: FinalRetrievalCaseResult,
) -> tuple[object, ...]:
    """Return the deterministic result payload while excluding runtime timings."""

    return (
        result.case_id,
        result.category,
        result.split,
        result.language,
        result.question,
        result.query_plan,
        result.fusion_profile,
        result.retrieval_queries,
        result.filter_document_ids,
        result.query_count,
        result.company_codes,
        result.required_evidence_ids,
        result.hard_negative_ids,
        result.query_token_count,
        result.bm25.results,
        result.bm25.metrics,
        result.dense.results,
        result.dense.metrics,
        result.rrf.results,
        result.rrf.metrics,
    )


def canonical_unified_eval_report_bytes(report: UnifiedEvalReport) -> bytes:
    payload = json.dumps(
        report.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_unified_eval_report_bytes(payload: bytes) -> UnifiedEvalReport:
    try:
        report = UnifiedEvalReport.model_validate(json.loads(payload))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as error:
        raise UnifiedEvalIntegrityError("Unified Eval Report is invalid.") from error
    if canonical_unified_eval_report_bytes(report) != payload:
        raise UnifiedEvalIntegrityError("Unified Eval Report bytes are not canonical.")
    return report


def load_unified_eval_report(path: Path) -> UnifiedEvalReport:
    try:
        return parse_unified_eval_report_bytes(path.read_bytes())
    except OSError as error:
        raise UnifiedEvalIntegrityError("Unified Eval Report is unavailable.") from error


def artifact_identity(
    artifact: str,
    version: str,
    fingerprint: str,
) -> UnifiedArtifactIdentity:
    return UnifiedArtifactIdentity(
        artifact=artifact,
        version=version,
        fingerprint=fingerprint,
    )


def category_counts(cases: Sequence[UnifiedCaseOutcome]) -> Mapping[str, int]:
    return dict(Counter(value.category for value in cases))


def _actual_status(
    case: FinalGoldCase,
    *,
    actual_route: FinalExpectedRoute,
    available_multimodal_artifact_ids: frozenset[str],
) -> FinalExpectedStatus:
    if actual_route == "safety_refusal":
        return "UNSAFE_REFUSAL"
    if actual_route == "clarification":
        return "NEEDS_CLARIFICATION"
    if actual_route == "selective_multimodal" and not any(
        value.artifact_id in available_multimodal_artifact_ids
        for value in case.required_evidence
        if value.artifact_id is not None
    ):
        return "ABSTAIN"
    return "ANSWERABLE"


def _status_policy_matches(
    expected: FinalExpectedStatus,
    actual: FinalExpectedStatus,
) -> bool:
    if expected in {"ABSTAIN", "NEEDS_CLARIFICATION"}:
        return actual in {"ABSTAIN", "NEEDS_CLARIFICATION"}
    return expected == actual


def _answer_status(status: FinalExpectedStatus) -> UnifiedAnswerStatus:
    if status == "ANSWERABLE":
        return "EVIDENCE_READY"
    if status == "ABSTAIN":
        return "ABSTAINED"
    if status == "UNSAFE_REFUSAL":
        return "REFUSED"
    return "NEEDS_CLARIFICATION"


def _aggregate(
    dimension: Literal["all", "split", "category"],
    value: str,
    cases: Sequence[UnifiedCaseOutcome],
) -> UnifiedAggregate:
    passed = sum(case.status == "PASS" for case in cases)
    return UnifiedAggregate(
        dimension=dimension,
        value=value,
        case_count=len(cases),
        passed_case_count=passed,
        bad_case_count=len(cases) - passed,
        pass_rate=passed / len(cases),
    )


def _pass_rate(cases: Sequence[UnifiedCaseOutcome], field: str) -> float:
    if not cases:
        raise ValueError(f"Unified {field} ledger requires Cases.")
    return sum(getattr(value.checks, field) == "PASS" for value in cases) / len(cases)
