"""Read-only API contracts for the M21 final data and index foundation."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class FinalFoundationApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class FinalLabelCountDetail(FinalFoundationApiModel):
    label: str
    count: int = Field(ge=0)


class FinalSplitDetail(FinalFoundationApiModel):
    split: Literal["development", "held_out", "final_test", "adversarial"]
    company_count: int = Field(ge=1)
    document_count: int = Field(ge=1)
    event_chain_count: int = Field(ge=1)
    case_count: int = Field(ge=1)
    tuning_allowed: bool


class FinalIndustryDetail(FinalFoundationApiModel):
    industry: Literal["technology", "financials", "consumer"]
    benchmark_symbol: Literal["XLK", "XLF", "XLP"]
    company_count: int = Field(ge=1)
    document_count: int = Field(ge=1)


class FinalCorpusIdentityDetail(FinalFoundationApiModel):
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    fingerprint: str
    frozen_on: date
    split_policy: Literal["company_event_chain_isolated_with_final_holdback_v1"]
    company_count: Literal[11]
    industry_count: Literal[3]
    document_count: Literal[123]
    event_chain_count: Literal[31]
    parent_count: int = Field(ge=123)
    child_count: int = Field(ge=123)


class FinalSourceBoundaryDetail(FinalFoundationApiModel):
    sec_html_document_count: Literal[110]
    legacy_official_pdf_count: Literal[10]
    correction_pdf_count: Literal[3]
    source_html_preserved: Literal[True]
    viewer_pdf_is_projection: Literal[True]
    runtime_agent_network_access: Literal[False]


class FinalIndexDetail(FinalFoundationApiModel):
    candidate_id: Literal["qwen3-embedding-0.6b"]
    embedding_config_version: Literal["qwen3-embedding-0.6b-final-corpus-v1"]
    embedding_manifest_fingerprint: str
    index_config_version: Literal["elasticsearch-final-corpus-v1"]
    index_report_fingerprint: str
    index_name: str
    alias_name: Literal["alphalens_final_corpus_current"]
    indexed_child_count: int = Field(ge=123)
    engine_version: str
    analyzer: Literal["smartcn"]
    mapping_meta_verified: Literal[True]
    live_document_count_verified: Literal[True]
    live_alias_target_verified: Literal[True]


class FinalCapabilityBoundaryDetail(FinalFoundationApiModel):
    final_corpus_ready: Literal[True]
    final_dataset_ready: Literal[True]
    final_index_ready: Literal[True]
    final_test_tuning_forbidden: Literal[True]
    runtime_network_access: Literal[False]
    unified_eval_approved: Literal[False]
    production_approved: Literal[False]


class FinalCorpusFoundationDetail(FinalFoundationApiModel):
    status: Literal["FINAL_CORPUS_READY"]
    corpus: FinalCorpusIdentityDetail
    splits: tuple[FinalSplitDetail, ...] = Field(min_length=4, max_length=4)
    industries: tuple[FinalIndustryDetail, ...] = Field(min_length=3, max_length=3)
    source_boundary: FinalSourceBoundaryDetail
    index: FinalIndexDetail
    capability_boundary: FinalCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)


class FinalDatasetDetail(FinalFoundationApiModel):
    dataset_id: Literal["alphalens_final_gold"]
    dataset_version: Literal["alphalens_final_gold_v1"]
    fingerprint: str
    case_count: Literal[200]
    smoke_case_count: Literal[20]
    final_holdback_case_count: Literal[20]
    evidence_count: int = Field(ge=1)
    hard_negative_count: int = Field(ge=1)
    security_attack_count: int = Field(ge=1)
    categories: tuple[FinalLabelCountDetail, ...] = Field(min_length=6, max_length=6)
    splits: tuple[FinalLabelCountDetail, ...] = Field(min_length=4, max_length=4)
    annotation_methods: tuple[FinalLabelCountDetail, ...] = Field(min_length=1)
    stable_evidence_labels: Literal[True]
    final_test_tuning_forbidden: Literal[True]


class FinalMarketDetail(FinalFoundationApiModel):
    manifest_version: Literal["alphalens_final_market_calculations_v1"]
    fingerprint: str
    config_version: Literal["alphalens_final_market_v1"]
    calculation_method: Literal["first_aligned_close_on_or_after_event_v1"]
    calendar_code: Literal["XNYS"]
    company_count: Literal[10]
    benchmark_symbols: tuple[Literal["XLF", "XLK", "XLP"], ...]
    raw_snapshot_count: Literal[13]
    calculation_count: Literal[35]
    runtime_network_access: Literal[False]


class FinalEvaluationFoundationDetail(FinalFoundationApiModel):
    status: Literal["FINAL_EVALUATION_DATA_READY"]
    corpus_fingerprint: str
    dataset: FinalDatasetDetail
    market: FinalMarketDetail
    holdback_fingerprint: str
    capability_boundary: FinalCapabilityBoundaryDetail
    limitations: tuple[str, ...] = Field(min_length=1)
