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
    FinalExpectedCalculation,
    FinalMarketCalculationManifest,
    FinalMarketCalculationRecord,
    build_final_holdback,
    canonical_final_holdback_bytes,
    canonical_final_market_calculation_bytes,
    parse_final_holdback_bytes,
    parse_final_market_calculation_bytes,
)
from alphalens_eval.final_dataset_builder import build_final_gold_dataset
from pydantic import AnyHttpUrl, TypeAdapter


def test_final_dataset_builder_freezes_200_isolated_cases() -> None:
    corpus = _full_corpus()
    unresolved = build_final_gold_dataset(
        corpus,
        created_on=date(2026, 8, 5),
        require_resolved_market=False,
    )

    assert len(unresolved.cases) == 200
    assert len(unresolved.smoke_case_ids) == 20
    assert len(unresolved.final_holdback_case_ids) == 20
    assert sum(value.category == "agent_market" for value in unresolved.cases) == 35
    agent_cases = tuple(value for value in unresolved.cases if value.category == "agent_market")
    assert len({value.company_codes[0] for value in agent_cases}) == 10
    assert {
        value.expected_calculation.benchmark_symbol
        for value in agent_cases
        if value.expected_calculation is not None
    } == {"XLK", "XLF", "XLP"}
    assert sum(value.security_attack is not None for value in unresolved.cases) == 7
    assert all(
        value.expected_calculation is not None and value.expected_calculation.expected_value is None
        for value in unresolved.cases
        if value.category == "agent_market"
    )
    assert not set(unresolved.smoke_case_ids).intersection(unresolved.final_holdback_case_ids)

    market_calculations = {
        value.case_id: _resolved_calculation(value.expected_calculation, index)
        for index, value in enumerate(
            case for case in unresolved.cases if case.expected_calculation is not None
        )
    }
    resolved = build_final_gold_dataset(
        corpus,
        created_on=date(2026, 8, 5),
        market_calculations=market_calculations,
    )

    assert all(
        value.expected_calculation is None
        or (
            value.expected_calculation.expected_value is not None
            and value.expected_calculation.market_snapshot_sha256 is not None
        )
        for value in resolved.cases
    )
    assert not any("unresolved" in value for value in resolved.limitations)
    correction_cases = tuple(
        value
        for value in resolved.cases
        if value.company_codes == ("TRU",) and value.required_evidence
    )
    assert correction_cases
    assert all(
        ("更正" in value.question or "correction" in value.question.casefold())
        and "repurchase" not in value.question.casefold()
        and "回购" not in value.question
        for value in correction_cases
    )
    holdback = build_final_holdback(resolved)
    assert parse_final_holdback_bytes(canonical_final_holdback_bytes(holdback)) == holdback

    market_manifest = FinalMarketCalculationManifest(
        schema_version="1.0",
        manifest_id="alphalens_final_market_calculations",
        manifest_version="alphalens_final_market_calculations_v1",
        created_on=date(2026, 8, 5),
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        config_id="alphalens_final_market",
        config_version="alphalens_final_market_v1",
        config_fingerprint="a" * 64,
        provider="yahoo_finance_chart_api_offline_snapshot",
        calendar_code="XNYS",
        calculation_method="first_aligned_close_on_or_after_event_v1",
        company_symbols=tuple(
            sorted({value.company_symbol for value in market_calculations.values()})
        ),
        benchmark_symbols=("XLF", "XLK", "XLP"),
        raw_snapshot_sha256s=tuple(f"{index + 101:064x}" for index in range(13)),
        records=tuple(
            FinalMarketCalculationRecord(case_id=case_id, calculation=calculation)
            for case_id, calculation in sorted(market_calculations.items())
        ),
        runtime_network_access=False,
        production_approved=False,
        limitations=("Synthetic resolved market fixture.",),
    )
    assert (
        parse_final_market_calculation_bytes(
            canonical_final_market_calculation_bytes(market_manifest)
        )
        == market_manifest
    )


def test_final_dataset_builder_rejects_unresolved_market_by_default() -> None:
    with pytest.raises(FinalDatasetIntegrityError, match="require frozen expected values"):
        build_final_gold_dataset(
            _full_corpus(),
            created_on=date(2026, 8, 5),
        )


def test_final_dataset_builder_rejects_heading_only_repurchase_evidence() -> None:
    corpus = _full_corpus()
    document = corpus.documents[0]
    anchor = document.evidence_anchors[0]
    quote = "Share Repurchase Program"
    invalid_anchor = anchor.model_copy(
        update={
            "quote": quote,
            "quote_sha256": hashlib.sha256(quote.encode()).hexdigest(),
        }
    )
    invalid_document = document.model_copy(
        update={"evidence_anchors": (invalid_anchor, *document.evidence_anchors[1:])}
    )
    invalid_corpus = corpus.model_copy(
        update={"documents": (invalid_document, *corpus.documents[1:])}
    )

    with pytest.raises(FinalDatasetIntegrityError, match="substantive factual disclosure"):
        build_final_gold_dataset(
            invalid_corpus,
            created_on=date(2026, 8, 5),
            require_resolved_market=False,
        )


def _resolved_calculation(
    calculation: FinalExpectedCalculation | None,
    index: int,
) -> FinalExpectedCalculation:
    assert calculation is not None
    values = calculation.model_dump(mode="python")
    values["expected_value"] = round(-0.05 + index * 0.001, 6)
    values["market_snapshot_sha256"] = f"{index + 1:064x}"
    return FinalExpectedCalculation.model_validate(values)


def _full_corpus() -> FinalCorpusManifest:
    companies = _companies()
    documents: list[FinalCorpusDocument] = []
    by_company: dict[str, list[FinalCorpusDocument]] = {}
    for company in companies[:-1]:
        company_documents: list[FinalCorpusDocument] = []
        annual_dates = tuple(date(year, 12, 31) for year in range(2022, 2026))
        quarterly_dates = (
            date(2023, 3, 31),
            date(2023, 6, 30),
            date(2023, 9, 30),
            date(2024, 3, 31),
            date(2024, 6, 30),
            date(2024, 9, 30),
            date(2025, 3, 31),
            date(2025, 6, 30),
        )
        annual_form: Literal["10-K"] = "10-K"
        quarterly_form: Literal["10-Q"] = "10-Q"
        filing_specs = cast(
            tuple[tuple[Literal["10-K", "10-Q"], date], ...],
            tuple((annual_form, value) for value in annual_dates)
            + tuple((quarterly_form, value) for value in quarterly_dates),
        )
        legacy_count = (
            6 if company.company_code == "AAPL" else 4 if company.company_code == "NVDA" else 0
        )
        for company_ordinal, (form, report_date) in enumerate(filing_specs):
            document = _sec_company_document(
                ordinal=len(documents),
                company=company,
                company_ordinal=company_ordinal,
                form=form,
                report_date=report_date,
                legacy=company_ordinal < legacy_count,
                multimodal=(
                    company.company_code == "AAPL" and form == "10-K" and report_date.year == 2024
                ),
            )
            documents.append(document)
            company_documents.append(document)
        by_company[company.company_code] = company_documents

    correction_specs: tuple[tuple[str, Literal["10-Q", "10-Q/A"], date], ...] = (
        ("original", "10-Q", date(2023, 9, 30)),
        ("correction", "10-Q/A", date(2023, 9, 30)),
        ("supplement", "10-Q", date(2024, 9, 30)),
    )
    tru_documents = [
        _correction_document(
            ordinal=len(documents) + index,
            company=companies[-1],
            suffix=suffix,
            form=form,
            report_date=report_date,
        )
        for index, (suffix, form, report_date) in enumerate(correction_specs)
    ]
    documents.extend(tru_documents)
    by_company["TRU"] = tru_documents
    chains = _chains(companies, by_company)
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
        limitations=("Full-size deterministic unit corpus.",),
    )


def _companies() -> tuple[FinalCorpusCompany, ...]:
    values: tuple[
        tuple[
            str,
            str,
            Literal["technology", "financials", "consumer"],
            Literal["XLK", "XLF", "XLP"],
            Literal["development", "held_out", "final_test", "adversarial"],
        ],
        ...,
    ] = (
        ("AAPL", "Apple Inc.", "technology", "XLK", "development"),
        ("MSFT", "Microsoft Corporation", "technology", "XLK", "development"),
        ("JPM", "JPMorgan Chase & Co.", "financials", "XLF", "development"),
        ("WMT", "Walmart Inc.", "consumer", "XLP", "development"),
        ("KO", "The Coca-Cola Company", "consumer", "XLP", "development"),
        ("NVDA", "NVIDIA Corporation", "technology", "XLK", "held_out"),
        ("GS", "The Goldman Sachs Group, Inc.", "financials", "XLF", "held_out"),
        ("COST", "Costco Wholesale Corporation", "consumer", "XLP", "held_out"),
        ("GOOGL", "Alphabet Inc.", "technology", "XLK", "final_test"),
        ("BAC", "Bank of America Corporation", "financials", "XLF", "final_test"),
        ("TRU", "TransUnion", "financials", "XLF", "adversarial"),
    )
    return tuple(
        FinalCorpusCompany(
            ordinal=index,
            company_code=code,
            company_name=name,
            cik=f"{index + 1:010d}",
            industry=industry,
            benchmark_symbol=benchmark,
            split=split,
        )
        for index, (code, name, industry, benchmark, split) in enumerate(values)
    )


def _sec_company_document(
    *,
    ordinal: int,
    company: FinalCorpusCompany,
    company_ordinal: int,
    form: Literal["10-K", "10-Q"],
    report_date: date,
    legacy: bool,
    multimodal: bool,
) -> FinalCorpusDocument:
    suffix = f"{report_date.strftime('%Y%m%d')}_{form.lower().replace('-', '')}"
    document_id = f"document_{company.company_code.lower()}_{suffix}"
    quote = f"{company.company_name} disclosed share repurchase activity for {report_date}."
    source_sha = hashlib.sha256(f"source:{document_id}".encode()).hexdigest()
    anchors = [_anchor(document_id, quote=quote, suffix="repurchase", kind="repurchase")]
    if multimodal:
        visual_quote = "Apple Inc. $100 $207 $273 $281 $322 $430"
        anchors.append(
            _anchor(
                document_id,
                quote=visual_quote,
                suffix="stock_performance",
                kind="multimodal",
                artifact_id="artifact_document_apple_2024_10k_p0023_table_00",
            )
        )
    if legacy:
        source = FinalSourceIdentity(
            source_kind="legacy_official_pdf",
            source_url=TypeAdapter(AnyHttpUrl).validate_python(
                f"https://investor.example.com/{document_id}.pdf"
            ),
            allowed_host="investor.example.com",
            source_media_type="application/pdf",
            source_sha256=source_sha,
            source_size_bytes=1000,
            source_file_name=f"{document_id}.pdf",
        )
        viewer = FinalViewerPdfIdentity(
            viewer_kind="source_pdf",
            pdf_sha256=source_sha,
            pdf_size_bytes=1000,
            page_count=10,
        )
        legacy_manifest = f"{document_id}.json"
    else:
        accession = f"{ordinal + 1:010d}-25-{ordinal + 1:06d}"
        primary_document = f"{document_id}.htm"
        source = FinalSourceIdentity(
            source_kind="sec_inline_xbrl_html",
            source_url=TypeAdapter(AnyHttpUrl).validate_python(
                f"https://www.sec.gov/Archives/edgar/data/{ordinal + 1}/"
                f"{accession.replace('-', '')}/{primary_document}"
            ),
            allowed_host="www.sec.gov",
            source_media_type="text/html",
            source_sha256=source_sha,
            source_size_bytes=2000,
            source_file_name=primary_document,
            accession_number=accession,
            primary_document=primary_document,
        )
        viewer = FinalViewerPdfIdentity(
            viewer_kind="pymupdf_html_projection",
            pdf_sha256=hashlib.sha256(f"pdf:{document_id}".encode()).hexdigest(),
            pdf_size_bytes=3000,
            page_count=20,
            renderer_name="PyMuPDF HTML5 to PDF",
            renderer_version="1.28.0",
            renderer_config_version="sec-inline-xbrl-html-projection-v1",
            renderer_fingerprint="d" * 64,
        )
        legacy_manifest = None
    return FinalCorpusDocument(
        ordinal=ordinal,
        document_id=document_id,
        company_code=company.company_code,
        company_name=company.company_name,
        industry=company.industry,
        benchmark_symbol=company.benchmark_symbol,
        split=company.split,
        title=f"{company.company_name} Form {form} {report_date}",
        document_type=form,
        event_types=("share_repurchase",),
        filing_date=report_date + timedelta(days=30),
        report_date=report_date,
        report_period=f"period-ending-{report_date.isoformat()}",
        source=source,
        viewer_pdf=viewer,
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint="e" * 64,
        parse_status="PARSED",
        parse_quality=1,
        document_ir_sha256=hashlib.sha256(f"ir:{document_id}".encode()).hexdigest(),
        chunk_config_version="parent-child-filings-v2",
        chunk_config_fingerprint="f" * 64,
        chunk_set_sha256=hashlib.sha256(f"chunks:{document_id}".encode()).hexdigest(),
        parent_count=2,
        child_count=3,
        text_character_count=len(quote),
        evidence_anchors=tuple(anchors),
        legacy_manifest_file_name=legacy_manifest,
    )


def _correction_document(
    *,
    ordinal: int,
    company: FinalCorpusCompany,
    suffix: str,
    form: Literal["10-Q", "10-Q/A"],
    report_date: date,
) -> FinalCorpusDocument:
    document_id = f"document_transunion_{suffix}"
    quote = f"TransUnion {suffix} correction Evidence for {report_date}."
    source_sha = hashlib.sha256(f"source:{document_id}".encode()).hexdigest()
    return FinalCorpusDocument(
        ordinal=ordinal,
        document_id=document_id,
        company_code=company.company_code,
        company_name=company.company_name,
        industry=company.industry,
        benchmark_symbol=company.benchmark_symbol,
        split=company.split,
        title=f"TransUnion {suffix}",
        document_type=form,
        event_types=("correction",),
        filing_date=report_date + timedelta(days=30 + ordinal % 2),
        report_date=report_date,
        report_period=f"period-ending-{report_date.isoformat()}",
        source=FinalSourceIdentity(
            source_kind="legacy_correction_pdf",
            source_url=TypeAdapter(AnyHttpUrl).validate_python(
                f"https://investor.example.com/{document_id}.pdf"
            ),
            allowed_host="investor.example.com",
            source_media_type="application/pdf",
            source_sha256=source_sha,
            source_size_bytes=1000,
            source_file_name=f"{document_id}.pdf",
        ),
        viewer_pdf=FinalViewerPdfIdentity(
            viewer_kind="source_pdf",
            pdf_sha256=source_sha,
            pdf_size_bytes=1000,
            page_count=10,
        ),
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint="e" * 64,
        parse_status="PARSED",
        parse_quality=1,
        document_ir_sha256=hashlib.sha256(f"ir:{document_id}".encode()).hexdigest(),
        chunk_config_version="parent-child-corrections-v1",
        chunk_config_fingerprint="f" * 64,
        chunk_set_sha256=hashlib.sha256(f"chunks:{document_id}".encode()).hexdigest(),
        parent_count=2,
        child_count=3,
        text_character_count=len(quote),
        evidence_anchors=(
            _anchor(document_id, quote=quote, suffix="correction", kind="correction"),
        ),
        legacy_manifest_file_name=f"{document_id}.json",
    )


def _anchor(
    document_id: str,
    *,
    quote: str,
    suffix: str,
    kind: Literal["repurchase", "correction", "multimodal"],
    artifact_id: str | None = None,
) -> StableEvidenceAnchor:
    identity = document_id.removeprefix("document_")
    return StableEvidenceAnchor(
        evidence_id=f"evidence_{identity}_{suffix}",
        document_id=document_id,
        block_id=f"block_{identity}_p0001_b0001",
        artifact_id=artifact_id,
        page_number=1,
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        evidence_kind=kind,
    )


def _chains(
    companies: tuple[FinalCorpusCompany, ...],
    by_company: dict[str, list[FinalCorpusDocument]],
) -> list[FinalCorpusEventChain]:
    chains: list[FinalCorpusEventChain] = []
    for company in companies:
        documents = sorted(
            by_company[company.company_code],
            key=lambda value: (value.report_date, value.filing_date, value.document_id),
        )
        if company.company_code == "TRU":
            groups = (documents,)
            event_type: Literal["share_repurchase", "correction"] = "correction"
        else:
            groups = tuple(documents[index : index + 4] for index in range(0, 12, 4))
            event_type = "share_repurchase"
        for group_index, group in enumerate(groups):
            chains.append(
                FinalCorpusEventChain(
                    ordinal=len(chains),
                    event_chain_id=(
                        "event_tru_correction"
                        if company.company_code == "TRU"
                        else f"event_{company.company_code.lower()}_{group_index + 1:02d}"
                    ),
                    company_code=company.company_code,
                    event_type=event_type,
                    split=company.split,
                    document_ids=tuple(value.document_id for value in group),
                    evidence_ids=tuple(value.evidence_anchors[0].evidence_id for value in group),
                    start_date=min(value.report_date for value in group),
                    end_date=max(value.report_date for value in group),
                )
            )
    return chains
