"""Frozen M21 final-corpus, projection, split, and Evidence contracts."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Literal

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

_SHA256_PATTERN = r"^[0-9a-f]{64}$"
_DOCUMENT_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{2,127}$"
_BLOCK_ID_PATTERN = r"^block_[a-z0-9_-]+$"
_EVIDENCE_ID_PATTERN = r"^evidence_[a-z0-9_-]+$"
_ARTIFACT_ID_PATTERN = r"^artifact_[a-z0-9_-]+$"
_CIK_PATTERN = r"^[0-9]{10}$"
_ACCESSION_PATTERN = r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$"

FinalSplit = Literal["development", "held_out", "final_test", "adversarial"]
FinalIndustry = Literal["technology", "financials", "consumer"]


class FinalCorpusIntegrityError(RuntimeError):
    """Raised when canonical final-corpus bytes or scope invariants drift."""


class FinalCorpusModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FinalCorpusCompany(FinalCorpusModel):
    ordinal: int = Field(ge=0)
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=1, max_length=200)
    cik: str | None = Field(default=None, pattern=_CIK_PATTERN)
    industry: FinalIndustry
    benchmark_symbol: Literal["XLK", "XLF", "XLP"]
    split: FinalSplit


class FinalSourceIdentity(FinalCorpusModel):
    source_kind: Literal[
        "legacy_official_pdf",
        "legacy_correction_pdf",
        "sec_inline_xbrl_html",
    ]
    source_url: AnyHttpUrl
    allowed_host: str = Field(min_length=1, max_length=253)
    source_media_type: Literal["application/pdf", "text/html"]
    source_sha256: str = Field(pattern=_SHA256_PATTERN)
    source_size_bytes: int = Field(ge=1)
    source_file_name: str = Field(min_length=1, max_length=240)
    accession_number: str | None = Field(default=None, pattern=_ACCESSION_PATTERN)
    primary_document: str | None = Field(default=None, min_length=1, max_length=240)

    @model_validator(mode="after")
    def validate_source_kind(self) -> FinalSourceIdentity:
        host = self.source_url.host
        if host is None or host.lower() != self.allowed_host.lower():
            raise ValueError("source URL host must equal allowed_host")
        if self.source_url.scheme != "https":
            raise ValueError("final corpus sources must use HTTPS")
        if self.source_kind == "sec_inline_xbrl_html":
            if (
                self.source_media_type != "text/html"
                or self.accession_number is None
                or self.primary_document is None
                or self.allowed_host != "www.sec.gov"
            ):
                raise ValueError("SEC HTML sources require accession and primary document")
        elif (
            self.source_media_type != "application/pdf"
            or self.accession_number is not None
            or self.primary_document is not None
        ):
            raise ValueError("legacy PDF sources cannot carry SEC HTML identity")
        return self


class FinalViewerPdfIdentity(FinalCorpusModel):
    viewer_kind: Literal["source_pdf", "pymupdf_html_projection"]
    pdf_sha256: str = Field(pattern=_SHA256_PATTERN)
    pdf_size_bytes: int = Field(ge=1)
    page_count: int = Field(ge=1)
    renderer_name: str | None = Field(default=None, max_length=120)
    renderer_version: str | None = Field(default=None, max_length=80)
    renderer_config_version: str | None = Field(default=None, max_length=120)
    renderer_fingerprint: str | None = Field(default=None, pattern=_SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_viewer_kind(self) -> FinalViewerPdfIdentity:
        renderer_values = (
            self.renderer_name,
            self.renderer_version,
            self.renderer_config_version,
            self.renderer_fingerprint,
        )
        if self.viewer_kind == "source_pdf" and any(value is not None for value in renderer_values):
            raise ValueError("source PDF identity cannot claim a renderer")
        if self.viewer_kind == "pymupdf_html_projection" and any(
            value is None for value in renderer_values
        ):
            raise ValueError("HTML projection requires a complete renderer identity")
        return self


class StableEvidenceAnchor(FinalCorpusModel):
    evidence_id: str = Field(pattern=_EVIDENCE_ID_PATTERN)
    document_id: str = Field(pattern=_DOCUMENT_ID_PATTERN)
    block_id: str = Field(pattern=_BLOCK_ID_PATTERN)
    artifact_id: str | None = Field(default=None, pattern=_ARTIFACT_ID_PATTERN)
    page_number: int = Field(ge=1)
    quote: str = Field(min_length=1, max_length=1200)
    quote_sha256: str = Field(pattern=_SHA256_PATTERN)
    evidence_kind: Literal["repurchase", "correction", "source_context", "multimodal"]

    @model_validator(mode="after")
    def validate_quote_hash(self) -> StableEvidenceAnchor:
        if hashlib.sha256(self.quote.encode("utf-8")).hexdigest() != self.quote_sha256:
            raise ValueError("Evidence quote SHA-256 does not match UTF-8 quote")
        if (self.evidence_kind == "multimodal") != (self.artifact_id is not None):
            raise ValueError("Only multimodal Evidence may bind an Artifact ID")
        return self


class FinalCorpusDocument(FinalCorpusModel):
    ordinal: int = Field(ge=0)
    document_id: str = Field(pattern=_DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    company_name: str = Field(min_length=1, max_length=200)
    industry: FinalIndustry
    benchmark_symbol: Literal["XLK", "XLF", "XLP"]
    split: FinalSplit
    title: str = Field(min_length=1, max_length=500)
    document_type: Literal["10-K", "10-Q", "10-Q/A"]
    event_types: tuple[Literal["share_repurchase", "correction"], ...] = Field(min_length=1)
    filing_date: date
    report_date: date
    report_period: str = Field(min_length=1, max_length=80)
    source: FinalSourceIdentity
    viewer_pdf: FinalViewerPdfIdentity
    parser_name: Literal["PyMuPDF"]
    parser_version: Literal["1.28.0"]
    parser_config_version: str = Field(min_length=1, max_length=120)
    parser_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    parse_quality: float = Field(ge=0, le=1)
    document_ir_sha256: str = Field(pattern=_SHA256_PATTERN)
    chunk_config_version: str = Field(min_length=1, max_length=120)
    chunk_config_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    chunk_set_sha256: str = Field(pattern=_SHA256_PATTERN)
    parent_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    text_character_count: int = Field(ge=1)
    evidence_anchors: tuple[StableEvidenceAnchor, ...] = ()
    legacy_manifest_file_name: str | None = Field(default=None, max_length=180)

    @model_validator(mode="after")
    def validate_document_identity(self) -> FinalCorpusDocument:
        if self.source.source_kind == "sec_inline_xbrl_html":
            if self.viewer_pdf.viewer_kind != "pymupdf_html_projection":
                raise ValueError("SEC HTML requires a deterministic viewer projection")
            if self.legacy_manifest_file_name is not None:
                raise ValueError("SEC HTML documents cannot reference a legacy Manifest")
        else:
            if (
                self.viewer_pdf.viewer_kind != "source_pdf"
                or self.source.source_sha256 != self.viewer_pdf.pdf_sha256
                or self.source.source_size_bytes != self.viewer_pdf.pdf_size_bytes
                or self.legacy_manifest_file_name is None
            ):
                raise ValueError("legacy PDF document identity is inconsistent")
        if "share_repurchase" in self.event_types and not any(
            anchor.evidence_kind == "repurchase" for anchor in self.evidence_anchors
        ):
            raise ValueError("share-repurchase documents require a stable Evidence anchor")
        if any(anchor.document_id != self.document_id for anchor in self.evidence_anchors):
            raise ValueError("Evidence anchor belongs to a different document")
        return self


class FinalCorpusEventChain(FinalCorpusModel):
    ordinal: int = Field(ge=0)
    event_chain_id: str = Field(pattern=r"^event_[a-z0-9_-]+$")
    company_code: str = Field(min_length=1, max_length=32)
    event_type: Literal["share_repurchase", "correction"]
    split: FinalSplit
    document_ids: tuple[str, ...] = Field(min_length=2)
    evidence_ids: tuple[str, ...] = Field(min_length=2)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_chain(self) -> FinalCorpusEventChain:
        if len(self.document_ids) != len(set(self.document_ids)) or len(self.evidence_ids) != len(
            set(self.evidence_ids)
        ):
            raise ValueError("event-chain document and Evidence IDs must be unique")
        if self.end_date < self.start_date:
            raise ValueError("event-chain dates are reversed")
        return self


class FinalCorpusManifest(FinalCorpusModel):
    schema_version: Literal["1.0"]
    corpus_id: Literal["alphalens_final_corpus"]
    corpus_version: Literal["alphalens_final_corpus_v1"]
    frozen_on: date
    report_date_from: date
    report_date_to: date
    filing_date_cutoff: date
    split_policy: Literal["company_event_chain_isolated_with_final_holdback_v1"]
    companies: tuple[FinalCorpusCompany, ...]
    documents: tuple[FinalCorpusDocument, ...]
    event_chains: tuple[FinalCorpusEventChain, ...]
    sec_submission_snapshot_sha256s: tuple[str, ...] = Field(min_length=1)
    legacy_temporal_corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    legacy_correction_corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @property
    def fingerprint(self) -> str:
        return final_corpus_manifest_sha256(canonical_final_corpus_manifest_bytes(self))


def canonical_final_corpus_manifest_bytes(manifest: FinalCorpusManifest) -> bytes:
    return (
        json.dumps(
            manifest.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def final_corpus_manifest_sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def parse_final_corpus_manifest_bytes(payload: bytes) -> FinalCorpusManifest:
    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FinalCorpusIntegrityError("Final corpus Manifest is not UTF-8.") from error
    try:
        manifest = FinalCorpusManifest.model_validate_json(decoded)
    except ValidationError as error:
        raise FinalCorpusIntegrityError(
            "Final corpus Manifest does not satisfy schema 1.0."
        ) from error
    if canonical_final_corpus_manifest_bytes(manifest) != payload:
        raise FinalCorpusIntegrityError("Final corpus Manifest is not canonical.")
    return manifest


def validate_final_corpus_manifest(manifest: FinalCorpusManifest) -> None:
    companies = manifest.companies
    documents = manifest.documents
    chains = manifest.event_chains
    if [value.ordinal for value in companies] != list(range(len(companies))):
        raise FinalCorpusIntegrityError("Company ordinals are not contiguous.")
    if [value.ordinal for value in documents] != list(range(len(documents))):
        raise FinalCorpusIntegrityError("Document ordinals are not contiguous.")
    if [value.ordinal for value in chains] != list(range(len(chains))):
        raise FinalCorpusIntegrityError("Event-chain ordinals are not contiguous.")
    company_by_code = {value.company_code: value for value in companies}
    document_by_id = {value.document_id: value for value in documents}
    evidence_owner = {
        anchor.evidence_id: document.document_id
        for document in documents
        for anchor in document.evidence_anchors
    }
    evidence_ids = set(evidence_owner)
    if len(company_by_code) != len(companies):
        raise FinalCorpusIntegrityError("Company codes are not unique.")
    if len(document_by_id) != len(documents):
        raise FinalCorpusIntegrityError("Document IDs are not unique.")
    if len(evidence_ids) != sum(len(value.evidence_anchors) for value in documents):
        raise FinalCorpusIntegrityError("Evidence IDs are not unique.")
    if len(manifest.sec_submission_snapshot_sha256s) != len(
        set(manifest.sec_submission_snapshot_sha256s)
    ) or any(
        not re.fullmatch(_SHA256_PATTERN, value)
        for value in manifest.sec_submission_snapshot_sha256s
    ):
        raise FinalCorpusIntegrityError(
            "SEC submission snapshot identities are invalid or duplicated."
        )
    expected_company_codes = {
        "AAPL",
        "MSFT",
        "JPM",
        "WMT",
        "KO",
        "NVDA",
        "GS",
        "COST",
        "GOOGL",
        "BAC",
        "TRU",
    }
    if len(companies) != 11 or set(company_by_code) != expected_company_codes:
        raise FinalCorpusIntegrityError("Final corpus v1 requires the frozen 11-company universe.")
    if {value.industry for value in companies} != {
        "technology",
        "financials",
        "consumer",
    }:
        raise FinalCorpusIntegrityError("Final scope requires the frozen three industries.")
    if len(documents) != 123:
        raise FinalCorpusIntegrityError("Final corpus v1 requires exactly 123 documents.")
    if len(chains) != 31:
        raise FinalCorpusIntegrityError("Final corpus v1 requires exactly 31 event chains.")
    if {value.split for value in companies} != {
        "development",
        "held_out",
        "final_test",
        "adversarial",
    }:
        raise FinalCorpusIntegrityError("All four company-isolated splits are required.")
    company_split_counts = {
        split: sum(value.split == split for value in companies)
        for split in ("development", "held_out", "final_test", "adversarial")
    }
    if company_split_counts != {
        "development": 5,
        "held_out": 3,
        "final_test": 2,
        "adversarial": 1,
    }:
        raise FinalCorpusIntegrityError("Final company split counts have drifted.")
    document_split_counts = {
        split: sum(value.split == split for value in documents)
        for split in ("development", "held_out", "final_test", "adversarial")
    }
    if document_split_counts != {
        "development": 60,
        "held_out": 36,
        "final_test": 24,
        "adversarial": 3,
    }:
        raise FinalCorpusIntegrityError("Final document split counts have drifted.")
    source_kind_counts = {
        source_kind: sum(value.source.source_kind == source_kind for value in documents)
        for source_kind in (
            "sec_inline_xbrl_html",
            "legacy_official_pdf",
            "legacy_correction_pdf",
        )
    }
    if source_kind_counts != {
        "sec_inline_xbrl_html": 110,
        "legacy_official_pdf": 10,
        "legacy_correction_pdf": 3,
    }:
        raise FinalCorpusIntegrityError("Final source/projection composition has drifted.")
    for document in documents:
        company = company_by_code.get(document.company_code)
        if company is None:
            raise FinalCorpusIntegrityError("Document references an unknown company.")
        if (
            document.company_name != company.company_name
            or document.industry != company.industry
            or document.benchmark_symbol != company.benchmark_symbol
            or document.split != company.split
        ):
            raise FinalCorpusIntegrityError("Document metadata conflicts with company split.")
        if not manifest.report_date_from <= document.report_date <= manifest.report_date_to:
            raise FinalCorpusIntegrityError("Document report date is outside final scope.")
        if document.filing_date > manifest.filing_date_cutoff:
            raise FinalCorpusIntegrityError("Document filing date exceeds the frozen cutoff.")
    assigned_documents: set[str] = set()
    for chain in chains:
        company = company_by_code.get(chain.company_code)
        if company is None or chain.split != company.split:
            raise FinalCorpusIntegrityError("Event chain crosses a company split.")
        chain_documents = [document_by_id.get(value) for value in chain.document_ids]
        if any(value is None for value in chain_documents):
            raise FinalCorpusIntegrityError("Event chain references an unknown document.")
        if any(
            value is not None
            and (
                value.company_code != chain.company_code
                or value.split != chain.split
                or chain.event_type not in value.event_types
            )
            for value in chain_documents
        ):
            raise FinalCorpusIntegrityError("Event chain crosses company or event scope.")
        if any(value not in evidence_ids for value in chain.evidence_ids):
            raise FinalCorpusIntegrityError("Event chain references unknown Evidence.")
        if len(chain.evidence_ids) != len(chain.document_ids) or {
            evidence_owner[value] for value in chain.evidence_ids
        } != set(chain.document_ids):
            raise FinalCorpusIntegrityError(
                "Event-chain Evidence must map one-to-one to its documents."
            )
        concrete_documents = [value for value in chain_documents if value is not None]
        if chain.start_date != min(
            value.report_date for value in concrete_documents
        ) or chain.end_date != max(value.report_date for value in concrete_documents):
            raise FinalCorpusIntegrityError("Event-chain date boundaries have drifted.")
        expected_chain_size = 3 if chain.event_type == "correction" else 4
        if len(chain.document_ids) != expected_chain_size:
            raise FinalCorpusIntegrityError("Event-chain document count has drifted.")
        overlap = assigned_documents.intersection(chain.document_ids)
        if overlap:
            raise FinalCorpusIntegrityError("A document is assigned to multiple event chains.")
        assigned_documents.update(chain.document_ids)
    if assigned_documents != set(document_by_id):
        raise FinalCorpusIntegrityError("Every final-corpus document must belong to one chain.")
    chain_split_counts = {
        split: sum(value.split == split for value in chains)
        for split in ("development", "held_out", "final_test", "adversarial")
    }
    if chain_split_counts != {
        "development": 15,
        "held_out": 9,
        "final_test": 6,
        "adversarial": 1,
    }:
        raise FinalCorpusIntegrityError("Final event-chain split counts have drifted.")
    if sum(value.event_type == "share_repurchase" for value in chains) != 30:
        raise FinalCorpusIntegrityError("Final corpus requires 30 repurchase chains.")
    sec_company_codes = {value.company_code for value in companies if value.company_code != "TRU"}
    for company_code in sec_company_codes:
        company_documents = [value for value in documents if value.company_code == company_code]
        if len(company_documents) != 12:
            raise FinalCorpusIntegrityError("Each SEC company requires exactly 12 filings.")
        if (
            sum(value.document_type == "10-K" for value in company_documents) != 4
            or sum(value.document_type == "10-Q" for value in company_documents) != 8
        ):
            raise FinalCorpusIntegrityError("Each SEC company requires four 10-K and eight 10-Q.")
        annual_years = {
            value.report_date.year for value in company_documents if value.document_type == "10-K"
        }
        if annual_years != {2022, 2023, 2024, 2025}:
            raise FinalCorpusIntegrityError("Each SEC company requires 2022-2025 annuals.")
    if not any(value.event_type == "correction" for value in chains):
        raise FinalCorpusIntegrityError("The final corpus requires a correction chain.")
    if any(not value.evidence_anchors for value in documents):
        raise FinalCorpusIntegrityError(
            "Every final-corpus document requires at least one stable Evidence anchor."
        )
