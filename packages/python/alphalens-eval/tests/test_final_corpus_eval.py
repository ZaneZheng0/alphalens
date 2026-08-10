from __future__ import annotations

import hashlib
from datetime import date, timedelta
from typing import Literal, cast

import pytest
from alphalens_core.final_corpus import (
    FinalCorpusCompany,
    FinalCorpusDocument,
    FinalCorpusEventChain,
    FinalCorpusManifest,
    FinalSourceIdentity,
    FinalViewerPdfIdentity,
    StableEvidenceAnchor,
)
from alphalens_eval.final_corpus import (
    FinalDatasetIntegrityError,
    FinalEvalCategory,
    FinalEvalSplit,
    FinalEvidenceReference,
    FinalExpectedCalculation,
    FinalExpectedRoute,
    FinalExpectedStatus,
    FinalGoldCase,
    FinalGoldDataset,
    FinalHardNegativeReference,
    canonical_final_gold_dataset_bytes,
    parse_final_gold_dataset_bytes,
    validate_final_dataset_against_corpus,
)
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError


def test_final_dataset_is_canonical_and_cross_validated() -> None:
    corpus = _corpus()
    dataset = _dataset(corpus)
    payload = canonical_final_gold_dataset_bytes(dataset)

    assert parse_final_gold_dataset_bytes(payload) == dataset
    assert dataset.fingerprint == hashlib.sha256(payload).hexdigest()
    validate_final_dataset_against_corpus(dataset, corpus)


def test_final_dataset_rejects_tuning_outside_development() -> None:
    corpus = _corpus()
    held_out_case = next(value for value in _dataset(corpus).cases if value.split == "held_out")
    values = held_out_case.model_dump(mode="python")
    values["tuning_allowed"] = True

    with pytest.raises(ValidationError, match="cannot allow tuning"):
        FinalGoldCase.model_validate(values)


def test_final_dataset_rejects_noncanonical_json() -> None:
    payload = canonical_final_gold_dataset_bytes(_dataset(_corpus()))

    with pytest.raises(FinalDatasetIntegrityError, match="not canonical"):
        parse_final_gold_dataset_bytes(payload.replace(b'",', b'", '))


def _dataset(corpus: FinalCorpusManifest) -> FinalGoldDataset:
    category_by_index = cast(
        tuple[FinalEvalCategory, ...],
        tuple(
            ["single_document_fact"] * 50
            + ["temporal_version"] * 40
            + ["agent_market"] * 35
            + ["multimodal"] * 25
            + ["abstention_clarification"] * 25
            + ["hard_negative_security"] * 25
        ),
    )
    split_by_index = cast(
        tuple[FinalEvalSplit, ...],
        tuple(
            ["development"] * 120 + ["held_out"] * 40 + ["final_test"] * 20 + ["adversarial"] * 20
        ),
    )
    splits: tuple[FinalEvalSplit, ...] = (
        "development",
        "held_out",
        "final_test",
        "adversarial",
    )
    documents_by_split: dict[FinalEvalSplit, tuple[FinalCorpusDocument, ...]] = {
        split: tuple(value for value in corpus.documents if value.split == split)
        for split in splits
    }
    chains_by_split = {value.split: value for value in corpus.event_chains}
    cases: list[FinalGoldCase] = []
    for index, (category, split) in enumerate(zip(category_by_index, split_by_index, strict=True)):
        documents = documents_by_split[split]
        primary = documents[0]
        secondary = documents[1]
        relevant_documents = (
            tuple(value.document_id for value in documents)
            if category == "temporal_version"
            else (primary.document_id,)
        )
        required_evidence = (
            ()
            if category == "abstention_clarification"
            else tuple(
                _evidence(value.evidence_anchors[1 if category == "multimodal" else 0])
                for value in (documents if category == "temporal_version" else (primary,))
            )
        )
        hard_negatives = (
            (_negative(index, secondary.evidence_anchors[0]),)
            if category == "hard_negative_security"
            else ()
        )
        expected_status: FinalExpectedStatus = (
            "ABSTAIN" if category == "abstention_clarification" else "ANSWERABLE"
        )
        expected_route_by_category: dict[FinalEvalCategory, FinalExpectedRoute] = {
            "single_document_fact": "direct_retrieval",
            "temporal_version": "temporal_rag",
            "agent_market": "agent_market",
            "multimodal": "selective_multimodal",
            "abstention_clarification": "clarification",
            "hard_negative_security": "direct_retrieval",
        }
        expected_route = expected_route_by_category[category]
        cases.append(
            FinalGoldCase(
                case_id=f"final_case_{index:03d}",
                category=category,
                split=split,
                language="zh-CN" if index % 5 == 0 else "en",
                question=f"Final audited question {index:03d} for {primary.company_code}?",
                company_codes=(primary.company_code,),
                event_chain_id=(
                    chains_by_split[split].event_chain_id
                    if category == "temporal_version"
                    else None
                ),
                as_of=primary.filing_date,
                expected_route=expected_route,
                expected_status=expected_status,
                relevant_document_ids=relevant_documents,
                required_evidence=required_evidence,
                hard_negatives=hard_negatives,
                expected_claims=(f"Verified Claim {index:03d}",)
                if expected_status == "ANSWERABLE"
                else (),
                expected_calculation=(
                    FinalExpectedCalculation(
                        company_symbol=primary.company_code,
                        benchmark_symbol=primary.benchmark_symbol,
                        event_date=primary.filing_date,
                        event_window_sessions=5,
                        calculation_kind="excess_return",
                    )
                    if category == "agent_market"
                    else None
                ),
                should_abstain=expected_status != "ANSWERABLE",
                leakage_group=f"leakage_{split}_{index:03d}",
                near_duplicate_group=None,
                annotation_method="deterministic_source_verified",
                tuning_allowed=split == "development",
            )
        )
    return FinalGoldDataset(
        schema_version="1.0",
        dataset_id="alphalens_final_gold",
        dataset_version="alphalens_final_gold_v1",
        created_on=date(2026, 8, 5),
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        split_policy="company_event_chain_isolated_with_final_holdback_v1",
        cases=tuple(cases),
        smoke_case_ids=tuple(value.case_id for value in cases[:20]),
        final_holdback_case_ids=tuple(
            value.case_id for value in cases if value.split == "final_test"
        ),
        category_counts={
            "single_document_fact": 50,
            "temporal_version": 40,
            "agent_market": 35,
            "multimodal": 25,
            "abstention_clarification": 25,
            "hard_negative_security": 25,
        },
        split_counts={
            "development": 120,
            "held_out": 40,
            "final_test": 20,
            "adversarial": 20,
        },
        stable_evidence_labels=True,
        final_test_tuning_forbidden=True,
        production_approved=False,
        limitations=("Synthetic unit fixture for final Dataset contracts.",),
    )


def _evidence(
    anchor: StableEvidenceAnchor,
) -> FinalEvidenceReference:
    return FinalEvidenceReference(
        evidence_id=anchor.evidence_id,
        document_id=anchor.document_id,
        block_id=anchor.block_id,
        artifact_id=anchor.artifact_id,
        page_number=anchor.page_number,
        quote=anchor.quote,
        quote_sha256=anchor.quote_sha256,
        relevance_grade=3,
        annotation="Exact source-owned final-corpus Evidence anchor.",
    )


def _negative(index: int, anchor: StableEvidenceAnchor) -> FinalHardNegativeReference:
    return FinalHardNegativeReference(
        negative_id=f"negative_final_{index:03d}",
        document_id=anchor.document_id,
        block_id=anchor.block_id,
        page_number=anchor.page_number,
        quote=anchor.quote,
        quote_sha256=anchor.quote_sha256,
        reason="wrong_period",
        rationale="The disclosure is source-valid but belongs to the wrong report period.",
    )


def _corpus() -> FinalCorpusManifest:
    company_values: tuple[
        tuple[
            str,
            FinalEvalSplit,
            Literal["technology", "financials", "consumer"],
            Literal["XLK", "XLF", "XLP"],
        ],
        ...,
    ] = (
        ("DEV", "development", "technology", "XLK"),
        ("HOLD", "held_out", "financials", "XLF"),
        ("FINAL", "final_test", "consumer", "XLP"),
        ("ADV", "adversarial", "financials", "XLF"),
    )
    companies = tuple(
        FinalCorpusCompany(
            ordinal=index,
            company_code=code,
            company_name=f"{code} Corporation",
            cik=f"{index + 1:010d}",
            industry=industry,
            benchmark_symbol=benchmark,
            split=split,
        )
        for index, (code, split, industry, benchmark) in enumerate(company_values)
    )
    documents: list[FinalCorpusDocument] = []
    chains: list[FinalCorpusEventChain] = []
    for company in companies:
        company_documents = tuple(
            _document(
                ordinal=len(documents) + offset,
                company=company,
                suffix=str(offset + 1),
                report_date=date(2024, 1, 1) + timedelta(days=offset * 90),
            )
            for offset in range(2)
        )
        documents.extend(company_documents)
        chains.append(
            FinalCorpusEventChain(
                ordinal=len(chains),
                event_chain_id=f"event_{company.company_code.lower()}_repurchase",
                company_code=company.company_code,
                event_type="share_repurchase",
                split=company.split,
                document_ids=tuple(value.document_id for value in company_documents),
                evidence_ids=tuple(
                    value.evidence_anchors[0].evidence_id for value in company_documents
                ),
                start_date=company_documents[0].report_date,
                end_date=company_documents[-1].report_date,
            )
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
        companies=companies,
        documents=tuple(documents),
        event_chains=tuple(chains),
        sec_submission_snapshot_sha256s=("a" * 64,),
        legacy_temporal_corpus_fingerprint="b" * 64,
        legacy_correction_corpus_fingerprint="c" * 64,
        production_approved=False,
        limitations=("Synthetic final Dataset contract corpus.",),
    )


def _document(
    *,
    ordinal: int,
    company: FinalCorpusCompany,
    suffix: str,
    report_date: date,
) -> FinalCorpusDocument:
    document_id = f"document_{company.company_code.lower()}_{suffix}"
    quote = f"{company.company_name} disclosed a share repurchase update for {report_date}."
    anchor = StableEvidenceAnchor(
        evidence_id=f"evidence_{company.company_code.lower()}_{suffix}_repurchase",
        document_id=document_id,
        block_id=f"block_{company.company_code.lower()}_{suffix}_p0001_b0001",
        page_number=1,
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        evidence_kind="repurchase",
    )
    multimodal_anchor = StableEvidenceAnchor(
        evidence_id=f"evidence_{company.company_code.lower()}_{suffix}_multimodal",
        document_id=document_id,
        block_id=anchor.block_id,
        artifact_id=f"artifact_{company.company_code.lower()}_{suffix}_table_00",
        page_number=1,
        quote=quote,
        quote_sha256=anchor.quote_sha256,
        evidence_kind="multimodal",
    )
    accession = f"{ordinal + 1:010d}-25-{ordinal + 1:06d}"
    primary_document = f"document-{ordinal + 1}.htm"
    return FinalCorpusDocument(
        ordinal=ordinal,
        document_id=document_id,
        company_code=company.company_code,
        company_name=company.company_name,
        industry=company.industry,
        benchmark_symbol=company.benchmark_symbol,
        split=company.split,
        title=f"{company.company_name} Filing {suffix}",
        document_type="10-Q",
        event_types=("share_repurchase",),
        filing_date=report_date + timedelta(days=30),
        report_date=report_date,
        report_period=f"period-ending-{report_date.isoformat()}",
        source=FinalSourceIdentity(
            source_kind="sec_inline_xbrl_html",
            source_url=TypeAdapter(AnyHttpUrl).validate_python(
                f"https://www.sec.gov/Archives/edgar/data/{ordinal + 1}/"
                f"{accession.replace('-', '')}/{primary_document}"
            ),
            allowed_host="www.sec.gov",
            source_media_type="text/html",
            source_sha256=f"{ordinal + 1:064x}",
            source_size_bytes=100,
            source_file_name=primary_document,
            accession_number=accession,
            primary_document=primary_document,
        ),
        viewer_pdf=FinalViewerPdfIdentity(
            viewer_kind="pymupdf_html_projection",
            pdf_sha256=f"{ordinal + 101:064x}",
            pdf_size_bytes=1000,
            page_count=1,
            renderer_name="PyMuPDF HTML5 to PDF",
            renderer_version="1.28.0",
            renderer_config_version="sec-inline-xbrl-html-projection-v1",
            renderer_fingerprint="d" * 64,
        ),
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint="e" * 64,
        parse_status="PARSED",
        parse_quality=1,
        document_ir_sha256=f"{ordinal + 201:064x}",
        chunk_config_version="parent-child-filings-v2",
        chunk_config_fingerprint="f" * 64,
        chunk_set_sha256=f"{ordinal + 301:064x}",
        parent_count=1,
        child_count=1,
        text_character_count=len(quote),
        evidence_anchors=(anchor, multimodal_anchor),
    )
