"""Pinned Cross-Encoder reranker configuration, ranking, and selection."""

import hashlib
import json
import math
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.embedding_selection import (
    GIT_COMMIT_PATTERN,
    MODEL_REVISION_PATTERN,
    SelectionCorpusIdentity,
    SelectionDatasetIdentity,
    SelectionDependencyVersions,
)
from alphalens_eval.hybrid_retrieval import (
    HybridRetrievalConfig,
    HybridRetrievalFoundationReport,
)
from alphalens_eval.models import SHA256_PATTERN
from alphalens_eval.report import (
    AggregateRetrievalMetrics,
    CaseRetrievalMetrics,
    RetrievalMetricSlice,
    aggregate_case_metrics,
    build_metric_slices,
)
from alphalens_eval.retrieval import RankedRetrievalResult

RerankerSelectionStatus = Literal[
    "RERANKER_FOUNDATION_SELECTED",
    "NO_RERANKER_PASSED",
    "TIED_NO_RERANKER_SELECTION",
]
RerankerGateFailureReason = Literal[
    "HELD_OUT_RECALL_AT_10_BELOW_RRF_BASELINE",
    "HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE",
    "HELD_OUT_ZERO_HIT_CASES_ABOVE_RRF_BASELINE",
    "HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_RRF_BASELINE",
    "HELD_OUT_CHINESE_RECALL_AT_10_BELOW_BASELINE",
    "RUNTIME_IDENTITY_NOT_VERIFIED",
    "INPUT_TRUNCATION_DETECTED",
]


class RerankerSelectionError(ValueError):
    """Raised when a reranker Config or Report cannot be trusted."""


class RerankerSelectionIntegrityError(RerankerSelectionError):
    """Raised when canonical bytes or upstream identities drift."""


class RerankerModel(BaseModel):
    """Base model for immutable strict M11 values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class RerankerHybridIdentity(RerankerModel):
    config_version: Literal["hybrid-retrieval-foundation-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    report_version: Literal["hybrid_retrieval_foundation_v1"]
    report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    run_id: str = Field(pattern=SHA256_PATTERN)
    candidate_pool_strategy: Literal["rrf"]
    candidate_pool_size: Literal[30]
    baseline_held_out: AggregateRetrievalMetrics


class RerankerRuntimeConfig(RerankerModel):
    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    per_channel: Literal[False]
    reduce_range: Literal[False]
    matmul_const_b_only: Literal[True]
    max_length: Literal[1024]
    batch_size: Literal[2]
    length_bucketing: Literal["ascending_exact_token_count"]
    intra_op_threads: Literal[8]
    inter_op_threads: Literal[1]
    score_precision_decimals: Literal[8]
    rerank_top_k: Literal[30]
    final_top_k: Literal[10]
    tie_breaker: Literal[
        "reranker_score_desc_rrf_rank_asc_chunk_id_asc"
    ]


class RerankerCandidateConfig(RerankerModel):
    candidate_id: Literal[
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    ]
    model_id: str = Field(min_length=3, max_length=200)
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    architecture: Literal[
        "sequence_classification",
        "causal_lm_yes_no",
    ]
    source_format: Literal["transformers_onnx_export"]
    score_method: Literal[
        "single_logit_sigmoid",
        "yes_no_logit_softmax",
    ]
    query_instruction: str | None = Field(default=None, max_length=500)
    yes_token_id: int | None = Field(default=None, ge=0)
    no_token_id: int | None = Field(default=None, ge=0)
    tokenizer_fix_mistral_regex: bool

    @model_validator(mode="after")
    def validate_candidate(self) -> "RerankerCandidateConfig":
        if self.model_revision != self.tokenizer_revision:
            raise ValueError(
                "M11 model and tokenizer revisions must use one snapshot"
            )
        if self.candidate_id == "bge-reranker-v2-m3":
            if (
                self.model_id != "BAAI/bge-reranker-v2-m3"
                or self.architecture != "sequence_classification"
                or self.score_method != "single_logit_sigmoid"
                or self.query_instruction is not None
                or self.yes_token_id is not None
                or self.no_token_id is not None
                or not self.tokenizer_fix_mistral_regex
            ):
                raise ValueError("BGE reranker profile is inconsistent")
        elif (
            self.model_id != "Qwen/Qwen3-Reranker-0.6B"
            or self.architecture != "causal_lm_yes_no"
            or self.score_method != "yes_no_logit_softmax"
            or not self.query_instruction
            or self.yes_token_id != 9693
            or self.no_token_id != 2152
            or not self.tokenizer_fix_mistral_regex
        ):
            raise ValueError("Qwen reranker profile is inconsistent")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(_canonical_json_bytes(self)).hexdigest()


class RerankerSelectionPolicy(RerankerModel):
    primary_metric: Literal["held_out_ndcg_at_10"]
    tie_breakers: tuple[
        Literal["held_out_mrr"],
        Literal["held_out_recall_at_5"],
        Literal["held_out_hard_negative_outrank_rate_ascending"],
        Literal["scoring_seconds_ascending"],
    ]
    require_recall_at_10_gte_rrf_baseline: Literal[True]
    require_ndcg_at_10_gte_rrf_baseline: Literal[True]
    maximum_held_out_zero_hit_case_count: Literal[1]
    maximum_held_out_hard_negative_outrank_rate: float = Field(
        ge=0,
        le=1,
    )
    minimum_held_out_zh_recall_at_10: float = Field(ge=0, le=1)
    exact_tie_result: Literal["TIED_NO_RERANKER_SELECTION"]

    @model_validator(mode="after")
    def validate_tie_breakers(self) -> "RerankerSelectionPolicy":
        if self.tie_breakers != (
            "held_out_mrr",
            "held_out_recall_at_5",
            "held_out_hard_negative_outrank_rate_ascending",
            "scoring_seconds_ascending",
        ):
            raise ValueError(
                "M11 tie breakers must remain in pre-registered order"
            )
        if (
            self.maximum_held_out_hard_negative_outrank_rate != 0.25
            or self.minimum_held_out_zh_recall_at_10 != 0.5
        ):
            raise ValueError(
                "M11 gate thresholds must remain at the M10 baseline"
            )
        return self


class RerankerBoundaryConfig(RerankerModel):
    frozen_m10_candidate_pool_only: Literal[True]
    arbitrary_query_api_available: Literal[False]
    product_retrieval_available: Literal[False]
    context_compiler_available: Literal[False]
    answer_path_enabled: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    final_test_available: Literal[False]
    adversarial_split_available: Literal[False]


class RerankerSelectionConfig(RerankerModel):
    schema_version: Literal["1.0"]
    config_version: Literal["reranker-selection-onnx-int8-v1"]
    purpose: Literal["FOUNDATION_RERANKER_SELECTION"]
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    hybrid: RerankerHybridIdentity
    dependencies: SelectionDependencyVersions
    runtime: RerankerRuntimeConfig
    candidates: tuple[RerankerCandidateConfig, ...] = Field(
        min_length=2,
        max_length=2,
    )
    selection_policy: RerankerSelectionPolicy
    boundaries: RerankerBoundaryConfig

    @model_validator(mode="after")
    def validate_config(self) -> "RerankerSelectionConfig":
        candidate_ids = tuple(
            candidate.candidate_id for candidate in self.candidates
        )
        if candidate_ids != (
            "bge-reranker-v2-m3",
            "qwen3-reranker-0.6b",
        ):
            raise ValueError(
                "M11 candidates must remain in canonical order"
            )
        if len({item.model_id for item in self.candidates}) != 2:
            raise ValueError("M11 candidate model IDs must be unique")
        if (
            self.hybrid.baseline_held_out.recall_at_10 != 0.875
            or self.hybrid.baseline_held_out.mrr != 0.703125
            or self.hybrid.baseline_held_out.ndcg_at_10 != 0.695469
            or self.hybrid.baseline_held_out.zero_hit_case_count != 1
            or self.hybrid.baseline_held_out.hard_negative_outrank_rate
            != 0.25
        ):
            raise ValueError(
                "M11 baseline must remain the frozen M10 RRF result"
            )
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_reranker_selection_config_bytes(self)
        ).hexdigest()


class RerankerRuntimeIdentity(RerankerModel):
    candidate_id: str
    model_id: str
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    runtime_files_sha256: str = Field(pattern=SHA256_PATTERN)
    tokenizer_files_sha256: str = Field(pattern=SHA256_PATTERN)
    graph_file_count: int = Field(ge=1)
    runtime_identity_verified: Literal[True]


class RerankerRuntimeObservation(RerankerModel):
    case_count: int = Field(ge=1)
    pair_count: int = Field(ge=1)
    maximum_pair_tokens: int = Field(ge=1, le=1024)
    truncated_input_count: Literal[0]
    scoring_seconds: float = Field(gt=0)
    pairs_per_second: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_observation(self) -> "RerankerRuntimeObservation":
        if self.pair_count != self.case_count * 30:
            raise ValueError(
                "M11 must score exactly 30 frozen RRF candidates per Case"
            )
        if not math.isfinite(self.scoring_seconds):
            raise ValueError("reranker scoring_seconds must be finite")
        if not math.isfinite(self.pairs_per_second):
            raise ValueError("reranker pairs_per_second must be finite")
        expected = self.pair_count / self.scoring_seconds
        if not math.isclose(
            self.pairs_per_second,
            expected,
            rel_tol=0,
            abs_tol=1e-6,
        ):
            raise ValueError(
                "reranker throughput conflicts with pair count and duration"
            )
        return self


class RerankerResultTrace(RerankerModel):
    rank: int = Field(ge=1, le=30)
    chunk_id: str
    reranker_score: float
    rrf_rank: int = Field(ge=1, le=30)
    rrf_score: float

    @model_validator(mode="after")
    def validate_scores(self) -> "RerankerResultTrace":
        if not math.isfinite(self.reranker_score):
            raise ValueError("reranker score must be finite")
        if not math.isfinite(self.rrf_score):
            raise ValueError("RRF source score must be finite")
        return self


class RerankerCaseEvaluation(RerankerModel):
    metrics: CaseRetrievalMetrics
    traces: tuple[RerankerResultTrace, ...] = Field(
        min_length=30,
        max_length=30,
    )

    @model_validator(mode="after")
    def validate_case(self) -> "RerankerCaseEvaluation":
        if len(self.metrics.results) != len(self.traces):
            raise ValueError("reranker metrics and traces differ in length")
        source_ranks: set[int] = set()
        for result, trace in zip(
            self.metrics.results,
            self.traces,
            strict=True,
        ):
            if (
                result.rank != trace.rank
                or result.chunk_id != trace.chunk_id
                or result.score != trace.reranker_score
            ):
                raise ValueError(
                    "reranker result conflicts with its provenance trace"
                )
            source_ranks.add(trace.rrf_rank)
        if source_ranks != set(range(1, 31)):
            raise ValueError(
                "reranker traces must preserve the complete RRF Top-30 pool"
            )
        return self


class RerankerSplitEvaluation(RerankerModel):
    split: Literal["development", "held_out"]
    metrics: AggregateRetrievalMetrics
    slices: tuple[RetrievalMetricSlice, ...]
    cases: tuple[RerankerCaseEvaluation, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_split(self) -> "RerankerSplitEvaluation":
        case_metrics = tuple(item.metrics for item in self.cases)
        if self.metrics != aggregate_case_metrics(case_metrics):
            raise ValueError(
                "reranker split metrics do not match Case results"
            )
        if self.slices != build_metric_slices(case_metrics):
            raise ValueError(
                "reranker split slices do not match Case results"
            )
        return self


class RerankerGateResult(RerankerModel):
    passed: bool
    held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    ndcg_at_10_delta_from_rrf: float = Field(ge=-1, le=1)
    failure_reasons: tuple[RerankerGateFailureReason, ...]

    @model_validator(mode="after")
    def validate_gate(self) -> "RerankerGateResult":
        if self.passed == bool(self.failure_reasons):
            raise ValueError("reranker gate pass state conflicts with failures")
        return self


class RerankerCandidateEvaluation(RerankerModel):
    candidate_id: str
    model_id: str
    model_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    tokenizer_revision: str = Field(pattern=MODEL_REVISION_PATTERN)
    candidate_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime: RerankerRuntimeIdentity
    observation: RerankerRuntimeObservation
    development: RerankerSplitEvaluation
    held_out: RerankerSplitEvaluation
    gate: RerankerGateResult

    @model_validator(mode="after")
    def validate_candidate(self) -> "RerankerCandidateEvaluation":
        if (
            self.development.split != "development"
            or self.held_out.split != "held_out"
        ):
            raise ValueError("reranker candidate splits are inconsistent")
        if (
            self.runtime.candidate_id != self.candidate_id
            or self.runtime.model_id != self.model_id
            or self.runtime.model_revision != self.model_revision
            or self.runtime.tokenizer_revision != self.tokenizer_revision
            or self.runtime.candidate_config_fingerprint
            != self.candidate_config_fingerprint
        ):
            raise ValueError(
                "reranker candidate conflicts with runtime identity"
            )
        if (
            self.observation.case_count
            != len(self.development.cases) + len(self.held_out.cases)
        ):
            raise ValueError(
                "reranker observation Case count conflicts with splits"
            )
        return self


class RerankerSelectionDecision(RerankerModel):
    status: RerankerSelectionStatus
    selected_candidate_id: str | None
    passing_candidate_ids: tuple[str, ...]
    ordered_candidate_ids: tuple[str, ...]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    rationale: str = Field(min_length=20, max_length=800)

    @model_validator(mode="after")
    def validate_decision(self) -> "RerankerSelectionDecision":
        if len(self.passing_candidate_ids) != len(
            set(self.passing_candidate_ids)
        ):
            raise ValueError("passing reranker IDs must be unique")
        if len(self.ordered_candidate_ids) != len(
            set(self.ordered_candidate_ids)
        ):
            raise ValueError("ordered reranker IDs must be unique")
        if not set(self.passing_candidate_ids).issubset(
            self.ordered_candidate_ids
        ):
            raise ValueError(
                "passing rerankers must belong to ordered candidates"
            )
        if self.status == "RERANKER_FOUNDATION_SELECTED":
            if (
                self.selected_candidate_id is None
                or self.selected_candidate_id
                not in self.passing_candidate_ids
            ):
                raise ValueError(
                    "selected reranker must reference a passing candidate"
                )
        elif self.selected_candidate_id is not None:
            raise ValueError(
                "no-selection decision cannot contain a candidate"
            )
        if (
            self.status == "NO_RERANKER_PASSED"
            and self.passing_candidate_ids
        ):
            raise ValueError(
                "no-reranker decision cannot contain passing candidates"
            )
        if (
            self.status == "TIED_NO_RERANKER_SELECTION"
            and len(self.passing_candidate_ids) < 2
        ):
            raise ValueError(
                "reranker tie requires at least two passing candidates"
            )
        return self


class RerankerSelectionReport(RerankerModel):
    schema_version: Literal["1.0"]
    report_id: Literal["reranker_selection_foundation"]
    report_version: Literal["reranker_selection_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    experiment_commit: str = Field(pattern=GIT_COMMIT_PATTERN)
    config_version: Literal["reranker-selection-onnx-int8-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    hybrid: RerankerHybridIdentity
    candidates: tuple[RerankerCandidateEvaluation, ...] = Field(
        min_length=2,
        max_length=2,
    )
    decision: RerankerSelectionDecision
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    final_test_available: Literal[False]
    adversarial_split_available: Literal[False]
    arbitrary_query_api_available: Literal[False]
    product_retrieval_available: Literal[False]
    context_compiler_available: Literal[False]
    answer_path_enabled: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "RerankerSelectionReport":
        candidate_ids = tuple(
            candidate.candidate_id for candidate in self.candidates
        )
        if candidate_ids != (
            "bge-reranker-v2-m3",
            "qwen3-reranker-0.6b",
        ):
            raise ValueError(
                "reranker reports must use canonical candidate order"
            )
        if self.decision.ordered_candidate_ids != candidate_ids:
            raise ValueError(
                "reranker decision order conflicts with reports"
            )
        if self.decision != select_reranker_candidate(self.candidates):
            raise ValueError(
                "reranker decision does not match candidate gates"
            )
        expected_run_id = build_reranker_selection_run_id(
            experiment_commit=self.experiment_commit,
            config_fingerprint=self.config_fingerprint,
            hybrid_report_fingerprint=self.hybrid.report_fingerprint,
            candidates=self.candidates,
        )
        if self.run_id != expected_run_id:
            raise ValueError(
                "reranker selection run_id does not match results"
            )
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_reranker_selection_report_bytes(self)
        ).hexdigest()


def load_reranker_selection_config(
    path: Path,
) -> RerankerSelectionConfig:
    return _load_bytes(
        path,
        label="reranker selection config",
        parser=parse_reranker_selection_config_bytes,
    )


def parse_reranker_selection_config_bytes(
    payload: bytes,
) -> RerankerSelectionConfig:
    return _parse_canonical_json_model(
        payload,
        RerankerSelectionConfig,
        "reranker selection config",
        canonical_reranker_selection_config_bytes,
    )


def canonical_reranker_selection_config_bytes(
    config: RerankerSelectionConfig,
) -> bytes:
    return _canonical_pretty_json_bytes(config)


def load_reranker_selection_report(
    path: Path,
) -> RerankerSelectionReport:
    return _load_bytes(
        path,
        label="reranker selection report",
        parser=parse_reranker_selection_report_bytes,
    )


def parse_reranker_selection_report_bytes(
    payload: bytes,
) -> RerankerSelectionReport:
    return _parse_canonical_json_model(
        payload,
        RerankerSelectionReport,
        "reranker selection report",
        canonical_reranker_selection_report_bytes,
    )


def canonical_reranker_selection_report_bytes(
    report: RerankerSelectionReport,
) -> bytes:
    return _canonical_pretty_json_bytes(report)


def rerank_rrf_candidates(
    source_results: tuple[RankedRetrievalResult, ...],
    *,
    scores: Sequence[float],
    score_precision_decimals: int,
    top_k: int,
) -> tuple[
    tuple[RankedRetrievalResult, ...],
    tuple[RerankerResultTrace, ...],
]:
    if len(source_results) != 30 or len(scores) != 30:
        raise ValueError(
            "M11 reranking requires the complete M10 RRF Top-30 pool"
        )
    if [item.rank for item in source_results] != list(range(1, 31)):
        raise ValueError("M10 RRF source ranks must be contiguous")
    if len({item.chunk_id for item in source_results}) != 30:
        raise ValueError("M10 RRF candidate Chunk IDs must be unique")
    if not 1 <= top_k <= 30:
        raise ValueError("reranker top_k must be between 1 and 30")

    scored: list[
        tuple[float, int, str, RankedRetrievalResult]
    ] = []
    for source, score in zip(source_results, scores, strict=True):
        numeric_score = float(score)
        if not math.isfinite(numeric_score):
            raise ValueError("reranker scores must be finite")
        scored.append(
            (
                round(numeric_score, score_precision_decimals),
                source.rank,
                source.chunk_id,
                source,
            )
        )
    ranked = sorted(
        scored,
        key=lambda item: (-item[0], item[1], item[2]),
    )[:top_k]
    results = tuple(
        RankedRetrievalResult(
            rank=rank,
            score=reranker_score,
            chunk_id=source.chunk_id,
            parent_chunk_id=source.parent_chunk_id,
            document_id=source.document_id,
            company_code=source.company_code,
            page_number=source.page_number,
            section_path=source.section_path,
            source_spans=source.source_spans,
            content_excerpt=source.content_excerpt,
        )
        for rank, (
            reranker_score,
            _,
            _,
            source,
        ) in enumerate(ranked, start=1)
    )
    traces = tuple(
        RerankerResultTrace(
            rank=rank,
            chunk_id=source.chunk_id,
            reranker_score=reranker_score,
            rrf_rank=source.rank,
            rrf_score=source.score,
        )
        for rank, (
            reranker_score,
            _,
            _,
            source,
        ) in enumerate(ranked, start=1)
    )
    return results, traces


def build_reranker_split_evaluation(
    *,
    split: Literal["development", "held_out"],
    cases: tuple[RerankerCaseEvaluation, ...],
) -> RerankerSplitEvaluation:
    metrics = tuple(item.metrics for item in cases)
    return RerankerSplitEvaluation(
        split=split,
        metrics=aggregate_case_metrics(metrics),
        slices=build_metric_slices(metrics),
        cases=cases,
    )


def evaluate_reranker_gate(
    *,
    policy: RerankerSelectionPolicy,
    baseline: AggregateRetrievalMetrics,
    held_out: RerankerSplitEvaluation,
    runtime_identity_verified: bool,
    truncated_input_count: int,
) -> RerankerGateResult:
    chinese = next(
        (
            item.metrics
            for item in held_out.slices
            if item.dimension == "language" and item.value == "zh-CN"
        ),
        None,
    )
    if chinese is None:
        raise ValueError(
            "reranker held-out result lacks a Chinese language slice"
        )
    failures: list[RerankerGateFailureReason] = []
    if held_out.metrics.recall_at_10 < baseline.recall_at_10:
        failures.append(
            "HELD_OUT_RECALL_AT_10_BELOW_RRF_BASELINE"
        )
    if held_out.metrics.ndcg_at_10 < baseline.ndcg_at_10:
        failures.append("HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE")
    if (
        held_out.metrics.zero_hit_case_count
        > policy.maximum_held_out_zero_hit_case_count
    ):
        failures.append(
            "HELD_OUT_ZERO_HIT_CASES_ABOVE_RRF_BASELINE"
        )
    hard_negative_rate = held_out.metrics.hard_negative_outrank_rate
    if (
        hard_negative_rate is None
        or hard_negative_rate
        > policy.maximum_held_out_hard_negative_outrank_rate
    ):
        failures.append(
            "HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_RRF_BASELINE"
        )
    if (
        chinese.recall_at_10
        < policy.minimum_held_out_zh_recall_at_10
    ):
        failures.append(
            "HELD_OUT_CHINESE_RECALL_AT_10_BELOW_BASELINE"
        )
    if not runtime_identity_verified:
        failures.append("RUNTIME_IDENTITY_NOT_VERIFIED")
    if truncated_input_count:
        failures.append("INPUT_TRUNCATION_DETECTED")
    return RerankerGateResult(
        passed=not failures,
        held_out_chinese_recall_at_10=chinese.recall_at_10,
        ndcg_at_10_delta_from_rrf=round(
            held_out.metrics.ndcg_at_10 - baseline.ndcg_at_10,
            6,
        ),
        failure_reasons=tuple(failures),
    )


def select_reranker_candidate(
    candidates: tuple[RerankerCandidateEvaluation, ...],
) -> RerankerSelectionDecision:
    passing = tuple(
        candidate for candidate in candidates if candidate.gate.passed
    )
    passing_ids = tuple(
        candidate.candidate_id for candidate in passing
    )
    ordered_ids = tuple(
        candidate.candidate_id for candidate in candidates
    )
    if not passing:
        return RerankerSelectionDecision(
            status="NO_RERANKER_PASSED",
            selected_candidate_id=None,
            passing_candidate_ids=(),
            ordered_candidate_ids=ordered_ids,
            production_approved=False,
            retrieval_quality_claimable=False,
            rationale=(
                "No reranker satisfied every pre-registered held-out "
                "non-regression and runtime gate."
            ),
        )
    scored = [
        (_selection_key(candidate), candidate)
        for candidate in passing
    ]
    best_key = max(key for key, _ in scored)
    winners = [
        candidate for key, candidate in scored if key == best_key
    ]
    if len(winners) != 1:
        return RerankerSelectionDecision(
            status="TIED_NO_RERANKER_SELECTION",
            selected_candidate_id=None,
            passing_candidate_ids=passing_ids,
            ordered_candidate_ids=ordered_ids,
            production_approved=False,
            retrieval_quality_claimable=False,
            rationale=(
                "Passing rerankers tied on every pre-registered quality and "
                "runtime tie breaker; candidate ID order was not used."
            ),
        )
    winner = winners[0]
    return RerankerSelectionDecision(
        status="RERANKER_FOUNDATION_SELECTED",
        selected_candidate_id=winner.candidate_id,
        passing_candidate_ids=passing_ids,
        ordered_candidate_ids=ordered_ids,
        production_approved=False,
        retrieval_quality_claimable=False,
        rationale=(
            "The selected reranker passed every M10-baseline gate and won "
            "by the pre-registered held-out metric ordering."
        ),
    )


def build_reranker_selection_run_id(
    *,
    experiment_commit: str,
    config_fingerprint: str,
    hybrid_report_fingerprint: str,
    candidates: tuple[RerankerCandidateEvaluation, ...],
) -> str:
    payload = {
        "candidates": [
            {
                "candidate_id": candidate.candidate_id,
                "runtime_fingerprint": (
                    candidate.runtime.runtime_fingerprint
                ),
                "splits": [
                    {
                        "cases": [
                            {
                                "case_id": item.metrics.case_id,
                                "ranked": [
                                    {
                                        "chunk_id": trace.chunk_id,
                                        "rank": trace.rank,
                                        "reranker_score": (
                                            trace.reranker_score
                                        ),
                                        "rrf_rank": trace.rrf_rank,
                                    }
                                    for trace in item.traces
                                ],
                            }
                            for item in split.cases
                        ],
                        "split": split.split,
                    }
                    for split in (
                        candidate.development,
                        candidate.held_out,
                    )
                ],
            }
            for candidate in candidates
        ],
        "config_fingerprint": config_fingerprint,
        "experiment_commit": experiment_commit,
        "hybrid_report_fingerprint": hybrid_report_fingerprint,
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def validate_reranker_config_hybrid_identity(
    config: RerankerSelectionConfig,
    *,
    hybrid_config: HybridRetrievalConfig,
    hybrid_report: HybridRetrievalFoundationReport,
) -> None:
    rrf_strategy = next(
        (
            strategy
            for strategy in hybrid_report.strategies
            if strategy.strategy == "rrf"
        ),
        None,
    )
    if rrf_strategy is None:
        raise RerankerSelectionIntegrityError(
            "M10 report lacks the RRF strategy"
        )
    if (
        config.hybrid.config_version != hybrid_config.config_version
        or config.hybrid.config_fingerprint != hybrid_config.fingerprint
        or config.hybrid.report_version != hybrid_report.report_version
        or config.hybrid.report_fingerprint != hybrid_report.fingerprint
        or config.hybrid.run_id != hybrid_report.run_id
        or config.hybrid.baseline_held_out != rrf_strategy.held_out
        or config.dataset.dataset_id
        != hybrid_config.dataset.dataset_id
        or config.dataset.dataset_version
        != hybrid_config.dataset.dataset_version
        or config.dataset.dataset_fingerprint
        != hybrid_config.dataset.dataset_fingerprint
        or config.corpus.corpus_id != hybrid_config.corpus.corpus_id
        or config.corpus.corpus_version
        != hybrid_config.corpus.corpus_version
        or config.corpus.corpus_fingerprint
        != hybrid_config.corpus.corpus_fingerprint
        or any(
            len(case.rrf.results) != config.hybrid.candidate_pool_size
            for case in hybrid_report.cases
        )
    ):
        raise RerankerSelectionIntegrityError(
            "M11 Config conflicts with the frozen M10 candidate pool"
        )


def validate_reranker_selection_report_config(
    report: RerankerSelectionReport,
    config: RerankerSelectionConfig,
    *,
    hybrid_config: HybridRetrievalConfig,
    hybrid_report: HybridRetrievalFoundationReport,
) -> None:
    validate_reranker_config_hybrid_identity(
        config,
        hybrid_config=hybrid_config,
        hybrid_report=hybrid_report,
    )
    if (
        report.config_version != config.config_version
        or report.config_fingerprint != config.fingerprint
        or report.dataset != config.dataset
        or report.corpus != config.corpus
        or report.hybrid != config.hybrid
        or report.production_approved
        or report.retrieval_quality_claimable
        or report.final_test_available
        or report.adversarial_split_available
        or report.arbitrary_query_api_available
        or report.product_retrieval_available
        or report.context_compiler_available
        or report.answer_path_enabled
    ):
        raise RerankerSelectionIntegrityError(
            "Reranker Report conflicts with Config identity or boundaries"
        )
    for candidate_config, candidate_report in zip(
        config.candidates,
        report.candidates,
        strict=True,
    ):
        if (
            candidate_report.candidate_id
            != candidate_config.candidate_id
            or candidate_report.model_id != candidate_config.model_id
            or candidate_report.model_revision
            != candidate_config.model_revision
            or candidate_report.tokenizer_revision
            != candidate_config.tokenizer_revision
            or candidate_report.candidate_config_fingerprint
            != candidate_config.fingerprint
            or candidate_report.runtime.execution_provider
            != config.runtime.execution_provider
            or candidate_report.runtime.quantization
            != config.runtime.quantization
            or candidate_report.observation.truncated_input_count != 0
        ):
            raise RerankerSelectionIntegrityError(
                f"Reranker Report conflicts for "
                f"{candidate_config.candidate_id}."
            )
        expected_gate = evaluate_reranker_gate(
            policy=config.selection_policy,
            baseline=config.hybrid.baseline_held_out,
            held_out=candidate_report.held_out,
            runtime_identity_verified=(
                candidate_report.runtime.runtime_identity_verified
            ),
            truncated_input_count=(
                candidate_report.observation.truncated_input_count
            ),
        )
        if candidate_report.gate != expected_gate:
            raise RerankerSelectionIntegrityError(
                f"Reranker gate drifted for "
                f"{candidate_config.candidate_id}."
            )
    if report.decision != select_reranker_candidate(report.candidates):
        raise RerankerSelectionIntegrityError(
            "Reranker decision drifted from candidate results"
        )


def _selection_key(
    candidate: RerankerCandidateEvaluation,
) -> tuple[float, float, float, float, float]:
    metrics = candidate.held_out.metrics
    hard_negative_rate = metrics.hard_negative_outrank_rate
    if hard_negative_rate is None:
        raise ValueError(
            "reranker held-out result lacks Hard Negative metrics"
        )
    return (
        metrics.ndcg_at_10,
        metrics.mrr,
        metrics.recall_at_5,
        -hard_negative_rate,
        -candidate.observation.scoring_seconds,
    )


def _load_bytes[ModelT: BaseModel](
    path: Path,
    *,
    label: str,
    parser: Callable[[bytes], ModelT],
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise RerankerSelectionError(
            f"{label.title()} {resolved} does not exist."
        )
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise RerankerSelectionError(
            f"{label.title()} {resolved} cannot be read."
        ) from error
    return parser(payload)


def _parse_canonical_json_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    label: str,
    serializer: Callable[[ModelT], bytes],
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise RerankerSelectionIntegrityError(
            f"{label.title()} does not satisfy schema 1.0."
        ) from error
    expected = serializer(model)
    if expected != payload:
        raise RerankerSelectionIntegrityError(
            f"{label.title()} bytes are valid JSON but are not canonical."
        )
    return model


def _canonical_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def _canonical_pretty_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()
