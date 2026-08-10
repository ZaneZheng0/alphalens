"""Public read-only contracts for the M7 temporal corpus foundation."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class TemporalCorpusApiModel(BaseModel):
    """Base model for immutable camel-cased temporal corpus contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class TemporalCorpusIdentityDetail(TemporalCorpusApiModel):
    """Frozen corpus identity and split counts."""

    corpus_id: str
    corpus_version: str
    fingerprint: str
    frozen_on: date
    split_policy: Literal["company_event_chain_isolated_v1"]
    company_count: int = Field(ge=2)
    document_count: int = Field(ge=2)
    event_count: int = Field(ge=1)
    relation_count: int = Field(ge=1)
    development_document_count: int = Field(ge=1)
    held_out_document_count: int = Field(ge=1)


class TemporalPipelineDetail(TemporalCorpusApiModel):
    """Verified batch artifact and configuration identity."""

    report_id: str
    report_version: str
    fingerprint: str
    verified_on: date
    parser_config_version: str
    parser_fingerprint: str
    chunk_config_version: Literal["parent-child-filings-v2"]
    chunk_config_fingerprint: str
    source_artifacts_verified: Literal[True]
    document_ir_artifacts_verified: Literal[True]
    chunk_set_artifacts_verified: Literal[True]
    relation_evidence_blocks_verified: Literal[True]


class TemporalDatasetDetail(TemporalCorpusApiModel):
    """Stable-evidence development/held-out Dataset boundary."""

    dataset_id: str
    dataset_version: str
    fingerprint: str
    scope: Literal["multi_document_temporal_corpus"]
    split_policy: Literal["company_event_chain_isolated_v1"]
    source_document_count: int = Field(ge=2)
    case_count: int = Field(ge=1)
    evidence_count: int = Field(ge=1)
    hard_negative_count: int = Field(ge=0)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    language_counts: tuple["TemporalLabelCountDetail", ...] = Field(
        min_length=1
    )
    stable_evidence_labels: Literal[True]
    production_candidate_selection_eligible: Literal[False]


class TemporalLabelCountDetail(TemporalCorpusApiModel):
    """One deterministic label/count pair."""

    label: str
    count: int = Field(ge=0)


class TemporalDocumentTimelineDetail(TemporalCorpusApiModel):
    """One immutable filing and its verified artifact state."""

    document_id: str
    title: str
    document_type: str
    report_period: str | None
    published_date: date
    split: Literal["development", "held_out"]
    source_hash: str
    source_artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    parse_artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    chunk_artifact_status: Literal["STORED", "ALREADY_PRESENT"]
    page_count: int = Field(ge=1)
    text_block_count: int = Field(ge=1)
    parent_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    relation_evidence_block_ids: tuple[str, ...]


class TemporalEventTimelineDetail(TemporalCorpusApiModel):
    """One source-backed event chain."""

    event_id: str
    event_type: Literal["share_repurchase"]
    event_date: date
    status: Literal["IN_PROGRESS", "COMPLETED", "UNKNOWN"]
    title: str
    document_ids: tuple[str, ...] = Field(min_length=2)


class TemporalRelationTimelineDetail(TemporalCorpusApiModel):
    """One chronological relation edge and its stable Evidence Block."""

    relation_id: str
    event_id: str
    relation_type: Literal["PROGRESSES"]
    source_document_id: str
    target_document_id: str
    effective_at: datetime
    evidence_block_id: str
    rationale: str


class TemporalCompanyTimelineDetail(TemporalCorpusApiModel):
    """Company-isolated filing, event, and relation timeline."""

    company_code: str
    company_name: str
    split: Literal["development", "held_out"]
    documents: tuple[TemporalDocumentTimelineDetail, ...] = Field(min_length=2)
    events: tuple[TemporalEventTimelineDetail, ...] = Field(min_length=1)
    relations: tuple[TemporalRelationTimelineDetail, ...] = Field(min_length=1)


class TemporalCapabilityBoundaryDetail(TemporalCorpusApiModel):
    """Explicitly disclose what M7 does and does not provide."""

    temporal_corpus_ready: Literal[True]
    temporal_rag_available: Literal[False]
    product_retrieval_available: Literal[False]
    production_embedding_selected: Literal[False]
    answer_generation_available: Literal[False]
    model_selection_status: Literal["MODEL_SELECTION_NOT_RUN"]
    adversarial_split_status: Literal["ADVERSARIAL_SPLIT_DEFERRED"]


class TemporalCorpusFoundationDetail(TemporalCorpusApiModel):
    """Complete compact audit projection for the M7 foundation."""

    status: Literal["TEMPORAL_CORPUS_READY"]
    corpus: TemporalCorpusIdentityDetail
    pipeline: TemporalPipelineDetail
    dataset: TemporalDatasetDetail
    timelines: tuple[TemporalCompanyTimelineDetail, ...] = Field(min_length=2)
    capability_boundary: TemporalCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)
