"""Public read-only retrieval Eval audit contracts."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class EvaluationApiModel(BaseModel):
    """Base model for immutable camel-cased Eval contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class EvaluationCountDetail(EvaluationApiModel):
    """One deterministic category count."""

    label: str
    count: int = Field(ge=0)


class RetrievalMetricDetail(EvaluationApiModel):
    """Compact macro-average retrieval metrics."""

    case_count: int = Field(ge=1)
    recall_at_5: float = Field(ge=0, le=1)
    recall_at_10: float = Field(ge=0, le=1)
    mrr: float = Field(ge=0, le=1)
    ndcg_at_10: float = Field(ge=0, le=1)
    hard_negative_case_count: int = Field(ge=0)
    hard_negative_outrank_rate: float | None = Field(default=None, ge=0, le=1)
    zero_hit_case_count: int = Field(ge=0)
    failure_case_count: int = Field(ge=0)


class RetrievalEvalDatasetDetail(EvaluationApiModel):
    """Dataset identity, scope, and split limitations."""

    dataset_id: str
    dataset_version: str
    fingerprint: str
    lifecycle: Literal["FOUNDATION"]
    scope: Literal["single_public_filing"]
    split_policy: Literal["development_only_single_document_fixture"]
    case_count: int = Field(ge=1)
    smoke_case_count: int = Field(ge=1)
    hard_negative_count: int = Field(ge=0)
    language_counts: tuple[EvaluationCountDetail, ...] = Field(min_length=1)
    split_counts: tuple[EvaluationCountDetail, ...] = Field(min_length=1)
    stable_evidence_labels: Literal[True]
    production_candidate_selection_eligible: Literal[False]


class RetrievalEvalBaselineDetail(EvaluationApiModel):
    """One explicitly non-production committed baseline run."""

    run_id: str
    executed_on: date
    purpose: Literal["PIPELINE_SMOKE"]
    adapter: Literal["lexical_bm25"]
    config_version: str
    config_fingerprint: str
    top_k: int = Field(ge=10)
    metrics: RetrievalMetricDetail
    production_retriever: Literal[False]
    semantic_model_used: Literal[False]
    production_candidate_models_evaluated: Literal[False]
    retrieval_quality_claimable: Literal[False]


class RetrievalEvalLanguageSliceDetail(EvaluationApiModel):
    """Language-specific failure slice."""

    language: Literal["en", "zh-CN"]
    metrics: RetrievalMetricDetail


class RetrievalEvalCandidateGateDetail(EvaluationApiModel):
    """Embedding candidate gate after Dataset foundation creation."""

    registry_version: str
    registry_fingerprint: str
    selection_status: Literal["PENDING_HARD_NEGATIVE_EVAL"]
    selected_candidate_id: None = None
    gold_dataset_available: Literal[True]
    gold_dataset_status: Literal["FOUNDATION_DEVELOPMENT_ONLY"]
    selection_eligible: Literal[False]
    production_candidate_evaluation_completed: Literal[False]
    candidate_model_ids: tuple[str, ...] = Field(min_length=2)


class RetrievalEvalFoundationDetail(EvaluationApiModel):
    """Compact M6 Dataset, baseline, and model-gate audit projection."""

    status: Literal["FOUNDATION_READY"]
    dataset: RetrievalEvalDatasetDetail
    baseline: RetrievalEvalBaselineDetail
    language_slices: tuple[RetrievalEvalLanguageSliceDetail, ...] = Field(
        min_length=2
    )
    candidate_gate: RetrievalEvalCandidateGateDetail
    limitations: tuple[str, ...] = Field(min_length=1)
