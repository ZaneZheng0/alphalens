from __future__ import annotations

import hashlib
from datetime import date

import pytest
from alphalens_core.final_corpus import (
    FinalCorpusCompany,
    FinalCorpusDocument,
    FinalCorpusEventChain,
    FinalCorpusIntegrityError,
    FinalCorpusManifest,
    FinalSourceIdentity,
    FinalViewerPdfIdentity,
    StableEvidenceAnchor,
    canonical_final_corpus_manifest_bytes,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from pydantic import AnyHttpUrl, TypeAdapter


def test_evidence_anchor_rejects_quote_hash_drift() -> None:
    with pytest.raises(ValueError, match="quote SHA-256"):
        _anchor("document_alpha", quote_hash="0" * 64)


def test_sec_source_requires_projection_identity() -> None:
    with pytest.raises(ValueError, match="SEC HTML requires"):
        _document(
            source=_sec_source(),
            viewer=FinalViewerPdfIdentity(
                viewer_kind="source_pdf",
                pdf_sha256="2" * 64,
                pdf_size_bytes=10,
                page_count=1,
            ),
        )


def test_only_multimodal_evidence_may_bind_artifact() -> None:
    values = _anchor("document_alpha").model_dump(mode="python")
    values["artifact_id"] = "artifact_document_alpha_chart_00"
    with pytest.raises(ValueError, match="Only multimodal Evidence"):
        StableEvidenceAnchor.model_validate(values)

    values["evidence_kind"] = "multimodal"
    assert StableEvidenceAnchor.model_validate(values).artifact_id == values["artifact_id"]


def test_canonical_final_corpus_bytes_reject_pretty_json() -> None:
    manifest = _small_manifest()
    payload = canonical_final_corpus_manifest_bytes(manifest)
    assert parse_final_corpus_manifest_bytes(payload) == manifest
    with pytest.raises(FinalCorpusIntegrityError, match="not canonical"):
        parse_final_corpus_manifest_bytes(payload.replace(b'",', b'", '))


def test_final_scope_validator_rejects_vertical_slice() -> None:
    with pytest.raises(FinalCorpusIntegrityError, match="11-company universe"):
        validate_final_corpus_manifest(_small_manifest())


def _anchor(
    document_id: str,
    *,
    quote_hash: str | None = None,
) -> StableEvidenceAnchor:
    quote = "Issuer purchases and share repurchases were disclosed."
    return StableEvidenceAnchor(
        evidence_id=f"evidence_{document_id.removeprefix('document_')}_repurchase",
        document_id=document_id,
        block_id=f"block_{document_id.removeprefix('document_')}_p0001_b0001",
        page_number=1,
        quote=quote,
        quote_sha256=quote_hash or hashlib.sha256(quote.encode()).hexdigest(),
        evidence_kind="repurchase",
    )


def _sec_source() -> FinalSourceIdentity:
    return FinalSourceIdentity(
        source_kind="sec_inline_xbrl_html",
        source_url=TypeAdapter(AnyHttpUrl).validate_python(
            "https://www.sec.gov/Archives/edgar/data/1/2/example.htm"
        ),
        allowed_host="www.sec.gov",
        source_media_type="text/html",
        source_sha256="1" * 64,
        source_size_bytes=10,
        source_file_name="example.htm",
        accession_number="0000000001-22-000001",
        primary_document="example.htm",
    )


def _document(
    *,
    source: FinalSourceIdentity | None = None,
    viewer: FinalViewerPdfIdentity | None = None,
) -> FinalCorpusDocument:
    return FinalCorpusDocument(
        ordinal=0,
        document_id="document_alpha",
        company_code="ALPHA",
        company_name="Alpha Corp.",
        industry="technology",
        benchmark_symbol="XLK",
        split="development",
        title="Alpha Form 10-K",
        document_type="10-K",
        event_types=("share_repurchase",),
        filing_date=date(2022, 2, 1),
        report_date=date(2022, 1, 1),
        report_period="period-ending-2022-01-01",
        source=source or _sec_source(),
        viewer_pdf=viewer
        or FinalViewerPdfIdentity(
            viewer_kind="pymupdf_html_projection",
            pdf_sha256="2" * 64,
            pdf_size_bytes=10,
            page_count=1,
            renderer_name="PyMuPDF HTML5 to PDF",
            renderer_version="1.28.0",
            renderer_config_version="projection-v1",
            renderer_fingerprint="3" * 64,
        ),
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint="4" * 64,
        parse_status="PARSED",
        parse_quality=1,
        document_ir_sha256="5" * 64,
        chunk_config_version="parent-child-filings-v2",
        chunk_config_fingerprint="6" * 64,
        chunk_set_sha256="7" * 64,
        parent_count=1,
        child_count=1,
        text_character_count=10,
        evidence_anchors=(_anchor("document_alpha"),),
    )


def _small_manifest() -> FinalCorpusManifest:
    company = FinalCorpusCompany(
        ordinal=0,
        company_code="ALPHA",
        company_name="Alpha Corp.",
        cik="0000000001",
        industry="technology",
        benchmark_symbol="XLK",
        split="development",
    )
    document = _document()
    chain = FinalCorpusEventChain(
        ordinal=0,
        event_chain_id="event_alpha_repurchase",
        company_code="ALPHA",
        event_type="share_repurchase",
        split="development",
        document_ids=("document_alpha", "document_beta"),
        evidence_ids=(
            document.evidence_anchors[0].evidence_id,
            "evidence_beta_repurchase",
        ),
        start_date=date(2022, 1, 1),
        end_date=date(2022, 2, 1),
    )
    return FinalCorpusManifest(
        schema_version="1.0",
        corpus_id="alphalens_final_corpus",
        corpus_version="alphalens_final_corpus_v1",
        frozen_on=date(2026, 8, 5),
        report_date_from=date(2022, 1, 1),
        report_date_to=date(2025, 12, 31),
        filing_date_cutoff=date(2026, 6, 30),
        split_policy="company_event_chain_isolated_with_final_holdback_v1",
        companies=(company,),
        documents=(document,),
        event_chains=(chain,),
        sec_submission_snapshot_sha256s=("a" * 64,),
        legacy_temporal_corpus_fingerprint="8" * 64,
        legacy_correction_corpus_fingerprint="9" * 64,
        production_approved=False,
        limitations=("unit fixture",),
    )
