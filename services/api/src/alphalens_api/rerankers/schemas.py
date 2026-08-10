"""Public M11 reranker selection and frozen Debug contracts."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from alphalens_api.evaluations.schemas import RetrievalMetricDetail
from alphalens_api.retrieval.schemas import (
    RetrievalDebugQueryDetail,
    RetrievalDebugSourceSpanDetail,
)


class RerankerApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class RerankerArtifactDetail(RerankerApiModel):
    report_version: Literal["reranker_selection_foundation_v1"]
    report_fingerprint: str
    run_id: str
    executed_on: date
    experiment_commit: str
    config_version: Literal["reranker-selection-onnx-int8-v1"]
    config_fingerprint: str


class RerankerSourceDetail(RerankerApiModel):
    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str
    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    candidate_pool_strategy: Literal["rrf"]
    candidate_pool_size: Literal[30]
    hybrid_report_fingerprint: str
    hybrid_run_id: str
    index_name: str
    alias_name: str


class RerankerRuntimeProfileDetail(RerankerApiModel):
    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    maximum_input_tokens: Literal[1024]
    batch_size: Literal[2]
    rerank_top_k: Literal[30]
    final_top_k: Literal[10]


class RerankerObservationDetail(RerankerApiModel):
    pair_count: int = Field(ge=1)
    maximum_pair_tokens: int = Field(ge=1)
    truncated_input_count: Literal[0]
    scoring_seconds: float = Field(gt=0)
    pairs_per_second: float = Field(gt=0)


class RerankerCandidateDetail(RerankerApiModel):
    candidate_id: Literal[
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    ]
    model_id: str
    model_revision: str
    tokenizer_revision: str
    architecture: Literal[
        "sequence_classification",
        "causal_lm_yes_no",
    ]
    score_method: Literal[
        "single_logit_sigmoid",
        "yes_no_logit_softmax",
    ]
    runtime_fingerprint: str
    runtime_identity_verified: Literal[True]
    development: RetrievalMetricDetail
    held_out: RetrievalMetricDetail
    held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    gate_passed: bool
    gate_failure_reasons: tuple[str, ...]
    ndcg_at_10_delta_from_rrf: float
    selected: bool
    observation: RerankerObservationDetail


class RerankerPolicyDetail(RerankerApiModel):
    primary_metric: Literal["held_out_ndcg_at_10"]
    require_recall_at_10_gte_rrf_baseline: Literal[True]
    require_ndcg_at_10_gte_rrf_baseline: Literal[True]
    maximum_held_out_zero_hit_case_count: Literal[1]
    maximum_held_out_hard_negative_outrank_rate: float
    minimum_held_out_zh_recall_at_10: float
    tie_breakers: tuple[str, ...] = Field(min_length=4, max_length=4)


class RerankerDecisionDetail(RerankerApiModel):
    status: Literal[
        "RERANKER_FOUNDATION_SELECTED",
        "NO_RERANKER_PASSED",
        "TIED_NO_RERANKER_SELECTION",
    ]
    selected_candidate_id: str | None
    passing_candidate_ids: tuple[str, ...]
    fallback_strategy: Literal["rrf"]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    rationale: str


class RerankerCaseCandidateSummaryDetail(RerankerApiModel):
    candidate_id: str
    first_relevant_rank: int | None = Field(default=None, ge=1)
    first_hard_negative_rank: int | None = Field(default=None, ge=1)
    failure_codes: tuple[str, ...]


class RerankerCaseSummaryDetail(RerankerApiModel):
    case_id: str
    question: str
    language: Literal["en", "zh-CN"]
    query_type: Literal[
        "amount",
        "fact",
        "explanation",
        "location",
        "comparison",
    ]
    split: Literal["development", "held_out"]
    company_code: str
    rrf_first_relevant_rank: int | None = Field(default=None, ge=1)
    candidates: tuple[
        RerankerCaseCandidateSummaryDetail,
        RerankerCaseCandidateSummaryDetail,
    ]


class RerankerCapabilityBoundaryDetail(RerankerApiModel):
    reranker_evaluated: Literal[True]
    reranker_selected: bool
    frozen_debug_replay_available: Literal[True]
    rrf_remains_recommended: Literal[True]
    live_query_api_available: Literal[False]
    model_loaded_in_api: Literal[False]
    product_retrieval_available: Literal[False]
    context_compiler_available: Literal[False]
    answer_path_enabled: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]


class RerankerSelectionFoundationDetail(RerankerApiModel):
    status: Literal["RERANKER_SELECTION_RECORDED"]
    artifact: RerankerArtifactDetail
    source: RerankerSourceDetail
    runtime_profile: RerankerRuntimeProfileDetail
    baseline_rrf: RetrievalMetricDetail
    candidates: tuple[
        RerankerCandidateDetail,
        RerankerCandidateDetail,
    ]
    policy: RerankerPolicyDetail
    decision: RerankerDecisionDetail
    cases: tuple[RerankerCaseSummaryDetail, ...] = Field(min_length=1)
    capability_boundary: RerankerCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class RerankerDebugResultDetail(RerankerApiModel):
    rank: int = Field(ge=1)
    score: float
    rrf_rank: int = Field(ge=1)
    rrf_score: float
    rank_movement: int
    chunk_id: str
    parent_chunk_id: str
    document_id: str
    company_code: str
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    content_excerpt: str
    source_spans: tuple[RetrievalDebugSourceSpanDetail, ...] = Field(
        min_length=1
    )


class RerankerDebugLaneDetail(RerankerApiModel):
    strategy: Literal[
        "rrf",
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    ]
    metrics: RetrievalMetricDetail
    gate_passed: bool | None
    results: tuple[RerankerDebugResultDetail, ...]


class RerankerDebugCapabilityBoundaryDetail(RerankerApiModel):
    execution_mode: Literal["frozen_reranker_selection_replay"]
    real_reranker_evaluation_run: Literal[True]
    live_query_executed: Literal[False]
    model_loaded_in_api: Literal[False]
    context_compiler_available: Literal[False]
    answer_path_enabled: Literal[False]
    production_approved: Literal[False]


class RerankerDebugCaseDetail(RerankerApiModel):
    status: Literal["FROZEN_RERANKER_REPLAY"]
    report_run_id: str
    report_fingerprint: str
    query: RetrievalDebugQueryDetail
    split: Literal["development", "held_out"]
    lanes: tuple[
        RerankerDebugLaneDetail,
        RerankerDebugLaneDetail,
        RerankerDebugLaneDetail,
    ]
    capability_boundary: RerankerDebugCapabilityBoundaryDetail
