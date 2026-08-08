"""M22 final-corpus BM25, Dense, RRF, ranking metrics, and report contracts."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from alphalens_eval.final_corpus import (
    FinalEvalCategory,
    FinalEvalSplit,
    FinalEvidenceReference,
    FinalHardNegativeReference,
)

SHA256_PATTERN = r"^[0-9a-f]{64}$"
FinalRetrievalStrategy = Literal["bm25", "dense", "rrf"]
FinalRetrievalRunScope = Literal["smoke", "acceptance", "final"]
FinalQueryPlan = Literal["single_document", "temporal_endpoint_balanced"]
FinalFusionProfile = Literal[
    "single_document_lexical_primary",
    "temporal_lexical_primary",
    "correction_balanced",
]


class FinalRetrievalIntegrityError(RuntimeError):
    """Raised when one final retrieval artifact or metric identity drifts."""


class FinalRetrievalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FinalBm25Policy(FinalRetrievalModel):
    fields: tuple[str, ...] = Field(min_length=1)
    top_k: Literal[30]
    score_precision_decimals: int = Field(ge=0, le=12)


class FinalDensePolicy(FinalRetrievalModel):
    vector_field: Literal["dense_vector"]
    dimensions: Literal[1024]
    top_k: Literal[30]
    num_candidates: int = Field(ge=30, le=1_000)
    score_precision_decimals: int = Field(ge=0, le=12)


class FinalRrfWeightProfile(FinalRetrievalModel):
    bm25_weight: float = Field(gt=0, le=10)
    dense_weight: float = Field(gt=0, le=10)


class FinalRrfProfiles(FinalRetrievalModel):
    single_document_lexical_primary: FinalRrfWeightProfile
    temporal_lexical_primary: FinalRrfWeightProfile
    correction_balanced: FinalRrfWeightProfile

    @model_validator(mode="after")
    def validate_frozen_profiles(self) -> FinalRrfProfiles:
        actual = {
            "single_document_lexical_primary": (
                self.single_document_lexical_primary.bm25_weight,
                self.single_document_lexical_primary.dense_weight,
            ),
            "temporal_lexical_primary": (
                self.temporal_lexical_primary.bm25_weight,
                self.temporal_lexical_primary.dense_weight,
            ),
            "correction_balanced": (
                self.correction_balanced.bm25_weight,
                self.correction_balanced.dense_weight,
            ),
        }
        expected = {
            "single_document_lexical_primary": (4.0, 1.0),
            "temporal_lexical_primary": (1.5, 1.0),
            "correction_balanced": (1.0, 1.0),
        }
        if actual != expected:
            raise ValueError("Final RRF profile weights have drifted.")
        return self


class FinalRrfPolicy(FinalRetrievalModel):
    fusion_version: Literal["metadata-profiled-weighted-rrf-v1"]
    rank_constant: int = Field(ge=1, le=1_000)
    profiles: FinalRrfProfiles
    top_k: Literal[30]


class FinalQueryPolicy(FinalRetrievalModel):
    strip_case_identifier_suffix: Literal[True]
    apply_company_filter: Literal[True]
    apply_as_of_filter: Literal[True]
    apply_exact_document_filter: Literal[True]
    bilingual_expansion_version: Literal["zh-en-finance-v1"]
    temporal_endpoint_query_count: Literal[2]
    temporal_query_fusion: Literal["balanced-rrf-v1"]
    maximum_query_tokens: Literal[1024]


class FinalExecutionPolicy(FinalRetrievalModel):
    eligible_case_policy: Literal["required_evidence_nonempty"]
    expected_eligible_case_count: Literal[159]
    expected_smoke_case_count: Literal[17]
    expected_acceptance_case_count: Literal[144]
    expected_final_holdback_case_count: Literal[15]
    final_holdback_atomic: Literal[True]
    final_holdback_tuning_forbidden: Literal[True]


class FinalRetrievalQualityPolicy(FinalRetrievalModel):
    minimum_smoke_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_acceptance_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_held_out_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_adversarial_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_chinese_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_temporal_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_correction_rrf_recall_at_10: float = Field(ge=0, le=1)
    minimum_final_test_rrf_recall_at_10: float = Field(ge=0, le=1)
    maximum_rrf_zero_hit_case_count: Literal[0]
    maximum_hard_negative_outrank_rate: float = Field(ge=0, le=1)
    require_rrf_gte_best_lane_all: Literal[True]
    require_rrf_gte_best_lane_held_out: Literal[True]

    @model_validator(mode="after")
    def validate_frozen_quality_policy(self) -> FinalRetrievalQualityPolicy:
        actual = self.model_dump(mode="python")
        expected = {
            "minimum_smoke_rrf_recall_at_10": 1.0,
            "minimum_acceptance_rrf_recall_at_10": 0.9,
            "minimum_held_out_rrf_recall_at_10": 0.95,
            "minimum_adversarial_rrf_recall_at_10": 0.5,
            "minimum_chinese_rrf_recall_at_10": 0.9,
            "minimum_temporal_rrf_recall_at_10": 0.8,
            "minimum_correction_rrf_recall_at_10": 0.5,
            "minimum_final_test_rrf_recall_at_10": 0.9,
            "maximum_rrf_zero_hit_case_count": 0,
            "maximum_hard_negative_outrank_rate": 0.0,
            "require_rrf_gte_best_lane_all": True,
            "require_rrf_gte_best_lane_held_out": True,
        }
        if actual != expected:
            raise ValueError("Final retrieval quality thresholds have drifted.")
        return self


class FinalRetrievalConfig(FinalRetrievalModel):
    schema_version: Literal["1.0"]
    config_version: Literal["final-retrieval-v1"]
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    final_embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    final_index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    alias_name: Literal["alphalens_final_corpus_current"]
    bm25: FinalBm25Policy
    dense: FinalDensePolicy
    rrf: FinalRrfPolicy
    query: FinalQueryPolicy
    execution: FinalExecutionPolicy
    quality: FinalRetrievalQualityPolicy
    reranker_enabled: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_final_retrieval_config_bytes(self)).hexdigest()


class FinalRetrievalHit(FinalRetrievalModel):
    rank: int = Field(ge=1, le=30)
    score: float
    chunk_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    page_number: int = Field(ge=1)
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    content_excerpt: str = Field(min_length=1, max_length=320)

    @model_validator(mode="after")
    def validate_hit(self) -> FinalRetrievalHit:
        if not math.isfinite(self.score):
            raise ValueError("Final retrieval score must be finite.")
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("Final retrieval company code must be uppercase.")
        if len(self.source_block_ids) != len(set(self.source_block_ids)):
            raise ValueError("Final retrieval source Block IDs must be unique.")
        return self


class FinalCaseRankingMetrics(FinalRetrievalModel):
    evidence_recall_at_5: float = Field(ge=0, le=1)
    evidence_recall_at_10: float = Field(ge=0, le=1)
    reciprocal_rank: float = Field(ge=0, le=1)
    ndcg_at_10: float = Field(ge=0, le=1)
    zero_hit: bool
    first_relevant_rank: int | None = Field(default=None, ge=1, le=30)
    hard_negative_outrank: bool | None
    covered_evidence_ids_at_10: tuple[str, ...]

    @model_validator(mode="after")
    def validate_metrics(self) -> FinalCaseRankingMetrics:
        if self.zero_hit != (self.first_relevant_rank is None):
            raise ValueError("Final zero-hit state conflicts with first relevant rank.")
        if self.reciprocal_rank == 0 and self.first_relevant_rank is not None:
            raise ValueError("Final reciprocal rank conflicts with first relevant rank.")
        if self.reciprocal_rank > 0 and self.first_relevant_rank is None:
            raise ValueError("Final reciprocal rank requires a relevant result.")
        return self


class FinalStrategyCaseResult(FinalRetrievalModel):
    strategy: FinalRetrievalStrategy
    engine_took_milliseconds: int = Field(ge=0)
    wall_milliseconds: float = Field(ge=0)
    results: tuple[FinalRetrievalHit, ...] = Field(max_length=30)
    metrics: FinalCaseRankingMetrics

    @model_validator(mode="after")
    def validate_results(self) -> FinalStrategyCaseResult:
        if tuple(value.rank for value in self.results) != tuple(
            range(1, len(self.results) + 1)
        ):
            raise ValueError("Final retrieval ranks must be contiguous.")
        if len({value.chunk_id for value in self.results}) != len(self.results):
            raise ValueError("Final retrieval results cannot repeat a Child ID.")
        return self


class FinalRetrievalCaseResult(FinalRetrievalModel):
    case_id: str
    category: FinalEvalCategory
    split: FinalEvalSplit
    language: Literal["en", "zh-CN"]
    question: str = Field(min_length=1)
    query_plan: FinalQueryPlan
    fusion_profile: FinalFusionProfile
    retrieval_queries: tuple[str, ...] = Field(min_length=1, max_length=2)
    filter_document_ids: tuple[str, ...] = Field(min_length=1, max_length=2)
    query_count: int = Field(ge=1, le=2)
    company_codes: tuple[str, ...] = Field(min_length=1)
    required_evidence_ids: tuple[str, ...] = Field(min_length=1)
    hard_negative_ids: tuple[str, ...]
    query_token_count: int = Field(ge=1, le=1024)
    query_embedding_milliseconds: float = Field(ge=0)
    bm25: FinalStrategyCaseResult
    dense: FinalStrategyCaseResult
    rrf: FinalStrategyCaseResult

    @model_validator(mode="after")
    def validate_case(self) -> FinalRetrievalCaseResult:
        strategies = (self.bm25, self.dense, self.rrf)
        if tuple(value.strategy for value in strategies) != ("bm25", "dense", "rrf"):
            raise ValueError("Final retrieval Case requires BM25, Dense, and RRF in order.")
        if len(self.required_evidence_ids) != len(set(self.required_evidence_ids)):
            raise ValueError("Final required Evidence IDs must be unique.")
        if self.query_count != len(self.retrieval_queries):
            raise ValueError("Final retrieval query count has drifted.")
        if len(self.retrieval_queries) != len(set(self.retrieval_queries)):
            raise ValueError("Final retrieval queries must be unique.")
        if len(self.filter_document_ids) != len(set(self.filter_document_ids)):
            raise ValueError("Final retrieval document filters must be unique.")
        if self.query_plan == "single_document" and (
            self.query_count != 1 or len(self.filter_document_ids) != 1
        ):
            raise ValueError("Single-document retrieval requires one query and document.")
        if self.query_plan == "temporal_endpoint_balanced" and (
            self.query_count != 2 or len(self.filter_document_ids) != 2
        ):
            raise ValueError("Temporal retrieval requires two endpoint queries/documents.")
        if (
            self.fusion_profile == "single_document_lexical_primary"
            and self.query_plan != "single_document"
        ):
            raise ValueError("Single-document fusion requires a single-document query plan.")
        if (
            self.fusion_profile == "temporal_lexical_primary"
            and self.query_plan != "temporal_endpoint_balanced"
        ):
            raise ValueError("Temporal fusion requires a temporal query plan.")
        return self


class FinalStrategyAggregate(FinalRetrievalModel):
    strategy: FinalRetrievalStrategy
    split: Literal["all", "development", "held_out", "final_test", "adversarial"]
    case_count: int = Field(ge=1)
    evidence_recall_at_5: float = Field(ge=0, le=1)
    evidence_recall_at_10: float = Field(ge=0, le=1)
    mrr: float = Field(ge=0, le=1)
    ndcg_at_10: float = Field(ge=0, le=1)
    zero_hit_case_count: int = Field(ge=0)
    hard_negative_case_count: int = Field(ge=0)
    hard_negative_outrank_rate: float | None = Field(default=None, ge=0, le=1)
    p50_wall_milliseconds: float = Field(ge=0)
    p95_wall_milliseconds: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_aggregate(self) -> FinalStrategyAggregate:
        if self.zero_hit_case_count > self.case_count:
            raise ValueError("Final zero-hit count cannot exceed Case count.")
        if self.hard_negative_case_count == 0:
            if self.hard_negative_outrank_rate is not None:
                raise ValueError("Hard-negative rate requires hard-negative Cases.")
        elif self.hard_negative_outrank_rate is None:
            raise ValueError("Hard-negative Cases require an outrank rate.")
        if self.p50_wall_milliseconds > self.p95_wall_milliseconds:
            raise ValueError("Final p50 cannot exceed p95.")
        return self


class FinalRetrievalQualityGateResult(FinalRetrievalModel):
    scope: FinalRetrievalRunScope
    passed: bool
    all_rrf_recall_at_10: float = Field(ge=0, le=1)
    held_out_rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    adversarial_rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    chinese_rrf_recall_at_10: float = Field(ge=0, le=1)
    temporal_rrf_recall_at_10: float = Field(ge=0, le=1)
    correction_rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    final_test_rrf_recall_at_10: float | None = Field(default=None, ge=0, le=1)
    rrf_zero_hit_case_count: int = Field(ge=0)
    hard_negative_case_count: int = Field(ge=0)
    hard_negative_outrank_rate: float | None = Field(default=None, ge=0, le=1)
    rrf_gte_best_lane_all: bool
    rrf_gte_best_lane_held_out: bool | None
    failure_codes: tuple[str, ...]

    @model_validator(mode="after")
    def validate_gate(self) -> FinalRetrievalQualityGateResult:
        if self.passed != (not self.failure_codes):
            raise ValueError("Final retrieval gate pass state conflicts with failures.")
        if self.hard_negative_case_count == 0:
            if self.hard_negative_outrank_rate is not None:
                raise ValueError("Hard-negative rate requires hard-negative Cases.")
        elif self.hard_negative_outrank_rate is None:
            raise ValueError("Hard-negative Cases require an outrank rate.")
        if self.scope == "final" and self.final_test_rrf_recall_at_10 is None:
            raise ValueError("Final retrieval gate requires a final-test observation.")
        if self.scope != "final" and self.final_test_rrf_recall_at_10 is not None:
            raise ValueError("Non-final retrieval gate cannot expose final-test quality.")
        return self


class FinalRetrievalReport(FinalRetrievalModel):
    schema_version: Literal["1.0"]
    report_id: Literal["alphalens_final_retrieval"]
    report_version: Literal["alphalens_final_retrieval_v1"]
    run_scope: FinalRetrievalRunScope
    executed_on: date
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    config_version: Literal["final-retrieval-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_manifest_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_identity: str
    index_name: str
    alias_name: Literal["alphalens_final_corpus_current"]
    cases: tuple[FinalRetrievalCaseResult, ...] = Field(min_length=1)
    aggregates: tuple[FinalStrategyAggregate, ...] = Field(min_length=3)
    selected_case_ids: tuple[str, ...] = Field(min_length=1)
    case_selection_fingerprint: str = Field(pattern=SHA256_PATTERN)
    smoke_case_ids: tuple[str, ...] = Field(min_length=1)
    final_holdback_case_ids: tuple[str, ...] = Field(min_length=1)
    eligible_final_holdback_case_ids: tuple[str, ...] = Field(min_length=1)
    final_holdback_executed: bool
    thresholds_frozen_before_final: bool
    quality_gate: FinalRetrievalQualityGateResult
    reranker_enabled: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def run_id(self) -> str:
        return hashlib.sha256(canonical_final_retrieval_report_bytes(self)).hexdigest()

    @model_validator(mode="after")
    def validate_report(self) -> FinalRetrievalReport:
        case_ids = tuple(value.case_id for value in self.cases)
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Final retrieval report Case IDs must be unique.")
        if case_ids != self.selected_case_ids:
            raise ValueError("Final retrieval selected Case IDs drifted from results.")
        if (
            build_final_case_selection_fingerprint(case_ids)
            != self.case_selection_fingerprint
        ):
            raise ValueError("Final retrieval Case-selection fingerprint drifted.")
        actual_final = {value.case_id for value in self.cases if value.split == "final_test"}
        sealed_final = set(self.final_holdback_case_ids)
        eligible_final = set(self.eligible_final_holdback_case_ids)
        if not eligible_final.issubset(sealed_final):
            raise ValueError("Eligible final retrieval Cases must belong to the seal.")
        if self.final_holdback_executed != (self.run_scope == "final"):
            raise ValueError("Final holdback execution flag conflicts with Case results.")
        if self.run_scope == "final" and actual_final != eligible_final:
            raise ValueError("Final holdback execution must be complete and atomic.")
        if self.run_scope != "final" and actual_final:
            raise ValueError("Non-final retrieval runs cannot include sealed final Cases.")
        if self.run_scope == "final" and not self.thresholds_frozen_before_final:
            raise ValueError("Final retrieval requires thresholds frozen before execution.")
        if set(self.smoke_case_ids) & sealed_final:
            raise ValueError("Final holdback Cases cannot appear in Smoke inputs.")
        if self.run_scope == "smoke" and not set(case_ids).issubset(
            set(self.smoke_case_ids)
        ):
            raise ValueError("Smoke retrieval run contains a non-Smoke Case.")
        if self.quality_gate.scope != self.run_scope:
            raise ValueError("Final retrieval quality gate scope has drifted.")
        return self


def evaluate_final_ranking(
    *,
    required_evidence: Sequence[FinalEvidenceReference],
    hard_negatives: Sequence[FinalHardNegativeReference],
    results: Sequence[FinalRetrievalHit],
) -> FinalCaseRankingMetrics:
    if not required_evidence:
        raise ValueError("Final retrieval metrics require at least one Evidence label.")
    required_by_id = {value.evidence_id: value for value in required_evidence}
    if len(required_by_id) != len(required_evidence):
        raise ValueError("Required final Evidence IDs must be unique.")
    negative_blocks = {(value.document_id, value.block_id) for value in hard_negatives}
    first_relevant_rank: int | None = None
    first_negative_rank: int | None = None
    covered_at_5: set[str] = set()
    covered_at_10: set[str] = set()
    dcg = 0.0
    seen_for_gain: set[str] = set()
    for result in results:
        matched = {
            evidence_id
            for evidence_id, evidence in required_by_id.items()
            if result.document_id == evidence.document_id
            and evidence.block_id in result.source_block_ids
        }
        if matched and first_relevant_rank is None:
            first_relevant_rank = result.rank
        if result.rank <= 5:
            covered_at_5.update(matched)
        if result.rank <= 10:
            covered_at_10.update(matched)
            newly_covered = matched - seen_for_gain
            if newly_covered:
                gain = math.fsum(
                    (2**required_by_id[evidence_id].relevance_grade) - 1
                    for evidence_id in newly_covered
                )
                dcg += gain / math.log2(result.rank + 1)
                seen_for_gain.update(newly_covered)
        if first_negative_rank is None and any(
            (result.document_id, block_id) in negative_blocks
            for block_id in result.source_block_ids
        ):
            first_negative_rank = result.rank
    ideal_gains = sorted(
        ((2**value.relevance_grade) - 1 for value in required_evidence),
        reverse=True,
    )[:10]
    ideal_dcg = math.fsum(
        gain / math.log2(index + 2) for index, gain in enumerate(ideal_gains)
    )
    hard_negative_outrank = None
    if hard_negatives:
        hard_negative_outrank = first_negative_rank is not None and (
            first_relevant_rank is None or first_negative_rank < first_relevant_rank
        )
    return FinalCaseRankingMetrics(
        evidence_recall_at_5=len(covered_at_5) / len(required_evidence),
        evidence_recall_at_10=len(covered_at_10) / len(required_evidence),
        reciprocal_rank=(0 if first_relevant_rank is None else 1 / first_relevant_rank),
        ndcg_at_10=(0 if ideal_dcg == 0 else dcg / ideal_dcg),
        zero_hit=first_relevant_rank is None,
        first_relevant_rank=first_relevant_rank,
        hard_negative_outrank=hard_negative_outrank,
        covered_evidence_ids_at_10=tuple(sorted(covered_at_10)),
    )


def fuse_final_rrf(
    *,
    bm25_results: Sequence[FinalRetrievalHit],
    dense_results: Sequence[FinalRetrievalHit],
    rank_constant: int = 60,
    bm25_weight: float = 1,
    dense_weight: float = 1,
    top_k: int = 30,
) -> tuple[FinalRetrievalHit, ...]:
    if (
        rank_constant < 1
        or top_k < 1
        or top_k > 30
        or not math.isfinite(bm25_weight)
        or not math.isfinite(dense_weight)
        or bm25_weight <= 0
        or dense_weight <= 0
    ):
        raise ValueError("Final RRF parameters are outside the accepted boundary.")
    scores: dict[str, float] = {}
    identities: dict[str, FinalRetrievalHit] = {}
    for results, weight in (
        (bm25_results, bm25_weight),
        (dense_results, dense_weight),
    ):
        for result in results:
            existing = identities.get(result.chunk_id)
            if existing is not None and _hit_identity(existing) != _hit_identity(result):
                raise FinalRetrievalIntegrityError(
                    f"RRF Child identity drifted for {result.chunk_id}."
                )
            identities[result.chunk_id] = result
            scores[result.chunk_id] = scores.get(result.chunk_id, 0) + weight / (
                rank_constant + result.rank
            )
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))[:top_k]
    return tuple(
        identities[chunk_id].model_copy(
            update={
                "rank": rank,
                "score": round(scores[chunk_id], 12),
            },
        )
        for rank, chunk_id in enumerate(ordered, start=1)
    )


def evaluate_final_retrieval_quality_gate(
    cases: Sequence[FinalRetrievalCaseResult],
    *,
    scope: FinalRetrievalRunScope,
    policy: FinalRetrievalQualityPolicy,
) -> FinalRetrievalQualityGateResult:
    if not cases:
        raise ValueError("Final retrieval quality gate requires Cases.")
    selected = tuple(cases)
    held_out = tuple(value for value in selected if value.split == "held_out")
    adversarial = tuple(value for value in selected if value.split == "adversarial")
    chinese = tuple(value for value in selected if value.language == "zh-CN")
    temporal = tuple(
        value for value in selected if value.category == "temporal_version"
    )
    correction = tuple(
        value
        for value in selected
        if value.fusion_profile == "correction_balanced"
    )
    final_test = tuple(value for value in selected if value.split == "final_test")
    all_rrf = _final_average_recall(selected, strategy="rrf")
    held_out_rrf = _optional_final_average_recall(held_out, strategy="rrf")
    adversarial_rrf = _optional_final_average_recall(
        adversarial,
        strategy="rrf",
    )
    chinese_rrf = _final_average_recall(chinese, strategy="rrf")
    temporal_rrf = _final_average_recall(temporal, strategy="rrf")
    correction_rrf = _optional_final_average_recall(
        correction,
        strategy="rrf",
    )
    final_test_rrf = _optional_final_average_recall(final_test, strategy="rrf")
    zero_hit_count = sum(value.rrf.metrics.zero_hit for value in selected)
    hard_negative_values = tuple(
        value.rrf.metrics.hard_negative_outrank
        for value in selected
        if value.rrf.metrics.hard_negative_outrank is not None
    )
    hard_negative_rate = (
        None
        if not hard_negative_values
        else sum(value is True for value in hard_negative_values)
        / len(hard_negative_values)
    )
    tolerance = 1e-12
    all_best_lane = max(
        _final_average_recall(selected, strategy="bm25"),
        _final_average_recall(selected, strategy="dense"),
    )
    rrf_gte_best_all = all_rrf + tolerance >= all_best_lane
    rrf_gte_best_held_out = (
        None
        if not held_out
        else held_out_rrf is not None
        and held_out_rrf + tolerance
        >= max(
            _final_average_recall(held_out, strategy="bm25"),
            _final_average_recall(held_out, strategy="dense"),
        )
    )
    failures: list[str] = []
    if scope == "smoke":
        if all_rrf + tolerance < policy.minimum_smoke_rrf_recall_at_10:
            failures.append("smoke_rrf_recall_below_minimum")
    else:
        _append_threshold_failure(
            failures,
            value=all_rrf,
            minimum=policy.minimum_acceptance_rrf_recall_at_10,
            code="acceptance_rrf_recall_below_minimum",
        )
        _append_optional_threshold_failure(
            failures,
            value=held_out_rrf,
            minimum=policy.minimum_held_out_rrf_recall_at_10,
            missing_code="held_out_slice_missing",
            below_code="held_out_rrf_recall_below_minimum",
        )
        _append_optional_threshold_failure(
            failures,
            value=adversarial_rrf,
            minimum=policy.minimum_adversarial_rrf_recall_at_10,
            missing_code="adversarial_slice_missing",
            below_code="adversarial_rrf_recall_below_minimum",
        )
        _append_optional_threshold_failure(
            failures,
            value=correction_rrf,
            minimum=policy.minimum_correction_rrf_recall_at_10,
            missing_code="correction_slice_missing",
            below_code="correction_rrf_recall_below_minimum",
        )
    _append_threshold_failure(
        failures,
        value=chinese_rrf,
        minimum=policy.minimum_chinese_rrf_recall_at_10,
        code="chinese_rrf_recall_below_minimum",
    )
    _append_threshold_failure(
        failures,
        value=temporal_rrf,
        minimum=policy.minimum_temporal_rrf_recall_at_10,
        code="temporal_rrf_recall_below_minimum",
    )
    if scope == "final":
        _append_optional_threshold_failure(
            failures,
            value=final_test_rrf,
            minimum=policy.minimum_final_test_rrf_recall_at_10,
            missing_code="final_test_slice_missing",
            below_code="final_test_rrf_recall_below_minimum",
        )
    if zero_hit_count > policy.maximum_rrf_zero_hit_case_count:
        failures.append("rrf_zero_hit_limit_exceeded")
    if (
        hard_negative_rate is not None
        and hard_negative_rate - tolerance
        > policy.maximum_hard_negative_outrank_rate
    ):
        failures.append("hard_negative_outrank_rate_exceeded")
    if policy.require_rrf_gte_best_lane_all and not rrf_gte_best_all:
        failures.append("rrf_below_best_lane_all")
    if (
        scope != "smoke"
        and policy.require_rrf_gte_best_lane_held_out
        and rrf_gte_best_held_out is not True
    ):
        failures.append("rrf_below_best_lane_held_out")
    return FinalRetrievalQualityGateResult(
        scope=scope,
        passed=not failures,
        all_rrf_recall_at_10=all_rrf,
        held_out_rrf_recall_at_10=held_out_rrf,
        adversarial_rrf_recall_at_10=adversarial_rrf,
        chinese_rrf_recall_at_10=chinese_rrf,
        temporal_rrf_recall_at_10=temporal_rrf,
        correction_rrf_recall_at_10=correction_rrf,
        final_test_rrf_recall_at_10=final_test_rrf,
        rrf_zero_hit_case_count=zero_hit_count,
        hard_negative_case_count=len(hard_negative_values),
        hard_negative_outrank_rate=hard_negative_rate,
        rrf_gte_best_lane_all=rrf_gte_best_all,
        rrf_gte_best_lane_held_out=rrf_gte_best_held_out,
        failure_codes=tuple(failures),
    )


def _final_average_recall(
    cases: Sequence[FinalRetrievalCaseResult],
    *,
    strategy: FinalRetrievalStrategy,
) -> float:
    if not cases:
        raise ValueError("Final retrieval quality slice cannot be empty.")
    return math.fsum(
        getattr(value, strategy).metrics.evidence_recall_at_10 for value in cases
    ) / len(cases)


def _optional_final_average_recall(
    cases: Sequence[FinalRetrievalCaseResult],
    *,
    strategy: FinalRetrievalStrategy,
) -> float | None:
    return None if not cases else _final_average_recall(cases, strategy=strategy)


def _append_threshold_failure(
    failures: list[str],
    *,
    value: float,
    minimum: float,
    code: str,
) -> None:
    if value + 1e-12 < minimum:
        failures.append(code)


def _append_optional_threshold_failure(
    failures: list[str],
    *,
    value: float | None,
    minimum: float,
    missing_code: str,
    below_code: str,
) -> None:
    if value is None:
        failures.append(missing_code)
    else:
        _append_threshold_failure(
            failures,
            value=value,
            minimum=minimum,
            code=below_code,
        )


def aggregate_final_strategy(
    cases: Sequence[FinalRetrievalCaseResult],
    *,
    strategy: FinalRetrievalStrategy,
    split: Literal["all", "development", "held_out", "final_test", "adversarial"],
) -> FinalStrategyAggregate:
    selected = [value for value in cases if split == "all" or value.split == split]
    if not selected:
        raise ValueError("Final strategy aggregation requires at least one Case.")
    results = [getattr(value, strategy) for value in selected]
    hard_negative_metrics = [
        value.metrics.hard_negative_outrank
        for value in results
        if value.metrics.hard_negative_outrank is not None
    ]
    walls = sorted(value.wall_milliseconds for value in results)
    return FinalStrategyAggregate(
        strategy=strategy,
        split=split,
        case_count=len(results),
        evidence_recall_at_5=math.fsum(
            value.metrics.evidence_recall_at_5 for value in results
        )
        / len(results),
        evidence_recall_at_10=math.fsum(
            value.metrics.evidence_recall_at_10 for value in results
        )
        / len(results),
        mrr=math.fsum(value.metrics.reciprocal_rank for value in results) / len(results),
        ndcg_at_10=math.fsum(value.metrics.ndcg_at_10 for value in results) / len(results),
        zero_hit_case_count=sum(value.metrics.zero_hit for value in results),
        hard_negative_case_count=len(hard_negative_metrics),
        hard_negative_outrank_rate=(
            None
            if not hard_negative_metrics
            else sum(value is True for value in hard_negative_metrics)
            / len(hard_negative_metrics)
        ),
        p50_wall_milliseconds=_percentile(walls, 0.50),
        p95_wall_milliseconds=_percentile(walls, 0.95),
    )


def canonical_final_retrieval_report_bytes(report: FinalRetrievalReport) -> bytes:
    payload = json.dumps(
        report.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_final_retrieval_config_bytes(config: FinalRetrievalConfig) -> bytes:
    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_final_retrieval_config_bytes(payload: bytes) -> FinalRetrievalConfig:
    try:
        value = json.loads(payload)
        config = FinalRetrievalConfig.model_validate(value)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as error:
        raise FinalRetrievalIntegrityError("Final retrieval Config is invalid.") from error
    if canonical_final_retrieval_config_bytes(config) != payload:
        raise FinalRetrievalIntegrityError("Final retrieval Config bytes are not canonical.")
    return config


def load_final_retrieval_config(path: Path) -> FinalRetrievalConfig:
    try:
        return parse_final_retrieval_config_bytes(path.read_bytes())
    except OSError as error:
        raise FinalRetrievalIntegrityError("Final retrieval Config is unavailable.") from error


def build_final_case_selection_fingerprint(case_ids: Sequence[str]) -> str:
    if not case_ids or len(case_ids) != len(set(case_ids)):
        raise ValueError("Final Case selection requires unique ordered IDs.")
    payload = json.dumps(
        list(case_ids),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(f"{payload}\n".encode()).hexdigest()


def parse_final_retrieval_report_bytes(payload: bytes) -> FinalRetrievalReport:
    try:
        value = json.loads(payload)
        report = FinalRetrievalReport.model_validate(value)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as error:
        raise FinalRetrievalIntegrityError("Final retrieval report is invalid.") from error
    if canonical_final_retrieval_report_bytes(report) != payload:
        raise FinalRetrievalIntegrityError("Final retrieval report bytes are not canonical.")
    return report


def load_final_retrieval_report(path: Path) -> FinalRetrievalReport:
    try:
        return parse_final_retrieval_report_bytes(path.read_bytes())
    except OSError as error:
        raise FinalRetrievalIntegrityError("Final retrieval report is unavailable.") from error


def _hit_identity(value: FinalRetrievalHit) -> tuple[object, ...]:
    return (
        value.chunk_id,
        value.parent_chunk_id,
        value.document_id,
        value.company_code,
        value.page_number,
        value.source_block_ids,
        value.content_excerpt,
    )


def _percentile(values: Sequence[float], quantile: float) -> float:
    if not values:
        raise ValueError("Percentile requires at least one value.")
    if quantile < 0 or quantile > 1:
        raise ValueError("Percentile quantile must be between zero and one.")
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return values[lower]
    weight = position - lower
    return values[lower] * (1 - weight) + values[upper] * weight
