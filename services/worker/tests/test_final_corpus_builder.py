# pyright: reportPrivateUsage=false

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import pytest
import requests
from alphalens_core.documents import (
    DocumentIR,
    DocumentManifestCatalog,
    build_document_ir_object_key,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)
from alphalens_worker.final_corpus import FilingRow, FinalCorpusBuildError, select_final_filings
from alphalens_worker.final_corpus import builder as final_builder
from alphalens_worker.parsing.parser import PyMuPDFDocumentParser


def test_final_filing_selection_is_deterministic_and_keeps_latest_quarters() -> None:
    annuals = [
        _row(index, form="10-K", report_date=date(year, 12, 31))
        for index, year in enumerate(range(2022, 2026), start=1)
    ]
    quarters = [
        _row(
            index + 10,
            form="10-Q",
            report_date=date(2023, 3, 31) + timedelta(days=90 * index),
        )
        for index in range(10)
    ]
    outside_cutoff = _row(
        99,
        form="10-Q",
        report_date=date(2025, 12, 15),
        filing_date=date(2026, 7, 1),
    )

    selected = select_final_filings(
        reversed((*annuals, *quarters, outside_cutoff, quarters[-1])),
        report_date_from=date(2022, 1, 1),
        report_date_to=date(2025, 12, 31),
        filing_date_cutoff=date(2026, 6, 30),
        annual_years=(2022, 2023, 2024, 2025),
        quarterly_count=8,
    )

    assert len(selected) == 12
    assert [value.report_date.year for value in selected if value.form == "10-K"] == [
        2022,
        2023,
        2024,
        2025,
    ]
    assert {value.accession_number for value in selected if value.form == "10-Q"} == {
        value.accession_number for value in quarters[-8:]
    }
    assert selected == tuple(
        sorted(
            selected,
            key=lambda value: (
                value.report_date,
                value.filing_date,
                value.accession_number,
            ),
        )
    )


def test_final_filing_selection_rejects_conflicting_duplicate_accession() -> None:
    rows = [
        _row(index, form="10-K", report_date=date(year, 12, 31))
        for index, year in enumerate(range(2022, 2026), start=1)
    ]
    rows.extend(
        _row(index + 10, form="10-Q", report_date=date(2024, index, 1)) for index in range(1, 9)
    )
    rows.append(
        FilingRow(
            accession_number=rows[-1].accession_number,
            filing_date=rows[-1].filing_date,
            report_date=rows[-1].report_date,
            form="10-Q",
            primary_document="conflicting.htm",
        )
    )

    with pytest.raises(FinalCorpusBuildError) as captured:
        select_final_filings(
            rows,
            report_date_from=date(2022, 1, 1),
            report_date_to=date(2025, 12, 31),
            filing_date_cutoff=date(2026, 6, 30),
            annual_years=(2022, 2023, 2024, 2025),
            quarterly_count=8,
        )

    assert captured.value.code == "duplicate_accession_conflict"


def test_sec_parallel_rows_reject_unsafe_primary_document() -> None:
    payload = {
        "accessionNumber": ["0000000001-25-000001"],
        "filingDate": ["2025-01-31"],
        "reportDate": ["2024-12-31"],
        "form": ["10-K"],
        "primaryDocument": ["../unsafe.htm"],
    }

    with pytest.raises(FinalCorpusBuildError) as captured:
        final_builder._rows_from_parallel(payload)

    assert captured.value.code == "sec_filing_identity_invalid"


def test_sec_client_stops_immediately_on_http_403(tmp_path: Path) -> None:
    response = requests.Response()
    response.status_code = 403
    response.url = "https://data.sec.gov/submissions/CIK0000320193.json"
    session = _RecordingSession(response)
    client = final_builder._SecClient(
        user_agent="AlphaLens test test@example.com",
        snapshot_root=tmp_path,
    )
    client._session = session

    with pytest.raises(FinalCorpusBuildError) as captured:
        client._get(response.url, expected_hosts={"data.sec.gov"})

    assert captured.value.code == "sec_access_forbidden"
    assert session.call_count == 1
    assert session.allow_redirects is False


def test_sec_client_rejects_redirect_without_retry(tmp_path: Path) -> None:
    response = requests.Response()
    response.status_code = 302
    response.url = "https://data.sec.gov/submissions/CIK0000320193.json"
    response.headers["Location"] = "https://example.com/redirected"
    session = _RecordingSession(response)
    client = final_builder._SecClient(
        user_agent="AlphaLens test test@example.com",
        snapshot_root=tmp_path,
    )
    client._session = session

    with pytest.raises(FinalCorpusBuildError) as captured:
        client._get(response.url, expected_hosts={"data.sec.gov"})

    assert captured.value.code == "sec_redirect_rejected"
    assert session.call_count == 1


def test_html_projection_and_repurchase_anchor_are_deterministic(tmp_path: Path) -> None:
    projection = _projection_config()
    html = b"""<!doctype html><html><body>
    <h1>Issuer Purchases of Equity Securities</h1>
    <p>During the quarter, the company repurchased 12 million shares under its
    share repurchase program and retained additional authorization.</p>
    </body></html>"""

    first = final_builder._project_html_to_pdf(html, projection=projection)
    second = final_builder._project_html_to_pdf(html, projection=projection)

    assert first == second
    assert hashlib.sha256(first).hexdigest() == hashlib.sha256(second).hexdigest()

    document_ir = _parse_projected_pdf(tmp_path, first, document_id="document_projection_fixture")
    assert document_ir.preflight.page_count == 1
    anchor = final_builder._find_repurchase_anchor(document_ir)

    assert anchor.document_id == document_ir.document_id
    assert anchor.page_number == 1
    assert "repurchased 12 million shares" in anchor.quote
    assert final_builder._repurchase_evidence_score(anchor.quote) >= 180
    assert anchor.quote_sha256 == hashlib.sha256(anchor.quote.encode()).hexdigest()


def test_repurchase_anchor_rejects_heading_and_non_equity_homonyms() -> None:
    assert final_builder._repurchase_evidence_score("Share Repurchase Program") < 180
    assert (
        final_builder._repurchase_evidence_score(
            "Loans repurchased or subject to a mortgage repurchase agreement in the ordinary "
            "course of servicing activities."
        )
        < 180
    )
    assert (
        final_builder._repurchase_evidence_score(
            "During 2025, the Company repurchased 12 million shares of common stock for "
            "$3.2 billion under its authorized share repurchase program."
        )
        >= 180
    )


def test_repurchase_anchor_fails_closed_when_disclosure_is_missing(tmp_path: Path) -> None:
    pdf = final_builder._project_html_to_pdf(
        b"<html><body><p>General corporate information only.</p></body></html>",
        projection=_projection_config(),
    )
    document_ir = _parse_projected_pdf(
        tmp_path,
        pdf,
        document_id="document_missing_repurchase",
    )

    with pytest.raises(FinalCorpusBuildError) as captured:
        final_builder._find_repurchase_anchor(document_ir)

    assert captured.value.code == "repurchase_evidence_missing"


def test_immutable_artifact_rejects_conflicting_bytes(tmp_path: Path) -> None:
    path = tmp_path / "immutable.json"

    final_builder._write_immutable(path, b"first\n")
    final_builder._write_immutable(path, b"first\n")
    with pytest.raises(FinalCorpusBuildError) as captured:
        final_builder._write_immutable(path, b"second\n")

    assert captured.value.code == "immutable_artifact_conflict"
    assert path.read_bytes() == b"first\n"


@pytest.mark.local_artifacts
def test_frozen_apple_multimodal_anchors_remain_source_backed() -> None:
    repository_root = Path(__file__).resolve().parents[3]
    manifest = DocumentManifestCatalog(repository_root / "data" / "manifests").load_manifest(
        "apple-2024-10k.fixture.json"
    )
    parser_config = load_pdf_parser_config(
        repository_root / "configs" / "parser" / "pymupdf-v1.json"
    )
    object_key = build_document_ir_object_key(
        manifest.document.document_id,
        manifest.document.source.expected_sha256,
        parser_config.fingerprint,
    )
    document_ir_path = repository_root / "data" / "raw" / object_key
    if not document_ir_path.is_file():
        pytest.skip("requires the ignored local Apple DocumentIR under data/raw")
    document_ir = parse_document_ir_bytes(document_ir_path.read_bytes())

    anchors = final_builder._legacy_multimodal_anchors(document_ir)

    assert len(anchors) == 4
    assert {value.artifact_id for value in anchors} == {
        "artifact_document_apple_2024_10k_p0023_chart_00",
        "artifact_document_apple_2024_10k_p0023_table_00",
    }
    assert {value.block_id for value in anchors} == {
        "block_document_apple_2024_10k_p0023_b0001",
        "block_document_apple_2024_10k_p0023_b0017",
        "block_document_apple_2024_10k_p0023_b0018",
        "block_document_apple_2024_10k_p0023_b0019",
    }


def _row(
    index: int,
    *,
    form: Literal["10-K", "10-Q"],
    report_date: date,
    filing_date: date | None = None,
) -> FilingRow:
    return FilingRow(
        accession_number=f"0000000001-25-{index:06d}",
        filing_date=filing_date or report_date + timedelta(days=30),
        report_date=report_date,
        form=form,
        primary_document=f"filing-{index}.htm",
    )


class _RecordingSession:
    def __init__(self, response: requests.Response) -> None:
        self._response = response
        self.call_count = 0
        self.allow_redirects: bool | None = None

    def get(
        self,
        url: str,
        *,
        timeout: int,
        allow_redirects: bool,
    ) -> requests.Response:
        assert timeout == 90
        assert url == self._response.url
        self.call_count += 1
        self.allow_redirects = allow_redirects
        return self._response


def _projection_config() -> final_builder._ProjectionConfig:
    return final_builder._ProjectionConfig(
        renderer_name="PyMuPDF HTML5 to PDF",
        renderer_version="1.28.0",
        config_version="sec-inline-xbrl-html-projection-v1",
        input_media_type="text/html",
        output_media_type="application/pdf",
        external_network_during_projection=False,
    )


def _parse_projected_pdf(
    tmp_path: Path,
    payload: bytes,
    *,
    document_id: str,
) -> DocumentIR:
    repository_root = Path(__file__).resolve().parents[3]
    parser_config = load_pdf_parser_config(
        repository_root / "configs" / "parser" / "pymupdf-v1.json"
    )
    pdf_path = tmp_path / f"{document_id}.pdf"
    pdf_path.write_bytes(payload)
    return PyMuPDFDocumentParser(parser_config).parse(
        pdf_path,
        document_id=document_id,
        source_sha256=hashlib.sha256(payload).hexdigest(),
    )
