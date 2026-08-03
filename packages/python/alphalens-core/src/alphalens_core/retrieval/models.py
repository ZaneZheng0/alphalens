"""Controlled online retrieval, query routing, and ContextPack contracts."""

import hashlib
import json
import math
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.chunks import ChildChunk, ChunkSourceSpan
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

ONLINE_CONFIG_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"
ONLINE_TRACE_ID_PATTERN = SHA256_PATTERN
QueryRoute = Literal["text_rag", "temporal_rag", "agentic_mixed", "multimodal"]
QueryExecutionStatus = Literal[
    "EXECUTE",
    "CLARIFICATION_REQUIRED",
    "REFUSED",
    "ROUTE_DEFERRED",
]
QueryLanguage = Literal["en", "zh-CN"]


class ControlledRetrievalError(ValueError):
    """Raised when the M12 Config or deterministic domain input is invalid."""


class ControlledRetrievalModel(BaseModel):
    """Immutable strict base for the controlled online retrieval domain."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ControlledUpstreamIdentity(ControlledRetrievalModel):
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    batch_report_version: str
    batch_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_config_version: str
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_runtime_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_version: str
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_identity: str = Field(pattern=SHA256_PATTERN)
    index_name: str
    index_alias: str
    hybrid_report_version: Literal["hybrid_retrieval_foundation_v1"]
    hybrid_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    hybrid_run_id: str = Field(pattern=SHA256_PATTERN)
    reranker_report_version: Literal["reranker_selection_foundation_v1"]
    reranker_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    reranker_run_id: str = Field(pattern=SHA256_PATTERN)
    reranker_decision: Literal["NO_RERANKER_PASSED"]


class SupportedCompany(ControlledRetrievalModel):
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=2, max_length=200)
    aliases: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_company(self) -> "SupportedCompany":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("supported company code must be uppercase and trimmed")
        normalized_aliases = tuple(alias.strip() for alias in self.aliases)
        if any(not alias for alias in normalized_aliases):
            raise ValueError("supported company aliases cannot be blank")
        if len({alias.casefold() for alias in normalized_aliases}) != len(
            normalized_aliases
        ):
            raise ValueError("supported company aliases must be unique")
        return self


class ControlledQueryPolicy(ControlledRetrievalModel):
    normalization: Literal["nfkc_trim_collapse_whitespace_v1"]
    minimum_characters: int = Field(ge=1, le=100)
    maximum_characters: int = Field(ge=10, le=10_000)
    supported_document_types: tuple[str, ...] = Field(min_length=1)
    executable_routes: tuple[QueryRoute, ...] = Field(min_length=1)
    deferred_routes: tuple[QueryRoute, ...] = Field(min_length=1)
    refusal_terms: tuple[str, ...] = Field(min_length=1)
    temporal_terms: tuple[str, ...] = Field(min_length=1)
    agentic_terms: tuple[str, ...] = Field(min_length=1)
    multimodal_terms: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_policy(self) -> "ControlledQueryPolicy":
        if self.minimum_characters > self.maximum_characters:
            raise ValueError("query character limits are reversed")
        if set(self.executable_routes) & set(self.deferred_routes):
            raise ValueError("executable and deferred routes must not overlap")
        if set(self.executable_routes) | set(self.deferred_routes) != {
            "text_rag",
            "temporal_rag",
            "agentic_mixed",
            "multimodal",
        }:
            raise ValueError("query policy must account for every fixed route")
        for label, terms in (
            ("refusal", self.refusal_terms),
            ("temporal", self.temporal_terms),
            ("agentic", self.agentic_terms),
            ("multimodal", self.multimodal_terms),
        ):
            if any(term != term.strip() or not term for term in terms):
                raise ValueError(f"{label} terms must be non-empty and trimmed")
            if len({term.casefold() for term in terms}) != len(terms):
                raise ValueError(f"{label} terms must be unique")
        if len(set(self.supported_document_types)) != len(
            self.supported_document_types
        ):
            raise ValueError("supported document types must be unique")
        return self


class ControlledRetrievalParameters(ControlledRetrievalModel):
    bm25_fields: tuple[str, ...] = Field(min_length=1)
    bm25_top_k: int = Field(ge=1, le=100)
    bm25_score_precision_decimals: int = Field(ge=0, le=15)
    dense_vector_field: Literal["dense_vector"]
    dense_dimensions: Literal[1024]
    dense_top_k: int = Field(ge=1, le=100)
    dense_num_candidates: int = Field(ge=1, le=10_000)
    dense_score_precision_decimals: int = Field(ge=0, le=15)
    rrf_rank_constant: int = Field(ge=1, le=1_000)
    rrf_bm25_weight: float = Field(gt=0)
    rrf_dense_weight: float = Field(gt=0)
    rrf_top_k: int = Field(ge=1, le=100)
    rrf_score_precision_decimals: int = Field(ge=0, le=15)
    tie_breaker: Literal["score_desc_chunk_id_asc"]

    @model_validator(mode="after")
    def validate_parameters(self) -> "ControlledRetrievalParameters":
        if self.dense_num_candidates < self.dense_top_k:
            raise ValueError("Dense num_candidates must be at least Dense top_k")
        if not math.isfinite(self.rrf_bm25_weight) or not math.isfinite(
            self.rrf_dense_weight
        ):
            raise ValueError("RRF weights must be finite")
        return self


class ControlledContextCompilerConfig(ControlledRetrievalModel):
    evidence_limit: int = Field(ge=1, le=20)
    parent_group_limit: int = Field(ge=1, le=20)
    neighbor_window: int = Field(ge=0, le=5)
    budget_units: int = Field(ge=100, le=100_000)
    citation_prefix: Literal["E"]
    deduplicate_within_document_by_content_hash: Literal[True]
    exact_model_tokens: Literal[False]


class ControlledRetrievalBoundaries(ControlledRetrievalModel):
    allowed_company_codes: tuple[str, ...] = Field(min_length=1)
    reranker_execution_allowed: Literal[False]
    answer_generation_enabled: Literal[False]
    temporal_relation_resolution_enabled: Literal[False]
    agent_tools_enabled: Literal[False]
    multimodal_enabled: Literal[False]
    production_approved: Literal[False]
    retrieval_quality_claimable: Literal[False]


class ControlledRetrievalConfig(ControlledRetrievalModel):
    schema_version: Literal["1.0"]
    config_version: Literal["controlled-online-retrieval-v1"]
    purpose: Literal["CONTROLLED_ONLINE_RETRIEVAL"]
    upstream: ControlledUpstreamIdentity
    supported_companies: tuple[SupportedCompany, ...] = Field(min_length=1)
    query_policy: ControlledQueryPolicy
    retrieval: ControlledRetrievalParameters
    context_compiler: ControlledContextCompilerConfig
    boundaries: ControlledRetrievalBoundaries

    @model_validator(mode="after")
    def validate_config(self) -> "ControlledRetrievalConfig":
        company_codes = tuple(
            company.company_code for company in self.supported_companies
        )
        if len(company_codes) != len(set(company_codes)):
            raise ValueError("supported company codes must be unique")
        if company_codes != self.boundaries.allowed_company_codes:
            raise ValueError(
                "supported companies must match the allowed-company boundary"
            )
        aliases = [
            alias.casefold()
            for company in self.supported_companies
            for alias in company.aliases
        ]
        if len(aliases) != len(set(aliases)):
            raise ValueError("company aliases must be globally unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_controlled_retrieval_config_bytes(self)
        ).hexdigest()


class ControlledQueryInput(ControlledRetrievalModel):
    raw_query: str
    explicit_company_code: str | None = None
    document_types: tuple[str, ...] = ()
    published_from: date | None = None
    published_to: date | None = None
    as_of: date | None = None
    reference_date: date

    @model_validator(mode="after")
    def validate_input(self) -> "ControlledQueryInput":
        if (
            self.explicit_company_code is not None
            and self.explicit_company_code
            != self.explicit_company_code.strip().upper()
        ):
            raise ValueError("explicit company code must be uppercase and trimmed")
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("requested document types must be unique")
        if (
            self.published_from is not None
            and self.published_to is not None
            and self.published_from > self.published_to
        ):
            raise ValueError("published_from cannot be after published_to")
        return self


class TemporalQueryResolution(ControlledRetrievalModel):
    as_of: date | None = None
    published_from: date | None = None
    published_to: date | None = None
    report_year: int | None = Field(default=None, ge=1900, le=2200)
    latest_only: bool
    date_mentions: tuple[str, ...] = ()
    sort_constraint: Literal["relevance", "published_date_desc"]


class QueryResolution(ControlledRetrievalModel):
    status: QueryExecutionStatus
    raw_query: str
    normalized_query: str
    language: QueryLanguage
    route: QueryRoute
    company_code: str | None
    detected_company_codes: tuple[str, ...]
    document_types: tuple[str, ...]
    event_type: Literal["share_repurchase"] | None
    temporal: TemporalQueryResolution
    reason_codes: tuple[str, ...] = Field(min_length=1)
    user_message: str

    @model_validator(mode="after")
    def validate_resolution(self) -> "QueryResolution":
        if self.status == "EXECUTE":
            if self.company_code is None:
                raise ValueError("executable query must resolve exactly one company")
            if self.route not in {"text_rag", "temporal_rag"}:
                raise ValueError("only text or temporal RAG may execute in M12")
        elif self.status == "REFUSED" and self.company_code is not None:
            raise ValueError("refused query must not expose a selected company")
        return self


class RetrievalDocumentMetadata(ControlledRetrievalModel):
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=2, max_length=200)
    title: str = Field(min_length=2, max_length=500)
    document_type: str = Field(min_length=1, max_length=64)
    report_period: str | None = Field(default=None, max_length=100)
    published_date: date
    source_hash: str


class OnlineRetrievalResult(ControlledRetrievalModel):
    rank: int = Field(ge=1)
    score: float
    chunk_id: str
    parent_chunk_id: str
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    document_type: str = Field(min_length=1, max_length=64)
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    content_excerpt: str = Field(min_length=1, max_length=320)
    source_spans: tuple[ChunkSourceSpan, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_result(self) -> "OnlineRetrievalResult":
        if not math.isfinite(self.score):
            raise ValueError("online retrieval score must be finite")
        return self


class OnlineRrfContribution(ControlledRetrievalModel):
    source: Literal["bm25", "dense"]
    source_rank: int = Field(ge=1)
    source_score: float
    weight: float = Field(gt=0)
    contribution: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_contribution(self) -> "OnlineRrfContribution":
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


class OnlineRrfTrace(ControlledRetrievalModel):
    rank: int = Field(ge=1)
    score: float = Field(gt=0)
    chunk_id: str
    contributions: tuple[OnlineRrfContribution, ...] = Field(min_length=1)


class ContextEvidence(ControlledRetrievalModel):
    evidence_id: str = Field(pattern=r"^E[1-9][0-9]*$")
    retrieval_rank: int = Field(ge=1)
    retrieval_score: float
    chunk_id: str
    parent_chunk_id: str
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str
    title: str
    document_type: str
    report_period: str | None
    published_date: date
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...] = Field(min_length=1)
    quote: str = Field(min_length=1)
    source_spans: tuple[ChunkSourceSpan, ...] = Field(min_length=1)


class ContextEvidenceGroup(ControlledRetrievalModel):
    group_id: str = Field(pattern=r"^G[1-9][0-9]*$")
    parent_chunk_id: str
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str
    title: str
    document_type: str
    report_period: str | None
    published_date: date
    section_path: tuple[str, ...] = Field(min_length=1)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    context_mode: Literal["parent_full", "child_window", "child_only"]
    context_text: str = Field(min_length=1)
    context_units: int = Field(ge=1)
    neighbor_child_ids: tuple[str, ...]
    evidence: tuple[ContextEvidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_group(self) -> "ContextEvidenceGroup":
        if self.page_end < self.page_start:
            raise ValueError("Context group page range is reversed")
        return self


class ContextCoverageItem(ControlledRetrievalModel):
    requirement: Literal["query_evidence"]
    status: Literal["COVERED", "MISSING"]
    evidence_ids: tuple[str, ...]
    note: str

    @model_validator(mode="after")
    def validate_coverage(self) -> "ContextCoverageItem":
        if self.status == "COVERED" and not self.evidence_ids:
            raise ValueError("covered Context requirement needs Evidence IDs")
        if self.status == "MISSING" and self.evidence_ids:
            raise ValueError("missing Context requirement cannot cite Evidence")
        return self


class ContextBudget(ControlledRetrievalModel):
    unit_name: Literal["unicode-budget"]
    unit_version: Literal["1.0"]
    maximum_units: int = Field(ge=1)
    used_units: int = Field(ge=0)
    remaining_units: int = Field(ge=0)
    exact_model_tokens: Literal[False]

    @model_validator(mode="after")
    def validate_budget(self) -> "ContextBudget":
        if self.used_units + self.remaining_units != self.maximum_units:
            raise ValueError("Context budget accounting does not balance")
        return self


class ContextPack(ControlledRetrievalModel):
    schema_version: Literal["1.0"]
    query: str
    route: Literal["text_rag", "temporal_rag"]
    company_code: str
    coverage: tuple[ContextCoverageItem, ...] = Field(min_length=1)
    evidence_groups: tuple[ContextEvidenceGroup, ...]
    assumptions: tuple[str, ...]
    allowed_citation_ids: tuple[str, ...]
    budget: ContextBudget
    reranker_applied: Literal[False]
    temporal_relation_resolution_applied: Literal[False]
    answer_generation_allowed: Literal[False]

    @model_validator(mode="after")
    def validate_context_pack(self) -> "ContextPack":
        evidence_ids = tuple(
            evidence.evidence_id
            for group in self.evidence_groups
            for evidence in group.evidence
        )
        if evidence_ids != self.allowed_citation_ids:
            raise ValueError(
                "ContextPack allowed Citation IDs must match Evidence order"
            )
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("ContextPack Evidence IDs must be unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_context_pack_bytes(self)).hexdigest()


def load_controlled_retrieval_config(path: Path) -> ControlledRetrievalConfig:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise ControlledRetrievalError(
            f"controlled retrieval config {resolved} does not exist"
        )
    try:
        return ControlledRetrievalConfig.model_validate_json(
            resolved.read_text(encoding="utf-8")
        )
    except (OSError, ValidationError) as error:
        raise ControlledRetrievalError(
            f"controlled retrieval config {resolved} is invalid"
        ) from error


def canonical_controlled_retrieval_config_bytes(
    config: ControlledRetrievalConfig,
) -> bytes:
    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_context_pack_bytes(context_pack: ContextPack) -> bytes:
    payload = json.dumps(
        context_pack.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def retrieval_result_from_child(
    *,
    rank: int,
    score: float,
    child: ChildChunk,
    document: RetrievalDocumentMetadata,
) -> OnlineRetrievalResult:
    normalized = " ".join(f"{child.context_prefix}\n{child.content}".split())
    excerpt = normalized if len(normalized) <= 320 else f"{normalized[:319]}…"
    return OnlineRetrievalResult(
        rank=rank,
        score=score,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.published_date,
        page_number=child.page_number,
        section_path=child.section_path,
        content_hash=child.content_hash,
        content_excerpt=excerpt,
        source_spans=child.source_spans,
    )
