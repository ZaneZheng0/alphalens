"""Public document API contracts."""

from datetime import date, datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class DocumentApiModel(BaseModel):
    """Base model for immutable camel-cased document contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class DocumentDetail(DocumentApiModel):
    """Manifest provenance plus actual immutable-object availability."""

    manifest_id: str
    manifest_verified_at: date
    document_id: str
    company_code: str
    company_name: str
    title: str
    document_type: str
    event_type: str | None
    published_date: date
    report_period: str | None
    event_date: date | None
    source_name: str
    source_url: AnyHttpUrl
    source_hash: str
    ingestion_status: Literal["DISCOVERED", "VALIDATED"]
    content_available: bool
    content_type: Literal["application/pdf"]
    content_length: int | None = Field(default=None, ge=1)
    ingested_at: datetime | None = None
    content_url: str
    file_name: str


class ParserIdentityDetail(DocumentApiModel):
    """Expected exact parser identity for one derived artifact."""

    name: str
    version: str
    config_version: str
    fingerprint: str


class DocumentParseDetail(DocumentApiModel):
    """Compact parse state without exposing the full internal DocumentIR."""

    document_id: str
    source_hash: str
    source_available: bool
    artifact_available: bool
    status: Literal["NOT_STARTED", "PARSED", "PARTIALLY_PARSED"]
    parser: ParserIdentityDetail
    coordinate_system: Literal["normalized_top_left"]
    document_ir_hash: str | None = None
    page_count: int | None = Field(default=None, ge=1)
    text_block_count: int | None = Field(default=None, ge=0)
    image_block_count: int | None = Field(default=None, ge=0)
    low_text_page_count: int | None = Field(default=None, ge=0)
    failed_page_count: int | None = Field(default=None, ge=0)
    invalid_bbox_count: int | None = Field(default=None, ge=0)
    parse_quality: float | None = Field(default=None, ge=0, le=1)
    semantic_accuracy_evaluated: Literal[False] = False


class ChunkingIdentityDetail(DocumentApiModel):
    """Expected versioned strategy and non-model boundary budget."""

    config_version: str
    fingerprint: str
    strategy: Literal["structure_aware_parent_child"]
    tokenizer_name: Literal["unicode-budget"]
    tokenizer_version: Literal["1.0"]
    exact_model_tokens: Literal[False] = False
    context_prefix_version: str


class DocumentChunkDetail(DocumentApiModel):
    """Compact ChunkSet state without exposing internal object keys or content."""

    document_id: str
    source_hash: str
    source_available: bool
    parse_available: bool
    artifact_available: bool
    status: Literal["NOT_STARTED", "CHUNKED"]
    chunking: ChunkingIdentityDetail
    document_ir_hash: str | None = None
    chunk_set_hash: str | None = None
    source_text_block_count: int | None = Field(default=None, ge=0)
    included_text_block_count: int | None = Field(default=None, ge=0)
    excluded_boilerplate_block_count: int | None = Field(default=None, ge=0)
    parent_count: int | None = Field(default=None, ge=1)
    child_count: int | None = Field(default=None, ge=1)
    maximum_child_units: int | None = Field(default=None, ge=1)
    maximum_contextualized_child_units: int | None = Field(
        default=None,
        ge=1,
    )
    forced_overlap_child_count: int | None = Field(default=None, ge=0)
    represented_source_character_ratio: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )


class EmbeddingCandidateGateDetail(DocumentApiModel):
    """Measured-selection gate for production embedding candidates."""

    registry_version: str
    fingerprint: str
    selection_status: Literal["PENDING_HARD_NEGATIVE_EVAL"]
    selected_candidate_id: None = None
    gold_dataset_available: Literal[True]
    gold_dataset_status: Literal["FOUNDATION_DEVELOPMENT_ONLY"]
    gold_dataset_id: str
    gold_dataset_version: str
    gold_dataset_fingerprint: str
    selection_eligible: Literal[False]
    production_candidate_evaluation_completed: Literal[False]
    candidate_model_ids: tuple[str, ...] = Field(min_length=2)


class EmbeddingIdentityDetail(DocumentApiModel):
    """Expected non-production fixture embedding identity."""

    config_version: str
    fingerprint: str
    provider: Literal["deterministic_fixture"]
    model_id: Literal["alphalens/deterministic-fixture-embedding"]
    model_revision: Literal["sha256-counter-v1"]
    dimensions: Literal[1024]
    distance_metric: Literal["cosine"]
    normalized: Literal[True]
    input_field: Literal["contextualized_content"]
    production_model: Literal[False]
    semantic_quality_evaluated: Literal[False]


class IndexingIdentityDetail(DocumentApiModel):
    """Expected SmartCN and dense-vector Elasticsearch identity."""

    config_version: str
    fingerprint: str
    engine: Literal["elasticsearch"]
    supported_server_major: Literal[8]
    required_plugins: tuple[str, ...] = Field(min_length=1)
    index_schema_version: str
    alias_name: str
    text_analyzer: Literal["smartcn"]
    dense_vector_dimensions: Literal[1024]
    dense_vector_similarity: Literal["cosine"]
    hnsw: Literal[True]
    retrieval_quality_evaluated: Literal[False]


class DocumentIndexDetail(DocumentApiModel):
    """Compact M5 embedding and physical-index audit state."""

    document_id: str
    source_hash: str
    source_available: bool
    parse_available: bool
    chunk_available: bool
    embedding_available: bool
    engine_available: bool
    index_available: bool
    status: Literal[
        "NOT_STARTED",
        "EMBEDDED",
        "INDEXED_UNPUBLISHED",
        "INDEXED",
    ]
    candidate_gate: EmbeddingCandidateGateDetail
    embedding: EmbeddingIdentityDetail
    indexing: IndexingIdentityDetail
    document_ir_hash: str | None = None
    chunk_set_hash: str | None = None
    embedding_set_hash: str | None = None
    index_identity: str | None = None
    index_name: str | None = None
    engine_version: str | None = None
    expected_child_count: int | None = Field(default=None, ge=1)
    indexed_document_count: int | None = Field(default=None, ge=0)
    plugin_verified: bool | None = None
    mapping_meta_verified: bool | None = None
    document_count_verified: bool | None = None
    complete_chunk_id_set_verified: bool | None = None
    exact_id_smoke_verified: bool | None = None
    alias_target_verified: bool | None = None
    production_model: Literal[False]
    semantic_quality_evaluated: Literal[False]
    retrieval_performed: Literal[False]
    retrieval_quality_evaluated: Literal[False]
