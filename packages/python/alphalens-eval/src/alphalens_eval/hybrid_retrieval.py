"""Frozen M10 BM25, Dense, and application-layer RRF contracts."""

import hashlib
import json
import math
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.indexing import SearchQueryFilters
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_eval.embedding_selection import (
    SelectionCorpusIdentity,
    SelectionDatasetIdentity,
)
from alphalens_eval.report import (
    AggregateRetrievalMetrics,
    CaseRetrievalMetrics,
    RetrievalMetricSlice,
    aggregate_case_metrics,
    build_metric_slices,
)
from alphalens_eval.retrieval import RankedRetrievalResult

SHA256_PATTERN = r"^[0-9a-f]{64}$"
GIT_COMMIT_PATTERN = r"^[0-9a-f]{40}$"
CASE_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"

RetrievalStrategy = Literal["bm25", "dense", "rrf"]
RrfSource = Literal["bm25", "dense"]
HybridGateFailure = Literal[
    "RRF_HELD_OUT_RECALL_BELOW_MINIMUM",
    "RRF_HELD_OUT_ZERO_HIT_ABOVE_MAXIMUM",
    "RRF_HELD_OUT_HARD_NEGATIVE_OUTRANK_ABOVE_MAXIMUM",
    "RRF_HELD_OUT_CHINESE_RECALL_BELOW_MINIMUM",
    "RRF_RECALL_BELOW_BEST_SINGLE_LANE",
]


class HybridRetrievalError(ValueError):
    """Raised when M10 Config or Report bytes cannot be trusted."""


class HybridRetrievalIntegrityError(HybridRetrievalError):
    """Raised when derived M10 identities or metrics drift."""


class HybridModel(BaseModel):
    """Base class for strict immutable M10 values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class HybridSelectionIdentity(HybridModel):
    config_version: Literal["embedding-model-selection-onnx-int8-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    report_version: Literal["embedding_model_selection_foundation_v1"]
    report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    run_id: str = Field(pattern=SHA256_PATTERN)


class HybridEmbeddingIdentity(HybridModel):
    config_version: Literal["qwen3-embedding-0.6b-foundation-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    candidate_id: Literal["qwen3-embedding-0.6b"]
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)


class HybridIndexIdentity(HybridModel):
    report_version: Literal["qwen_corpus_index_foundation_v1"]
    report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_version: Literal["elasticsearch-filings-foundation-v1"]
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_identity: str = Field(pattern=SHA256_PATTERN)
    index_name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,254}$")
    alias_name: Literal["alphalens_filings_foundation_current"]


class Bm25RetrievalConfig(HybridModel):
    adapter: Literal["elasticsearch_bm25"]
    analyzer: Literal["smartcn"]
    fields: tuple[
        Literal["contextualized_content^2"],
        Literal["content"],
    ]
    top_k: Literal[30]
    score_precision_decimals: Literal[12]


class DenseRetrievalConfig(HybridModel):
    adapter: Literal["elasticsearch_hnsw"]
    vector_field: Literal["dense_vector"]
    similarity: Literal["cosine"]
    dimensions: Literal[1024]
    top_k: Literal[30]
    num_candidates: Literal[100]
    score_precision_decimals: Literal[12]


class RrfRetrievalConfig(HybridModel):
    adapter: Literal["application_rrf"]
    rank_constant: Literal[60]
    bm25_weight: float = Field(gt=0)
    dense_weight: float = Field(gt=0)
    top_k: Literal[30]
    score_precision_decimals: Literal[12]
    tie_breaker: Literal["score_desc_chunk_id_asc"]

    @model_validator(mode="after")
    def validate_weights(self) -> "RrfRetrievalConfig":
        if self.bm25_weight != 1.0 or self.dense_weight != 1.0:
            raise ValueError("M10 RRF lane weights must remain exactly 1.0")
        return self


class HybridRetrievalGatePolicy(HybridModel):
    minimum_held_out_recall_at_10: float = Field(ge=0, le=1)
    maximum_held_out_zero_hit_case_count: int = Field(ge=0)
    maximum_held_out_hard_negative_outrank_rate: float = Field(ge=0, le=1)
    minimum_held_out_zh_recall_at_10: float = Field(ge=0, le=1)
    require_rrf_recall_at_10_gte_best_single_lane: Literal[True]


class HybridRetrievalBoundaries(HybridModel):
    frozen_dataset_replay_only: Literal[True]
    arbitrary_query_api_available: Literal[False]
    product_retrieval_available: Literal[False]
    answer_path_enabled: Literal[False]
    reranker_evaluated: Literal[False]
    temporal_resolution_applied: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]


class HybridRetrievalConfig(HybridModel):
    """Complete frozen M10 experiment configuration."""

    schema_version: Literal["1.0"]
    config_version: Literal["hybrid-retrieval-foundation-v1"]
    purpose: Literal["FOUNDATION_RETRIEVAL_EVAL"]
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    selection: HybridSelectionIdentity
    embedding: HybridEmbeddingIdentity
    index: HybridIndexIdentity
    query_normalization: Literal["nfkc_trim_collapse_whitespace_v1"]
    route: Literal["hybrid_retrieval_foundation"]
    bm25: Bm25RetrievalConfig
    dense: DenseRetrievalConfig
    rrf: RrfRetrievalConfig
    gate: HybridRetrievalGatePolicy
    boundaries: HybridRetrievalBoundaries

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_hybrid_retrieval_config_bytes(self)
        ).hexdigest()


class QueryBundle(HybridModel):
    """Deterministic user-visible query and hard-filter contract."""

    case_id: str = Field(pattern=CASE_ID_PATTERN)
    raw_query: str = Field(min_length=8, max_length=1_000)
    normalized_query: str = Field(min_length=8, max_length=1_000)
    language: Literal["en", "zh-CN"]
    query_type: Literal["amount", "fact", "explanation", "location", "comparison"]
    filters: SearchQueryFilters
    route: Literal["hybrid_retrieval_foundation"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_query_bundle(self) -> "QueryBundle":
        if self.raw_query != self.raw_query.strip():
            raise ValueError("raw query must be trimmed")
        if self.normalized_query != normalize_query(self.raw_query):
            raise ValueError("normalized query does not match normalization v1")
        return self


class RrfContribution(HybridModel):
    source: RrfSource
    source_rank: int = Field(ge=1)
    source_score: float
    weight: float = Field(gt=0)
    contribution: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_numbers(self) -> "RrfContribution":
        if not all(
            math.isfinite(value)
            for value in (
                self.source_score,
                self.weight,
                self.contribution,
            )
        ):
            raise ValueError("RRF contribution values must be finite")
        return self


class RrfResultTrace(HybridModel):
    rank: int = Field(ge=1)
    score: float = Field(gt=0)
    chunk_id: str
    contributions: tuple[RrfContribution, ...] = Field(
        min_length=1,
        max_length=2,
    )

    @model_validator(mode="after")
    def validate_trace(self) -> "RrfResultTrace":
        if not math.isfinite(self.score):
            raise ValueError("RRF score must be finite")
        sources = tuple(item.source for item in self.contributions)
        if len(sources) != len(set(sources)):
            raise ValueError("RRF result cannot repeat one source lane")
        if sources != tuple(
            source for source in ("bm25", "dense") if source in sources
        ):
            raise ValueError("RRF contributions must use canonical lane order")
        return self


class HybridCaseTiming(HybridModel):
    query_embedding_milliseconds: float = Field(ge=0)
    bm25_wall_milliseconds: float = Field(ge=0)
    bm25_engine_milliseconds: int = Field(ge=0)
    dense_wall_milliseconds: float = Field(ge=0)
    dense_engine_milliseconds: int = Field(ge=0)
    fusion_milliseconds: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_timings(self) -> "HybridCaseTiming":
        values = (
            self.query_embedding_milliseconds,
            self.bm25_wall_milliseconds,
            self.dense_wall_milliseconds,
            self.fusion_milliseconds,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("retrieval timings must be finite")
        return self


class HybridCaseEvaluation(HybridModel):
    query: QueryBundle
    query_token_count: int = Field(ge=1, le=1_024)
    bm25: CaseRetrievalMetrics
    dense: CaseRetrievalMetrics
    rrf: CaseRetrievalMetrics
    rrf_trace: tuple[RrfResultTrace, ...]
    timing: HybridCaseTiming

    @model_validator(mode="after")
    def validate_case(self) -> "HybridCaseEvaluation":
        cases = (self.bm25, self.dense, self.rrf)
        if any(
            case.case_id != self.query.case_id
            or case.question != self.query.raw_query
            or case.language != self.query.language
            or case.query_type != self.query.query_type
            for case in cases
        ):
            raise ValueError("M10 strategy Case identities must match QueryBundle")
        if len(self.rrf_trace) != len(self.rrf.results):
            raise ValueError("RRF trace count must match RRF results")
        for trace, result in zip(
            self.rrf_trace,
            self.rrf.results,
            strict=True,
        ):
            if (
                trace.rank != result.rank
                or trace.chunk_id != result.chunk_id
                or trace.score != result.score
            ):
                raise ValueError("RRF trace conflicts with ranked RRF result")
        return self


class HybridStrategyEvaluation(HybridModel):
    strategy: RetrievalStrategy
    aggregate: AggregateRetrievalMetrics
    development: AggregateRetrievalMetrics
    held_out: AggregateRetrievalMetrics
    slices: tuple[RetrievalMetricSlice, ...]
    development_slices: tuple[RetrievalMetricSlice, ...]
    held_out_slices: tuple[RetrievalMetricSlice, ...]


class HybridRetrievalGateResult(HybridModel):
    passed: bool
    better_single_lane: Literal["bm25", "dense"]
    better_single_lane_recall_at_10: float = Field(ge=0, le=1)
    rrf_held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    failure_reasons: tuple[HybridGateFailure, ...]

    @model_validator(mode="after")
    def validate_gate(self) -> "HybridRetrievalGateResult":
        if self.passed == bool(self.failure_reasons):
            raise ValueError("M10 gate pass state conflicts with failure reasons")
        return self


class HybridRetrievalDecision(HybridModel):
    status: Literal[
        "RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE",
        "RRF_FOUNDATION_RECORDED_WITH_FAILURES",
    ]
    recommended_strategy: Literal["rrf"] | None
    reranker_next: Literal[True]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    rationale: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_decision(self) -> "HybridRetrievalDecision":
        accepted = self.status == "RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE"
        if accepted != (self.recommended_strategy == "rrf"):
            raise ValueError("M10 decision status conflicts with recommendation")
        return self


class HybridRuntimeObservation(HybridModel):
    case_count: int = Field(ge=1)
    maximum_query_tokens: int = Field(ge=1, le=1_024)
    truncated_query_count: Literal[0]
    total_query_embedding_seconds: float = Field(ge=0)
    total_bm25_wall_seconds: float = Field(ge=0)
    total_dense_wall_seconds: float = Field(ge=0)
    total_fusion_seconds: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_observation(self) -> "HybridRuntimeObservation":
        values = (
            self.total_query_embedding_seconds,
            self.total_bm25_wall_seconds,
            self.total_dense_wall_seconds,
            self.total_fusion_seconds,
        )
        if not all(math.isfinite(value) for value in values):
            raise ValueError("M10 runtime observation must be finite")
        return self


class HybridRetrievalFoundationReport(HybridModel):
    """Canonical real-index retrieval report for the frozen temporal Dataset."""

    schema_version: Literal["1.0"]
    report_id: Literal["hybrid_retrieval_foundation"]
    report_version: Literal["hybrid_retrieval_foundation_v1"]
    run_id: str = Field(pattern=SHA256_PATTERN)
    executed_on: date
    experiment_commit: str = Field(pattern=GIT_COMMIT_PATTERN)
    config_version: Literal["hybrid-retrieval-foundation-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset: SelectionDatasetIdentity
    corpus: SelectionCorpusIdentity
    selection: HybridSelectionIdentity
    embedding: HybridEmbeddingIdentity
    index: HybridIndexIdentity
    cases: tuple[HybridCaseEvaluation, ...] = Field(min_length=1)
    strategies: tuple[
        HybridStrategyEvaluation,
        HybridStrategyEvaluation,
        HybridStrategyEvaluation,
    ]
    gate: HybridRetrievalGateResult
    decision: HybridRetrievalDecision
    observation: HybridRuntimeObservation
    real_index_retrieval_evaluated: Literal[True]
    hybrid_retrieval_evaluated: Literal[True]
    rrf_evaluated: Literal[True]
    debug_replay_available: Literal[True]
    live_query_api_available: Literal[False]
    answer_path_enabled: Literal[False]
    reranker_evaluated: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "HybridRetrievalFoundationReport":
        if tuple(strategy.strategy for strategy in self.strategies) != (
            "bm25",
            "dense",
            "rrf",
        ):
            raise ValueError("M10 strategies must use canonical lane order")
        if len({case.query.case_id for case in self.cases}) != len(self.cases):
            raise ValueError("M10 report Case IDs must be unique")
        expected_strategies = build_strategy_evaluations(self.cases)
        if self.strategies != expected_strategies:
            raise ValueError("M10 strategy metrics drifted from Case results")
        if self.observation.case_count != len(self.cases):
            raise ValueError("M10 observation case count drifted")
        if self.observation.maximum_query_tokens != max(
            case.query_token_count for case in self.cases
        ):
            raise ValueError("M10 maximum query token observation drifted")
        expected_run_id = build_hybrid_retrieval_run_id(
            experiment_commit=self.experiment_commit,
            config_fingerprint=self.config_fingerprint,
            dataset_fingerprint=self.dataset.dataset_fingerprint,
            corpus_fingerprint=self.corpus.corpus_fingerprint,
            index_identity=self.index.index_identity,
            cases=self.cases,
        )
        if self.run_id != expected_run_id:
            raise ValueError("M10 run ID conflicts with ranked outputs")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_hybrid_retrieval_report_bytes(self)
        ).hexdigest()


def normalize_query(question: str) -> str:
    """Normalize one query without semantic rewriting or translation."""

    import unicodedata

    return " ".join(unicodedata.normalize("NFKC", question).strip().split())


def build_query_bundle(
    *,
    case_id: str,
    question: str,
    language: Literal["en", "zh-CN"],
    query_type: Literal[
        "amount",
        "fact",
        "explanation",
        "location",
        "comparison",
    ],
    company_codes: Sequence[str],
    config: HybridRetrievalConfig,
) -> QueryBundle:
    return QueryBundle(
        case_id=case_id,
        raw_query=question,
        normalized_query=normalize_query(question),
        language=language,
        query_type=query_type,
        filters=SearchQueryFilters(company_codes=tuple(company_codes)),
        route=config.route,
        config_fingerprint=config.fingerprint,
    )


def fuse_rrf(
    *,
    bm25_results: tuple[RankedRetrievalResult, ...],
    dense_results: tuple[RankedRetrievalResult, ...],
    config: RrfRetrievalConfig,
) -> tuple[
    tuple[RankedRetrievalResult, ...],
    tuple[RrfResultTrace, ...],
]:
    """Fuse two deterministic rankings and retain every contribution."""

    by_chunk: dict[
        str,
        tuple[RankedRetrievalResult, list[RrfContribution]],
    ] = {}
    lanes: tuple[
        tuple[
            RrfSource,
            float,
            tuple[RankedRetrievalResult, ...],
        ],
        ...,
    ] = (
        ("bm25", config.bm25_weight, bm25_results),
        ("dense", config.dense_weight, dense_results),
    )
    for source, weight, results in lanes:
        for result in results:
            contribution = round(
                weight / (config.rank_constant + result.rank),
                config.score_precision_decimals,
            )
            existing = by_chunk.get(result.chunk_id)
            if existing is None:
                canonical_result = result
                contribution_list: list[RrfContribution] = []
                by_chunk[result.chunk_id] = (
                    canonical_result,
                    contribution_list,
                )
            else:
                canonical_result, contribution_list = existing
                _require_same_result_identity(canonical_result, result)
            contribution_list.append(
                RrfContribution(
                    source=source,
                    source_rank=result.rank,
                    source_score=result.score,
                    weight=weight,
                    contribution=contribution,
                )
            )

    scored: list[
        tuple[
            float,
            str,
            RankedRetrievalResult,
            tuple[RrfContribution, ...],
        ]
    ] = []
    for chunk_id, (result, contributions) in by_chunk.items():
        ordered_contributions = tuple(
            sorted(
                contributions,
                key=lambda item: 0 if item.source == "bm25" else 1,
            )
        )
        score = round(
            math.fsum(
                contribution.contribution
                for contribution in ordered_contributions
            ),
            config.score_precision_decimals,
        )
        scored.append(
            (
                score,
                chunk_id,
                result,
                ordered_contributions,
            )
        )
    scored.sort(key=lambda item: (-item[0], item[1]))

    fused_results: list[RankedRetrievalResult] = []
    traces: list[RrfResultTrace] = []
    for rank, (
        score,
        _,
        source_result,
        trace_contributions,
    ) in enumerate(
        scored[: config.top_k],
        start=1,
    ):
        payload = source_result.model_dump(mode="python")
        payload.update({"rank": rank, "score": score})
        fused = RankedRetrievalResult.model_validate(payload)
        fused_results.append(fused)
        traces.append(
            RrfResultTrace(
                rank=rank,
                score=score,
                chunk_id=fused.chunk_id,
                contributions=trace_contributions,
            )
        )
    return tuple(fused_results), tuple(traces)


def build_strategy_evaluations(
    cases: tuple[HybridCaseEvaluation, ...],
) -> tuple[
    HybridStrategyEvaluation,
    HybridStrategyEvaluation,
    HybridStrategyEvaluation,
]:
    result: list[HybridStrategyEvaluation] = []
    for strategy in ("bm25", "dense", "rrf"):
        strategy_cases = tuple(getattr(case, strategy) for case in cases)
        development_cases = tuple(
            metrics
            for case, metrics in zip(cases, strategy_cases, strict=True)
            if _case_split(case) == "development"
        )
        held_out_cases = tuple(
            metrics
            for case, metrics in zip(cases, strategy_cases, strict=True)
            if _case_split(case) == "held_out"
        )
        if not development_cases or not held_out_cases:
            raise ValueError("M10 requires development and held-out Cases")
        result.append(
            HybridStrategyEvaluation(
                strategy=strategy,
                aggregate=aggregate_case_metrics(strategy_cases),
                development=aggregate_case_metrics(development_cases),
                held_out=aggregate_case_metrics(held_out_cases),
                slices=build_metric_slices(strategy_cases),
                development_slices=build_metric_slices(
                    development_cases
                ),
                held_out_slices=build_metric_slices(held_out_cases),
            )
        )
    return tuple(result)  # type: ignore[return-value]


def evaluate_hybrid_gate(
    *,
    config: HybridRetrievalConfig,
    strategies: tuple[
        HybridStrategyEvaluation,
        HybridStrategyEvaluation,
        HybridStrategyEvaluation,
    ],
) -> HybridRetrievalGateResult:
    by_strategy = {strategy.strategy: strategy for strategy in strategies}
    bm25 = by_strategy["bm25"].held_out
    dense = by_strategy["dense"].held_out
    rrf = by_strategy["rrf"]
    better_single_lane = max(
        ("bm25", "dense"),
        key=lambda strategy: (
            by_strategy[strategy].held_out.recall_at_10,
            by_strategy[strategy].held_out.ndcg_at_10,
            by_strategy[strategy].held_out.mrr,
            1 if strategy == "dense" else 0,
        ),
    )
    better_single_metrics = (
        bm25 if better_single_lane == "bm25" else dense
    )
    chinese_slice = next(
        (
            item.metrics
            for item in rrf.held_out_slices
            if item.dimension == "language" and item.value == "zh-CN"
        ),
        None,
    )
    if chinese_slice is None:
        raise ValueError("M10 held-out RRF result is missing Chinese slice")
    hard_negative_rate = rrf.held_out.hard_negative_outrank_rate
    failures: list[HybridGateFailure] = []
    if rrf.held_out.recall_at_10 < config.gate.minimum_held_out_recall_at_10:
        failures.append("RRF_HELD_OUT_RECALL_BELOW_MINIMUM")
    if (
        rrf.held_out.zero_hit_case_count
        > config.gate.maximum_held_out_zero_hit_case_count
    ):
        failures.append("RRF_HELD_OUT_ZERO_HIT_ABOVE_MAXIMUM")
    if (
        hard_negative_rate is None
        or hard_negative_rate
        > config.gate.maximum_held_out_hard_negative_outrank_rate
    ):
        failures.append(
            "RRF_HELD_OUT_HARD_NEGATIVE_OUTRANK_ABOVE_MAXIMUM"
        )
    if (
        chinese_slice.recall_at_10
        < config.gate.minimum_held_out_zh_recall_at_10
    ):
        failures.append("RRF_HELD_OUT_CHINESE_RECALL_BELOW_MINIMUM")
    if (
        config.gate.require_rrf_recall_at_10_gte_best_single_lane
        and rrf.held_out.recall_at_10
        < better_single_metrics.recall_at_10
    ):
        failures.append("RRF_RECALL_BELOW_BEST_SINGLE_LANE")
    return HybridRetrievalGateResult(
        passed=not failures,
        better_single_lane=better_single_lane,
        better_single_lane_recall_at_10=(
            better_single_metrics.recall_at_10
        ),
        rrf_held_out_chinese_recall_at_10=chinese_slice.recall_at_10,
        failure_reasons=tuple(failures),
    )


def build_hybrid_decision(
    gate: HybridRetrievalGateResult,
) -> HybridRetrievalDecision:
    if gate.passed:
        return HybridRetrievalDecision(
            status="RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE",
            recommended_strategy="rrf",
            reranker_next=True,
            production_approved=False,
            retrieval_quality_claimable=False,
            rationale=(
                "RRF passed every pre-registered M10 held-out gate.",
                "The result authorizes a later reranker experiment, not a "
                "production answer path.",
            ),
        )
    return HybridRetrievalDecision(
        status="RRF_FOUNDATION_RECORDED_WITH_FAILURES",
        recommended_strategy=None,
        reranker_next=True,
        production_approved=False,
        retrieval_quality_claimable=False,
        rationale=(
            "RRF did not satisfy every pre-registered M10 held-out gate.",
            "The measured failure is retained without tuning on held-out labels.",
        ),
    )


def build_hybrid_retrieval_run_id(
    *,
    experiment_commit: str,
    config_fingerprint: str,
    dataset_fingerprint: str,
    corpus_fingerprint: str,
    index_identity: str,
    cases: tuple[HybridCaseEvaluation, ...],
) -> str:
    payload = {
        "cases": [
            {
                "case_id": case.query.case_id,
                "query": case.query.model_dump(mode="json"),
                "query_token_count": case.query_token_count,
                "rankings": {
                    strategy: [
                        result.model_dump(mode="json")
                        for result in getattr(case, strategy).results
                    ]
                    for strategy in ("bm25", "dense", "rrf")
                },
                "rrf_trace": [
                    trace.model_dump(mode="json")
                    for trace in case.rrf_trace
                ],
            }
            for case in cases
        ],
        "config_fingerprint": config_fingerprint,
        "corpus_fingerprint": corpus_fingerprint,
        "dataset_fingerprint": dataset_fingerprint,
        "experiment_commit": experiment_commit,
        "index_identity": index_identity,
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


def load_hybrid_retrieval_config(path: Path) -> HybridRetrievalConfig:
    return _load_json_model(
        path,
        HybridRetrievalConfig,
        "M10 retrieval config",
    )


def canonical_hybrid_retrieval_config_bytes(
    config: HybridRetrievalConfig,
) -> bytes:
    return _canonical_compact_json_bytes(config)


def load_hybrid_retrieval_report(
    path: Path,
) -> HybridRetrievalFoundationReport:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise HybridRetrievalIntegrityError(
            f"M10 retrieval report {resolved} does not exist."
        )
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise HybridRetrievalIntegrityError(
            f"M10 retrieval report {resolved} cannot be read."
        ) from error
    return parse_hybrid_retrieval_report_bytes(payload)


def parse_hybrid_retrieval_report_bytes(
    payload: bytes,
) -> HybridRetrievalFoundationReport:
    try:
        report = HybridRetrievalFoundationReport.model_validate_json(payload)
    except ValidationError as error:
        raise HybridRetrievalIntegrityError(
            "M10 retrieval report does not satisfy schema 1.0."
        ) from error
    if canonical_hybrid_retrieval_report_bytes(report) != payload:
        raise HybridRetrievalIntegrityError(
            "M10 retrieval report bytes are not canonical."
        )
    return report


def canonical_hybrid_retrieval_report_bytes(
    report: HybridRetrievalFoundationReport,
) -> bytes:
    return _canonical_pretty_json_bytes(report)


def validate_hybrid_retrieval_report_config(
    report: HybridRetrievalFoundationReport,
    config: HybridRetrievalConfig,
) -> None:
    if (
        report.config_version != config.config_version
        or report.config_fingerprint != config.fingerprint
        or report.dataset != config.dataset
        or report.corpus != config.corpus
        or report.selection != config.selection
        or report.embedding != config.embedding
        or report.index != config.index
        or any(
            case.query.config_fingerprint != config.fingerprint
            or case.query.route != config.route
            for case in report.cases
        )
    ):
        raise HybridRetrievalIntegrityError(
            "M10 report conflicts with the frozen retrieval Config."
        )
    expected_gate = evaluate_hybrid_gate(
        config=config,
        strategies=report.strategies,
    )
    if report.gate != expected_gate:
        raise HybridRetrievalIntegrityError(
            "M10 report gate drifted from committed metrics."
        )
    if report.decision != build_hybrid_decision(expected_gate):
        raise HybridRetrievalIntegrityError(
            "M10 report decision drifted from the pre-registered gate."
        )


def validate_rrf_case(
    case: HybridCaseEvaluation,
    *,
    config: HybridRetrievalConfig,
) -> None:
    expected_results, expected_trace = fuse_rrf(
        bm25_results=case.bm25.results,
        dense_results=case.dense.results,
        config=config.rrf,
    )
    if case.rrf.results != expected_results or case.rrf_trace != expected_trace:
        raise HybridRetrievalIntegrityError(
            f"M10 RRF trace drifted for Case {case.query.case_id!r}."
        )


def _case_split(
    case: HybridCaseEvaluation,
) -> Literal["development", "held_out"]:
    if case.query.filters.company_codes == ("AAPL",):
        return "development"
    if case.query.filters.company_codes == ("NVDA",):
        return "held_out"
    raise ValueError(
        "M10 foundation split must remain company-isolated AAPL/NVDA"
    )


def _require_same_result_identity(
    left: RankedRetrievalResult,
    right: RankedRetrievalResult,
) -> None:
    left_payload = left.model_dump(
        mode="python",
        exclude={"rank", "score"},
    )
    right_payload = right.model_dump(
        mode="python",
        exclude={"rank", "score"},
    )
    if left_payload != right_payload:
        raise ValueError(
            f"Retrieval lanes disagree on metadata for {left.chunk_id!r}"
        )


def _load_json_model[ModelT: BaseModel](
    path: Path,
    model_type: type[ModelT],
    label: str,
) -> ModelT:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise HybridRetrievalError(f"{label} {resolved} does not exist.")
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
        return model_type.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise HybridRetrievalError(
            f"{label} {resolved} is not valid schema 1.0 JSON."
        ) from error


def _canonical_compact_json_bytes(model: BaseModel) -> bytes:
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
