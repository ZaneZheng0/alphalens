"""Public M9 selected-model corpus index audit contracts."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class IndexFoundationApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class IndexFoundationArtifactDetail(IndexFoundationApiModel):
    embedding_manifest_version: str
    embedding_manifest_fingerprint: str
    embedding_manifest_generated_on: date
    index_report_version: str
    index_report_fingerprint: str
    index_published_on: date


class IndexFoundationModelDetail(IndexFoundationApiModel):
    candidate_id: Literal["qwen3-embedding-0.6b"]
    model_id: Literal["Qwen/Qwen3-Embedding-0.6B"]
    model_revision: str
    tokenizer_revision: str
    runtime_fingerprint: str
    provider: Literal["onnxruntime"]
    execution_provider: Literal["CPUExecutionProvider"]
    quantization: Literal["dynamic_qint8"]
    pooling: Literal["last_token"]
    dimensions: Literal[1024]
    normalized: Literal[True]
    selected_for_indexing: Literal[True]


class IndexFoundationSourceDetail(IndexFoundationApiModel):
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str
    company_count: int = Field(ge=2)
    source_document_count: int = Field(ge=2)
    indexed_child_count: int = Field(ge=1)
    development_document_count: int = Field(ge=1)
    held_out_document_count: int = Field(ge=1)


class IndexFoundationRuntimeDetail(IndexFoundationApiModel):
    engine: Literal["elasticsearch"]
    engine_version: str
    index_name: str
    alias_name: str
    index_identity: str
    analyzer: Literal["smartcn"]
    similarity: Literal["cosine"]
    vector_dimensions: Literal[1024]
    hnsw_m: int = Field(ge=4)
    hnsw_ef_construction: int = Field(ge=16)
    required_plugins: tuple[str, ...] = Field(min_length=1)


class IndexFoundationVerificationDetail(IndexFoundationApiModel):
    runtime_plugin_verified: Literal[True]
    report_mapping_meta_verified: Literal[True]
    report_document_count_verified: Literal[True]
    report_complete_chunk_id_set_verified: Literal[True]
    report_exact_id_smoke_verified: Literal[True]
    live_mapping_meta_verified: Literal[True]
    live_document_count_verified: Literal[True]
    live_alias_target_verified: Literal[True]


class IndexFoundationCapabilityBoundaryDetail(IndexFoundationApiModel):
    selected_model_indexed: Literal[True]
    product_retrieval_available: Literal[False]
    hybrid_retrieval_available: Literal[False]
    rrf_available: Literal[False]
    reranker_evaluated: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]
    answer_generation_available: Literal[False]


class IndexFoundationDetail(IndexFoundationApiModel):
    status: Literal["FOUNDATION_INDEX_PUBLISHED"]
    artifact: IndexFoundationArtifactDetail
    model: IndexFoundationModelDetail
    source: IndexFoundationSourceDetail
    runtime: IndexFoundationRuntimeDetail
    verification: IndexFoundationVerificationDetail
    capability_boundary: IndexFoundationCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)
