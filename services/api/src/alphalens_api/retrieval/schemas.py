"""Public M10 Hybrid Retrieval and frozen Debug replay contracts."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from alphalens_api.evaluations.schemas import RetrievalMetricDetail


class HybridRetrievalApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class HybridRetrievalArtifactDetail(HybridRetrievalApiModel):
    report_version: Literal["hybrid_retrieval_foundation_v1"]
    report_fingerprint: str
    run_id: str
    executed_on: date
    experiment_commit: str
    config_version: Literal["hybrid-retrieval-foundation-v1"]
    config_fingerprint: str


class HybridRetrievalSourceDetail(HybridRetrievalApiModel):
    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str
    split_policy: Literal["company_event_chain_isolated_v1"]
    source_document_count: int = Field(ge=2)
    indexed_child_count: int = Field(ge=1)
    case_count: int = Field(ge=1)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    index_name: str
    alias_name: str
    index_identity: str


class HybridRetrievalParameterDetail(HybridRetrievalApiModel):
    bm25_fields: tuple[str, ...] = Field(min_length=1)
    bm25_top_k: int = Field(ge=1)
    dense_top_k: int = Field(ge=1)
    dense_num_candidates: int = Field(ge=1)
    dense_dimensions: int = Field(ge=1)
    rrf_rank_constant: int = Field(ge=1)
    rrf_bm25_weight: float = Field(gt=0)
    rrf_dense_weight: float = Field(gt=0)
    rrf_top_k: int = Field(ge=1)
    metadata_filter_fields: tuple[str, ...] = Field(min_length=1)


class HybridRetrievalStrategyDetail(HybridRetrievalApiModel):
    strategy: Literal["bm25", "dense", "rrf"]
    development: RetrievalMetricDetail
    held_out: RetrievalMetricDetail
    held_out_chinese_recall_at_10: float = Field(ge=0, le=1)


class HybridRetrievalGateDetail(HybridRetrievalApiModel):
    passed: bool
    better_single_lane: Literal["bm25", "dense"]
    better_single_lane_recall_at_10: float = Field(ge=0, le=1)
    rrf_held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    failure_reasons: tuple[str, ...]


class HybridRetrievalDecisionDetail(HybridRetrievalApiModel):
    status: Literal[
        "RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE",
        "RRF_FOUNDATION_RECORDED_WITH_FAILURES",
    ]
    recommended_strategy: Literal["rrf"] | None
    reranker_next: Literal[True]
    rationale: tuple[str, ...] = Field(min_length=1)


class HybridRetrievalObservationDetail(HybridRetrievalApiModel):
    maximum_query_tokens: int = Field(ge=1)
    truncated_query_count: Literal[0]
    total_query_embedding_seconds: float = Field(ge=0)
    total_bm25_wall_seconds: float = Field(ge=0)
    total_dense_wall_seconds: float = Field(ge=0)
    total_fusion_seconds: float = Field(ge=0)


class HybridRetrievalCaseSummaryDetail(HybridRetrievalApiModel):
    case_id: str
    question: str
    language: Literal["en", "zh-CN"]
    query_type: Literal["amount", "fact", "explanation", "location", "comparison"]
    split: Literal["development", "held_out"]
    company_code: str
    rrf_first_relevant_rank: int | None = Field(default=None, ge=1)
    rrf_first_hard_negative_rank: int | None = Field(default=None, ge=1)
    rrf_failure_codes: tuple[str, ...]


class HybridRetrievalCapabilityBoundaryDetail(HybridRetrievalApiModel):
    real_index_retrieval_evaluated: Literal[True]
    hybrid_retrieval_evaluated: Literal[True]
    rrf_evaluated: Literal[True]
    debug_replay_available: Literal[True]
    live_query_api_available: Literal[False]
    product_retrieval_available: Literal[False]
    answer_path_enabled: Literal[False]
    reranker_evaluated: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]


class HybridRetrievalFoundationDetail(HybridRetrievalApiModel):
    status: Literal["HYBRID_RETRIEVAL_EVALUATED"]
    artifact: HybridRetrievalArtifactDetail
    source: HybridRetrievalSourceDetail
    parameters: HybridRetrievalParameterDetail
    strategies: tuple[
        HybridRetrievalStrategyDetail,
        HybridRetrievalStrategyDetail,
        HybridRetrievalStrategyDetail,
    ]
    gate: HybridRetrievalGateDetail
    decision: HybridRetrievalDecisionDetail
    observation: HybridRetrievalObservationDetail
    cases: tuple[HybridRetrievalCaseSummaryDetail, ...] = Field(min_length=1)
    capability_boundary: HybridRetrievalCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class RetrievalDebugSourceSpanDetail(HybridRetrievalApiModel):
    block_id: str
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)


class RetrievalDebugContributionDetail(HybridRetrievalApiModel):
    source: Literal["bm25", "dense"]
    source_rank: int = Field(ge=1)
    source_score: float
    weight: float = Field(gt=0)
    contribution: float = Field(gt=0)


class RetrievalDebugResultDetail(HybridRetrievalApiModel):
    rank: int = Field(ge=1)
    score: float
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
    contributions: tuple[RetrievalDebugContributionDetail, ...] = ()


class RetrievalDebugLaneDetail(HybridRetrievalApiModel):
    strategy: Literal["bm25", "dense", "rrf"]
    metrics: RetrievalMetricDetail
    results: tuple[RetrievalDebugResultDetail, ...]


class RetrievalDebugQueryDetail(HybridRetrievalApiModel):
    case_id: str
    raw_query: str
    normalized_query: str
    language: Literal["en", "zh-CN"]
    query_type: Literal["amount", "fact", "explanation", "location", "comparison"]
    company_codes: tuple[str, ...] = Field(min_length=1)
    document_ids: tuple[str, ...]
    document_types: tuple[str, ...]
    published_from: str | None
    published_to: str | None
    route: Literal["hybrid_retrieval_foundation"]


class RetrievalDebugTimingDetail(HybridRetrievalApiModel):
    query_embedding_milliseconds: float = Field(ge=0)
    bm25_wall_milliseconds: float = Field(ge=0)
    bm25_engine_milliseconds: int = Field(ge=0)
    dense_wall_milliseconds: float = Field(ge=0)
    dense_engine_milliseconds: int = Field(ge=0)
    fusion_milliseconds: float = Field(ge=0)


class RetrievalDebugCapabilityBoundaryDetail(HybridRetrievalApiModel):
    execution_mode: Literal["frozen_real_index_replay"]
    real_index_evaluation_run: Literal[True]
    live_query_executed: Literal[False]
    model_loaded_in_api: Literal[False]
    answer_path_enabled: Literal[False]
    reranker_evaluated: Literal[False]


class RetrievalDebugCaseDetail(HybridRetrievalApiModel):
    status: Literal["FROZEN_RETRIEVAL_REPLAY"]
    report_run_id: str
    report_fingerprint: str
    index_alias: str
    query: RetrievalDebugQueryDetail
    query_token_count: int = Field(ge=1)
    timing: RetrievalDebugTimingDetail
    lanes: tuple[
        RetrievalDebugLaneDetail,
        RetrievalDebugLaneDetail,
        RetrievalDebugLaneDetail,
    ]
    capability_boundary: RetrievalDebugCapabilityBoundaryDetail
