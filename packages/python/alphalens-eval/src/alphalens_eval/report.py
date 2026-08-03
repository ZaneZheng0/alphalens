"""Deterministic retrieval metrics, failure slices, and canonical run reports."""

import hashlib
import json
import math
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.chunks import ChunkSet
from alphalens_core.documents import DocumentIR
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.models import (
    SHA256_PATTERN,
    GoldDataset,
    GoldEvidence,
    GoldQueryCase,
    HardNegative,
    StableEvidenceSpan,
    validate_dataset_artifacts,
)
from alphalens_eval.retrieval import (
    LexicalBaselineConfig,
    LexicalBm25Adapter,
    RankedRetrievalResult,
    corpus_identity,
)

FailureCode = Literal[
    "NO_RESULTS",
    "MISS_AT_5",
    "NO_RELEVANT_IN_TOP_10",
    "HARD_NEGATIVE_OUTRANKED",
]


class EvalReportError(ValueError):
    """Raised when an Eval report cannot be trusted."""


class EvalReportIntegrityError(EvalReportError):
    """Raised when report bytes or derived identities conflict."""


class ReportModel(BaseModel):
    """Base class for immutable strict report values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class LabelMatch(ReportModel):
    """First ranked result that covers one stable label."""

    label_id: str
    first_rank: int | None = Field(default=None, ge=1)
    chunk_id: str | None = None


class CaseRetrievalMetrics(ReportModel):
    """Deterministic metrics and ranked evidence audit for one query."""

    case_id: str
    question: str
    language: Literal["en", "zh-CN"]
    query_type: Literal["amount", "fact", "explanation", "location", "comparison"]
    tags: tuple[str, ...]
    returned_result_count: int = Field(ge=0)
    required_evidence_count: int = Field(ge=1)
    covered_evidence_at_5: int = Field(ge=0)
    covered_evidence_at_10: int = Field(ge=0)
    recall_at_5: float = Field(ge=0, le=1)
    recall_at_10: float = Field(ge=0, le=1)
    reciprocal_rank: float = Field(ge=0, le=1)
    ndcg_at_10: float = Field(ge=0, le=1)
    first_relevant_rank: int | None = Field(default=None, ge=1)
    first_hard_negative_rank: int | None = Field(default=None, ge=1)
    hard_negative_outranked_positive: bool | None
    evidence_matches: tuple[LabelMatch, ...]
    hard_negative_matches: tuple[LabelMatch, ...]
    failure_codes: tuple[FailureCode, ...]
    results: tuple[RankedRetrievalResult, ...]

    @model_validator(mode="after")
    def validate_case_metrics(self) -> "CaseRetrievalMetrics":
        if self.returned_result_count != len(self.results):
            raise ValueError("returned_result_count does not match results")
        if self.required_evidence_count != len(self.evidence_matches):
            raise ValueError("required_evidence_count does not match evidence labels")
        if self.covered_evidence_at_5 > self.required_evidence_count:
            raise ValueError("covered evidence at 5 exceeds required evidence")
        if self.covered_evidence_at_10 > self.required_evidence_count:
            raise ValueError("covered evidence at 10 exceeds required evidence")
        expected_ranks = list(range(1, len(self.results) + 1))
        if [result.rank for result in self.results] != expected_ranks:
            raise ValueError("result ranks must be contiguous and one-based")
        return self


class AggregateRetrievalMetrics(ReportModel):
    """Macro-average retrieval metrics over an explicit case set."""

    case_count: int = Field(ge=1)
    recall_at_5: float = Field(ge=0, le=1)
    recall_at_10: float = Field(ge=0, le=1)
    mrr: float = Field(ge=0, le=1)
    ndcg_at_10: float = Field(ge=0, le=1)
    hard_negative_case_count: int = Field(ge=0)
    hard_negative_outrank_rate: float | None = Field(default=None, ge=0, le=1)
    zero_hit_case_count: int = Field(ge=0)
    failure_case_count: int = Field(ge=0)


class RetrievalMetricSlice(ReportModel):
    """One deterministic language, query-type, or tag slice."""

    dimension: Literal["language", "query_type", "tag"]
    value: str
    metrics: AggregateRetrievalMetrics


class EvalSourceIdentity(ReportModel):
    """Exact corpus artifacts consumed by one run."""

    document_id: str
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)


class RetrieverRunIdentity(ReportModel):
    """Provider-independent retriever identity projected into the report."""

    config_version: str
    fingerprint: str = Field(pattern=SHA256_PATTERN)
    adapter: Literal["lexical_bm25"]
    top_k: int = Field(ge=10)
    production_retriever: Literal[False]
    semantic_model_used: Literal[False]


class RetrievalEvalReport(ReportModel):
    """Canonical complete output of one deterministic retrieval Eval run."""

    schema_version: Literal["1.0"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    purpose: Literal["PIPELINE_SMOKE"]
    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset_split_policy: str
    corpus_identity: str = Field(pattern=SHA256_PATTERN)
    source_identities: tuple[EvalSourceIdentity, ...] = Field(min_length=1)
    retriever: RetrieverRunIdentity
    metric_cutoffs: tuple[Literal[5, 10], Literal[5, 10]]
    aggregate: AggregateRetrievalMetrics
    slices: tuple[RetrievalMetricSlice, ...]
    cases: tuple[CaseRetrievalMetrics, ...] = Field(min_length=1)
    production_candidate_models_evaluated: Literal[False]
    retrieval_quality_claimable: Literal[False]
    selection_eligible_dataset: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report_identity(self) -> "RetrievalEvalReport":
        if self.metric_cutoffs != (5, 10):
            raise ValueError("M6 metric cutoffs must be exactly (5, 10)")
        if self.aggregate.case_count != len(self.cases):
            raise ValueError("aggregate case count does not match case results")
        if len({case.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("report case IDs must be unique")
        expected_run_id = build_retrieval_run_id(
            dataset_fingerprint=self.dataset_fingerprint,
            corpus_identity_value=self.corpus_identity,
            retriever_fingerprint=self.retriever.fingerprint,
            cases=self.cases,
        )
        if self.run_id != expected_run_id:
            raise ValueError("run_id does not match ordered retrieval outputs")
        if self.aggregate != aggregate_case_metrics(self.cases):
            raise ValueError(
                "aggregate metrics do not match committed case metrics"
            )
        if self.slices != build_metric_slices(self.cases):
            raise ValueError(
                "metric slices do not match committed case metrics"
            )
        return self


def evaluate_case(
    case: GoldQueryCase,
    results: tuple[RankedRetrievalResult, ...],
) -> CaseRetrievalMetrics:
    """Compute stable-label metrics for one ranked result list."""

    evidence_matches = tuple(
        _first_label_match(evidence, results)
        for evidence in case.required_evidence
    )
    hard_negative_matches = tuple(
        _first_label_match(negative, results)
        for negative in case.hard_negatives
    )
    evidence_ranks = [
        match.first_rank
        for match in evidence_matches
        if match.first_rank is not None
    ]
    negative_ranks = [
        match.first_rank
        for match in hard_negative_matches
        if match.first_rank is not None
    ]
    first_relevant_rank = min(evidence_ranks, default=None)
    first_hard_negative_rank = min(negative_ranks, default=None)
    covered_at_5 = sum(
        match.first_rank is not None and match.first_rank <= 5
        for match in evidence_matches
    )
    covered_at_10 = sum(
        match.first_rank is not None and match.first_rank <= 10
        for match in evidence_matches
    )
    required_count = len(evidence_matches)
    hard_negative_outranked: bool | None = None
    if case.hard_negatives:
        hard_negative_outranked = (
            first_hard_negative_rank is not None
            and (
                first_relevant_rank is None
                or first_hard_negative_rank < first_relevant_rank
            )
        )

    failures: list[FailureCode] = []
    if not results:
        failures.append("NO_RESULTS")
    if covered_at_5 < required_count:
        failures.append("MISS_AT_5")
    if covered_at_10 == 0:
        failures.append("NO_RELEVANT_IN_TOP_10")
    if hard_negative_outranked:
        failures.append("HARD_NEGATIVE_OUTRANKED")

    return CaseRetrievalMetrics(
        case_id=case.case_id,
        question=case.question,
        language=case.language,
        query_type=case.query_type,
        tags=case.tags,
        returned_result_count=len(results),
        required_evidence_count=required_count,
        covered_evidence_at_5=covered_at_5,
        covered_evidence_at_10=covered_at_10,
        recall_at_5=round(covered_at_5 / required_count, 6),
        recall_at_10=round(covered_at_10 / required_count, 6),
        reciprocal_rank=(
            round(1 / first_relevant_rank, 6)
            if first_relevant_rank is not None
            else 0
        ),
        ndcg_at_10=_ndcg_at_10(case.required_evidence, results),
        first_relevant_rank=first_relevant_rank,
        first_hard_negative_rank=first_hard_negative_rank,
        hard_negative_outranked_positive=hard_negative_outranked,
        evidence_matches=evidence_matches,
        hard_negative_matches=hard_negative_matches,
        failure_codes=tuple(failures),
        results=results,
    )


def run_retrieval_evaluation(
    dataset: GoldDataset,
    *,
    document_irs: dict[str, DocumentIR],
    chunk_sets: dict[str, ChunkSet],
    config: LexicalBaselineConfig,
    executed_on: date,
) -> RetrievalEvalReport:
    """Validate artifacts, run the lexical Adapter, and build a canonical report."""

    validate_dataset_artifacts(
        dataset,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
    )
    company_codes = {
        source.document_id: source.company_code
        for source in dataset.source_documents
    }
    adapter = LexicalBm25Adapter(
        config=config,
        chunk_sets=chunk_sets,
        company_codes=company_codes,
    )
    case_results = tuple(
        evaluate_case(
            case,
            adapter.retrieve(
                case.question,
                company_codes=case.query_filters.company_codes,
            ),
        )
        for case in dataset.cases
    )
    aggregate = aggregate_case_metrics(case_results)
    slices = build_metric_slices(case_results)
    corpus_identity_value = corpus_identity(chunk_sets)
    run_id = build_retrieval_run_id(
        dataset_fingerprint=dataset.fingerprint,
        corpus_identity_value=corpus_identity_value,
        retriever_fingerprint=config.fingerprint,
        cases=case_results,
    )
    return RetrievalEvalReport(
        schema_version="1.0",
        run_id=run_id,
        executed_on=executed_on,
        purpose=config.purpose,
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        dataset_split_policy=dataset.split_policy,
        corpus_identity=corpus_identity_value,
        source_identities=tuple(
            EvalSourceIdentity(
                document_id=source.document_id,
                source_hash=source.source_hash,
                document_ir_hash=source.document_ir_hash,
                chunk_set_hash=source.chunk_set_hash,
                chunk_config_fingerprint=source.chunk_config_fingerprint,
            )
            for source in dataset.source_documents
        ),
        retriever=RetrieverRunIdentity(
            config_version=config.config_version,
            fingerprint=config.fingerprint,
            adapter=config.adapter,
            top_k=config.top_k,
            production_retriever=False,
            semantic_model_used=False,
        ),
        metric_cutoffs=(5, 10),
        aggregate=aggregate,
        slices=slices,
        cases=case_results,
        production_candidate_models_evaluated=False,
        retrieval_quality_claimable=False,
        selection_eligible_dataset=False,
        limitations=_lexical_report_limitations(dataset),
    )


def aggregate_case_metrics(
    cases: Iterable[CaseRetrievalMetrics],
) -> AggregateRetrievalMetrics:
    """Macro-average an explicit non-empty set of case metrics."""

    case_tuple = tuple(cases)
    if not case_tuple:
        raise ValueError("cannot aggregate an empty case set")
    hard_negative_cases = [
        case
        for case in case_tuple
        if case.hard_negative_outranked_positive is not None
    ]
    outrank_rate = (
        round(
            sum(
                case.hard_negative_outranked_positive is True
                for case in hard_negative_cases
            )
            / len(hard_negative_cases),
            6,
        )
        if hard_negative_cases
        else None
    )
    return AggregateRetrievalMetrics(
        case_count=len(case_tuple),
        recall_at_5=_macro_average(case.recall_at_5 for case in case_tuple),
        recall_at_10=_macro_average(case.recall_at_10 for case in case_tuple),
        mrr=_macro_average(case.reciprocal_rank for case in case_tuple),
        ndcg_at_10=_macro_average(case.ndcg_at_10 for case in case_tuple),
        hard_negative_case_count=len(hard_negative_cases),
        hard_negative_outrank_rate=outrank_rate,
        zero_hit_case_count=sum(
            case.first_relevant_rank is None for case in case_tuple
        ),
        failure_case_count=sum(bool(case.failure_codes) for case in case_tuple),
    )


def build_metric_slices(
    cases: tuple[CaseRetrievalMetrics, ...],
) -> tuple[RetrievalMetricSlice, ...]:
    """Build stable language, query-type, and tag slices."""

    slices: list[RetrievalMetricSlice] = []
    for dimension, values in (
        ("language", sorted({case.language for case in cases})),
        ("query_type", sorted({case.query_type for case in cases})),
        ("tag", sorted({tag for case in cases for tag in case.tags})),
    ):
        for value in values:
            if dimension == "language":
                members = tuple(
                    case for case in cases if case.language == value
                )
            elif dimension == "query_type":
                members = tuple(
                    case for case in cases if case.query_type == value
                )
            else:
                members = tuple(
                    case for case in cases if value in case.tags
                )
            slices.append(
                RetrievalMetricSlice(
                    dimension=dimension,  # type: ignore[arg-type]
                    value=value,
                    metrics=aggregate_case_metrics(members),
                )
            )
    return tuple(slices)


def build_retrieval_run_id(
    *,
    dataset_fingerprint: str,
    corpus_identity_value: str,
    retriever_fingerprint: str,
    cases: tuple[CaseRetrievalMetrics, ...],
) -> str:
    """Hash exact experiment inputs and ordered ranked outputs."""

    payload = {
        "corpus_identity": corpus_identity_value,
        "dataset_fingerprint": dataset_fingerprint,
        "retriever_fingerprint": retriever_fingerprint,
        "results": [
            {
                "case_id": case.case_id,
                "ranked": [
                    {
                        "chunk_id": result.chunk_id,
                        "rank": result.rank,
                        "score": result.score,
                    }
                    for result in case.results
                ],
            }
            for case in cases
        ],
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def canonical_retrieval_eval_report_bytes(
    report: RetrievalEvalReport,
) -> bytes:
    """Serialize a complete report into canonical human-auditable JSON."""

    payload = json.dumps(
        report.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_retrieval_eval_report_bytes(payload: bytes) -> RetrievalEvalReport:
    """Validate UTF-8, schema, canonical bytes, and derived run identity."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise EvalReportIntegrityError(
            "Retrieval Eval report is not valid UTF-8."
        ) from error
    try:
        report = RetrievalEvalReport.model_validate_json(decoded)
    except ValidationError as error:
        raise EvalReportIntegrityError(
            "Retrieval Eval report does not satisfy schema 1.0."
        ) from error
    if canonical_retrieval_eval_report_bytes(report) != payload:
        raise EvalReportIntegrityError(
            "Retrieval Eval report bytes are valid JSON but are not canonical."
        )
    return report


def load_retrieval_eval_report(path: Path) -> RetrievalEvalReport:
    """Load one committed canonical retrieval Eval report."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise EvalReportError(
            f"Retrieval Eval report {resolved_path} does not exist."
        )
    try:
        payload = resolved_path.read_bytes()
    except OSError as error:
        raise EvalReportError(
            f"Retrieval Eval report {resolved_path} cannot be read."
        ) from error
    return parse_retrieval_eval_report_bytes(payload)


def _first_label_match(
    label: GoldEvidence | HardNegative,
    results: tuple[RankedRetrievalResult, ...],
) -> LabelMatch:
    label_id = (
        label.evidence_id
        if isinstance(label, GoldEvidence)
        else label.negative_id
    )
    for result in results:
        if _result_covers_label(result, label):
            return LabelMatch(
                label_id=label_id,
                first_rank=result.rank,
                chunk_id=result.chunk_id,
            )
    return LabelMatch(label_id=label_id)


def _result_covers_label(
    result: RankedRetrievalResult,
    label: StableEvidenceSpan,
) -> bool:
    if result.document_id != label.document_id:
        return False
    return any(
        source_span.block_id == label.block_id
        and source_span.start_char <= label.start_char
        and source_span.end_char >= label.end_char
        for source_span in result.source_spans
    )


def _ndcg_at_10(
    evidence: tuple[GoldEvidence, ...],
    results: tuple[RankedRetrievalResult, ...],
) -> float:
    seen_evidence: set[str] = set()
    dcg = 0.0
    for result in results[:10]:
        newly_matched = [
            label
            for label in evidence
            if label.evidence_id not in seen_evidence
            and _result_covers_label(result, label)
        ]
        if not newly_matched:
            continue
        grade = max(label.relevance_grade for label in newly_matched)
        seen_evidence.update(label.evidence_id for label in newly_matched)
        dcg += (2**grade - 1) / math.log2(result.rank + 1)

    ideal_grades = sorted(
        (label.relevance_grade for label in evidence),
        reverse=True,
    )[:10]
    ideal_dcg = math.fsum(
        (2**grade - 1) / math.log2(rank + 1)
        for rank, grade in enumerate(ideal_grades, start=1)
    )
    if ideal_dcg == 0:
        return 0
    return round(min(dcg / ideal_dcg, 1.0), 6)


def _macro_average(values: Iterable[float]) -> float:
    value_tuple = tuple(values)
    if not value_tuple:
        raise ValueError("cannot average an empty metric set")
    return round(math.fsum(value_tuple) / len(value_tuple), 6)


def _lexical_report_limitations(
    dataset: GoldDataset,
) -> tuple[str, ...]:
    if dataset.scope == "multi_document_temporal_corpus":
        return (
            "Two-company temporal foundation Dataset; held-out results are "
            "a reference observation, not an unbiased final test.",
            "Lexical BM25 smoke Adapter only; no embedding candidate or "
            "reranker contributed to this reference.",
            "Metrics support comparison and failure analysis but do not "
            "establish production RAG quality.",
        )
    return (
        "Single-company, single-document development set; no held-out selection claim.",
        "Lexical BM25 smoke Adapter only; no embedding candidate or reranker was run.",
        "Metrics validate Eval plumbing and failure analysis, not production RAG quality.",
    )
