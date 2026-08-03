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


class EmbeddingSelectionArtifactDetail(EvaluationApiModel):
    """Canonical M8 report and frozen experiment identities."""

    report_id: str
    report_version: str
    run_id: str
    report_fingerprint: str
    executed_on: date
    experiment_commit: str
    config_version: str
    config_fingerprint: str
    lexical_reference_run_id: str


class EmbeddingSelectionSourceDetail(EvaluationApiModel):
    """Frozen corpus and stable-Evidence Dataset boundary."""

    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str
    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str
    split_policy: Literal["company_event_chain_isolated_v1"]
    document_count: int = Field(ge=2)
    child_count: int = Field(ge=1)
    case_count: int = Field(ge=2)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)


class EmbeddingSelectionRuntimeProfileDetail(EvaluationApiModel):
    """Pre-registered deployment profile shared by both candidates."""

    backend: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    target_isa_profile: Literal["avx2"]
    dimensions: Literal[1024]
    maximum_input_tokens: Literal[1024]
    batch_size: Literal[4]
    top_k: Literal[10]
    normalized: Literal[True]


class EmbeddingSelectionLexicalReferenceDetail(EvaluationApiModel):
    """Same-corpus lexical reference that did not participate in selection."""

    run_id: str
    adapter: Literal["lexical_bm25"]
    metrics: RetrievalMetricDetail
    production_retriever: Literal[False]
    semantic_model_used: Literal[False]
    candidate_gate_participant: Literal[False]


class EmbeddingSelectionObservationDetail(EvaluationApiModel):
    """One local CPU cache-build observation, not an online SLA."""

    document_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    maximum_document_tokens: int = Field(ge=1)
    maximum_query_tokens: int = Field(ge=1)
    truncated_input_count: Literal[0]
    embedding_seconds: float = Field(ge=0)
    query_embedding_seconds: float = Field(ge=0)
    retrieval_seconds: float = Field(ge=0)
    contexts_per_second: float = Field(gt=0)
    cache_created_document_count: int = Field(ge=0)
    cache_reused_document_count: int = Field(ge=0)


class EmbeddingSelectionCandidateDetail(EvaluationApiModel):
    """Verified identity, metrics, gate, and runtime for one candidate."""

    candidate_id: Literal["bge-m3", "qwen3-embedding-0.6b"]
    model_id: str
    model_revision: str
    tokenizer_revision: str
    candidate_config_fingerprint: str
    runtime_fingerprint: str
    pooling: Literal["sentence_embedding", "last_token"]
    query_instruction_applied: bool
    runtime_identity_verified: Literal[True]
    development: RetrievalMetricDetail
    held_out: RetrievalMetricDetail
    held_out_chinese_recall_at_10: float = Field(ge=0, le=1)
    gate_status: Literal["PASSED", "FAILED"]
    gate_passed: bool
    gate_failure_reasons: tuple[
        Literal[
            "HELD_OUT_RECALL_AT_10_BELOW_MINIMUM",
            "HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM",
            "HELD_OUT_HARD_NEGATIVE_OUTRANK_RATE_ABOVE_MAXIMUM",
            "HELD_OUT_CHINESE_RECALL_AT_10_BELOW_MINIMUM",
            "RUNTIME_IDENTITY_NOT_VERIFIED",
            "INPUT_TRUNCATION_DETECTED",
        ],
        ...,
    ]
    selected_for_indexing: bool
    observation: EmbeddingSelectionObservationDetail


class EmbeddingSelectionPolicyDetail(EvaluationApiModel):
    """Pre-registered held-out gate and deterministic tie breakers."""

    primary_metric: Literal["held_out_recall_at_10"]
    tie_breakers: tuple[
        Literal[
            "held_out_ndcg_at_10",
            "held_out_mrr",
            "held_out_recall_at_5",
            "held_out_hard_negative_outrank_rate_ascending",
        ],
        ...,
    ] = Field(min_length=4, max_length=4)
    minimum_held_out_recall_at_10: float = Field(ge=0, le=1)
    maximum_held_out_zero_hit_case_count: int = Field(ge=0)
    maximum_held_out_hard_negative_outrank_rate: float = Field(ge=0, le=1)
    minimum_held_out_zh_recall_at_10: float = Field(ge=0, le=1)
    exact_tie_result: Literal["TIED_NO_SELECTION"]


class EmbeddingSelectionDecisionDetail(EvaluationApiModel):
    """Derived foundation selection without a production approval claim."""

    status: Literal[
        "FOUNDATION_SELECTED_FOR_INDEXING",
        "NO_CANDIDATE_PASSED",
        "TIED_NO_SELECTION",
    ]
    selected_candidate_id: str | None
    passing_candidate_ids: tuple[str, ...]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    rationale: str


class EmbeddingSelectionCapabilityBoundaryDetail(EvaluationApiModel):
    """Machine-readable boundary between M8 evidence and product capability."""

    foundation_model_selection_completed: Literal[True]
    foundation_indexing_candidate_selected: bool
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    final_test_available: Literal[False]
    adversarial_split_available: Literal[False]
    product_retrieval_available: Literal[False]
    reranker_evaluated: Literal[False]
    online_latency_measured: Literal[False]
    runtime_observation_scope: Literal["single_local_cpu_cache_build"]


class EmbeddingSelectionFoundationDetail(EvaluationApiModel):
    """Compact cross-validated projection of the immutable M8 result."""

    status: Literal["EMBEDDING_SELECTION_RECORDED"]
    artifact: EmbeddingSelectionArtifactDetail
    source: EmbeddingSelectionSourceDetail
    runtime_profile: EmbeddingSelectionRuntimeProfileDetail
    lexical_reference: EmbeddingSelectionLexicalReferenceDetail
    candidates: tuple[EmbeddingSelectionCandidateDetail, ...] = Field(
        min_length=2,
        max_length=2,
    )
    selection_policy: EmbeddingSelectionPolicyDetail
    decision: EmbeddingSelectionDecisionDetail
    capability_boundary: EmbeddingSelectionCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)
