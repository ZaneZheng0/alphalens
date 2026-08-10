"""Build the M21 123-document corpus from frozen PDFs and official SEC HTML."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from urllib.parse import urlparse

import pymupdf
import requests
from alphalens_core.chunks import (
    ChunkConfig,
    ChunkSet,
    build_chunk_set_object_key,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    load_chunk_config,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentManifestCatalog,
    PageIR,
    build_document_ir_object_key,
    build_source_object_key,
    canonical_document_ir_bytes,
    document_ir_sha256,
    load_pdf_parser_config,
    parse_document_ir_bytes,
)
from alphalens_core.final_corpus import (
    FinalCorpusCompany,
    FinalCorpusDocument,
    FinalCorpusEventChain,
    FinalCorpusManifest,
    FinalSourceIdentity,
    FinalViewerPdfIdentity,
    StableEvidenceAnchor,
    canonical_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, TypeAdapter

from alphalens_worker.chunking.builder import (
    ChunkDocumentMetadata,
    ParentChildChunkBuilder,
)
from alphalens_worker.parsing.parser import PyMuPDFDocumentParser

_REPURCHASE_PATTERNS = (
    re.compile(r"issuer purchases", re.IGNORECASE),
    re.compile(r"share repurchas", re.IGNORECASE),
    re.compile(r"stock repurchas", re.IGNORECASE),
    re.compile(r"repurchase program", re.IGNORECASE),
    re.compile(r"repurchased", re.IGNORECASE),
    re.compile(r"purchases of equity securities", re.IGNORECASE),
)
_REPURCHASE_AMOUNT_PATTERN = re.compile(
    r"\$\s*\d|\b\d[\d,.]*\s+(?:million|billion)\b",
    re.IGNORECASE,
)
_REPURCHASE_EQUITY_PATTERN = re.compile(
    r"\b(?:common|ordinary|class\s+[abc])\s+(?:stock|shares?)\b|"
    r"\btreasury\s+stock\b|\b\d[\d,.]*\s+(?:million\s+)?shares?\b",
    re.IGNORECASE,
)
_REPURCHASE_ACTUAL_ACTIVITY_PATTERN = re.compile(
    r"\b(?:repurchased|repurchases)\b.{0,180}(?:\$\s*\d|\b\d[\d,.]*\s+"
    r"(?:million|billion)\b)|(?:\$\s*\d|\b\d[\d,.]*\s+(?:million|billion)\b)"
    r".{0,180}\b(?:repurchased|repurchases)\b",
    re.IGNORECASE | re.DOTALL,
)
_REPURCHASE_AUTHORIZATION_PATTERN = re.compile(
    r"\b(?:authorized|approved|remaining availability|remaining authorization)\b",
    re.IGNORECASE,
)
_REPURCHASE_PERIOD_PATTERN = re.compile(
    r"\b(?:during|as of|effective|fiscal year|quarter ended|year ended|"
    r"three months ended|six months ended|nine months ended)\b",
    re.IGNORECASE,
)
_NON_EQUITY_REPURCHASE_PATTERN = re.compile(
    r"\b(?:loan|mortgage|repo|resale agreement|repurchase agreement)\b",
    re.IGNORECASE,
)
_REPURCHASE_MINIMUM_SCORE = 180
_MAX_SOURCE_BYTES = 60 * 1024 * 1024
_SEC_REQUEST_INTERVAL_SECONDS = 0.25
_SEC_ACCESSION_PATTERN = re.compile(r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")
_SEC_PRIMARY_DOCUMENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,239}$")
_APPLE_MULTIMODAL_ANCHOR_SPECS = (
    (
        "evidence_apple_2024_stock_performance_context",
        "block_document_apple_2024_10k_p0023_b0001",
        "artifact_document_apple_2024_10k_p0023_chart_00",
    ),
    (
        "evidence_apple_2024_stock_performance_apple",
        "block_document_apple_2024_10k_p0023_b0017",
        "artifact_document_apple_2024_10k_p0023_table_00",
    ),
    (
        "evidence_apple_2024_stock_performance_sp500",
        "block_document_apple_2024_10k_p0023_b0018",
        "artifact_document_apple_2024_10k_p0023_table_00",
    ),
    (
        "evidence_apple_2024_stock_performance_technology",
        "block_document_apple_2024_10k_p0023_b0019",
        "artifact_document_apple_2024_10k_p0023_table_00",
    ),
)


class FinalCorpusBuildError(RuntimeError):
    """Finite build failure without silently emitting a partial corpus."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _PyMuPdfDocument(Protocol):
    page_count: int

    def convert_to_pdf(self) -> bytes: ...

    def close(self) -> None: ...


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _ProjectionConfig(_FrozenModel):
    renderer_name: Literal["PyMuPDF HTML5 to PDF"]
    renderer_version: Literal["1.28.0"]
    config_version: Literal["sec-inline-xbrl-html-projection-v1"]
    input_media_type: Literal["text/html"]
    output_media_type: Literal["application/pdf"]
    external_network_during_projection: Literal[False]

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(_canonical_json_bytes(self.model_dump(mode="json"))).hexdigest()


class _CompanyConfig(_FrozenModel):
    ordinal: int = Field(ge=0)
    company_code: str
    company_name: str
    cik: str = Field(pattern=r"^[0-9]{10}$")
    industry: Literal["technology", "financials", "consumer"]
    benchmark_symbol: Literal["XLK", "XLF", "XLP"]
    split: Literal["development", "held_out", "final_test"]


class _LegacyDocumentConfig(_FrozenModel):
    company_code: Literal["AAPL", "NVDA"]
    form: Literal["10-K", "10-Q"]
    report_date: date
    manifest_file_name: str


class _BuildBoundaries(_FrozenModel):
    source_network_used_only_by_explicit_build: Literal[True]
    runtime_agent_network_access: Literal[False]
    source_html_preserved: Literal[True]
    viewer_pdf_is_deterministic_projection: Literal[True]
    legacy_pdf_identities_unchanged: Literal[True]
    final_test_tuning_forbidden: Literal[True]
    production_approved: Literal[False]


class _BuildConfig(_FrozenModel):
    schema_version: Literal["1.0"]
    config_version: Literal["final-corpus-sec-filings-v1"]
    frozen_on: date
    report_date_from: date
    report_date_to: date
    filing_date_cutoff: date
    annual_report_years: tuple[int, ...]
    quarterly_filings_per_company: Literal[8]
    filings_per_sec_company: Literal[12]
    sec_submissions_base_url: str
    sec_archives_base_url: str
    sec_user_agent_environment: str
    projection: _ProjectionConfig
    companies: tuple[_CompanyConfig, ...]
    legacy_documents: tuple[_LegacyDocumentConfig, ...]
    correction_documents: tuple[str, ...]
    boundaries: _BuildBoundaries


class FinalCorpusBuildResult(_FrozenModel):
    status: Literal["FINAL_CORPUS_BUILT", "FINAL_CORPUS_VERIFIED"]
    output_path: str
    corpus_fingerprint: str
    company_count: int
    industry_count: int
    document_count: int
    sec_html_document_count: int
    legacy_pdf_document_count: int
    event_chain_count: int
    source_snapshot_count: int
    parent_count: int
    child_count: int
    split_company_counts: dict[str, int]
    production_approved: Literal[False] = False


@dataclass(frozen=True)
class FilingRow:
    accession_number: str
    filing_date: date
    report_date: date
    form: Literal["10-K", "10-Q"]
    primary_document: str


@dataclass(frozen=True)
class _ChunkSource:
    expected_sha256: str


@dataclass(frozen=True)
class _ChunkDocument:
    document_id: str
    document_type: str
    company_name: str
    title: str
    published_date: date
    source: _ChunkSource


class _SecClient:
    def __init__(self, *, user_agent: str, snapshot_root: Path) -> None:
        if "@" not in user_agent or len(user_agent.strip()) < 12:
            raise FinalCorpusBuildError(
                "sec_user_agent_invalid",
                "ALPHALENS_SEC_USER_AGENT must include a descriptive contact address.",
            )
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept-Encoding": "gzip, deflate",
            }
        )
        self._snapshot_root = snapshot_root
        self._last_request_at = 0.0
        self.snapshot_sha256s: set[str] = set()

    def get_json(self, url: str) -> dict[str, Any]:
        payload = self._get(url, expected_hosts={"data.sec.gov"})
        try:
            value = json.loads(payload)
        except json.JSONDecodeError as error:
            raise FinalCorpusBuildError(
                "sec_json_invalid",
                f"SEC response is not JSON: {url}",
            ) from error
        if not isinstance(value, dict):
            raise FinalCorpusBuildError("sec_json_invalid", "SEC JSON root must be an object.")
        digest = hashlib.sha256(payload).hexdigest()
        self.snapshot_sha256s.add(digest)
        _write_immutable(
            self._snapshot_root / f"{digest}.json",
            payload,
        )
        return cast(dict[str, Any], value)

    def get_html(self, url: str) -> bytes:
        payload = self._get(url, expected_hosts={"www.sec.gov"})
        prefix = payload[:4096].lower()
        if b"<html" not in prefix and b"<?xml" not in prefix:
            raise FinalCorpusBuildError(
                "sec_html_invalid",
                f"SEC primary document is not HTML/XML: {url}",
            )
        return payload

    def _get(self, url: str, *, expected_hosts: set[str]) -> bytes:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in expected_hosts:
            raise FinalCorpusBuildError("sec_url_rejected", f"Rejected SEC URL: {url}")
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < _SEC_REQUEST_INTERVAL_SECONDS:
            time.sleep(_SEC_REQUEST_INTERVAL_SECONDS - elapsed)
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self._session.get(
                    url,
                    timeout=90,
                    allow_redirects=False,
                )
                self._last_request_at = time.monotonic()
                if 300 <= response.status_code < 400:
                    raise FinalCorpusBuildError(
                        "sec_redirect_rejected",
                        f"SEC response attempted a redirect: {url}",
                    )
                response.raise_for_status()
                payload = response.content
                if not payload or len(payload) > _MAX_SOURCE_BYTES:
                    raise FinalCorpusBuildError(
                        "sec_response_size_invalid",
                        f"SEC response size is outside the accepted boundary: {url}",
                    )
                return payload
            except requests.HTTPError as error:
                if error.response is not None and error.response.status_code == 403:
                    raise FinalCorpusBuildError(
                        "sec_access_forbidden",
                        "SEC returned HTTP 403; acquisition stopped without repeated requests.",
                    ) from error
                last_error = error
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
            except FinalCorpusBuildError:
                raise
            except requests.RequestException as error:
                last_error = error
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
        raise FinalCorpusBuildError(
            "sec_request_failed",
            f"SEC request failed after bounded retries: {url}",
        ) from last_error


class FinalCorpusBuilder:
    """Build or verify the complete company/event-isolated M21 corpus."""

    def __init__(
        self,
        *,
        repository_root: Path,
        config_path: Path,
        output_path: Path,
    ) -> None:
        self._root = repository_root.resolve()
        self._config_path = config_path.resolve()
        self._output_path = output_path.resolve()
        self._raw_root = self._root / "data" / "raw"
        self._final_raw_root = self._raw_root / "final-corpus-v1"
        self._manifest_catalog = DocumentManifestCatalog(self._root / "data" / "manifests")
        self._parser_config = load_pdf_parser_config(
            self._root / "configs" / "parser" / "pymupdf-v1.json"
        )
        self._filing_chunk_config = load_chunk_config(
            self._root / "configs" / "chunking" / "parent-child-filings-v2.json"
        )
        self._correction_chunk_config = load_chunk_config(
            self._root / "configs" / "chunking" / "parent-child-corrections-v1.json"
        )

    def build(self, *, write: bool) -> FinalCorpusBuildResult:
        if not write:
            return self.verify()
        config = _BuildConfig.model_validate_json(self._config_path.read_text(encoding="utf-8"))
        if (
            config.frozen_on != date(2026, 8, 5)
            or config.annual_report_years != (2022, 2023, 2024, 2025)
            or pymupdf.__version__ != config.projection.renderer_version
        ):
            raise FinalCorpusBuildError(
                "final_corpus_config_conflict",
                "M21 config, annual years, or PyMuPDF runtime has drifted.",
            )
        user_agent = os.environ.get(config.sec_user_agent_environment, "").strip()
        client = _SecClient(
            user_agent=user_agent,
            snapshot_root=self._final_raw_root / "sec-submissions",
        )
        legacy_by_key = {
            (value.company_code, value.form, value.report_date): value
            for value in config.legacy_documents
        }
        companies = [FinalCorpusCompany(**value.model_dump()) for value in config.companies]
        documents: list[FinalCorpusDocument] = []
        by_company: dict[str, list[FinalCorpusDocument]] = {}
        ordinal = 0
        for company in config.companies:
            rows = self._select_company_filings(client, company=company, config=config)
            company_documents: list[FinalCorpusDocument] = []
            for row in rows:
                legacy = legacy_by_key.get((company.company_code, row.form, row.report_date))
                if legacy is None:
                    document = self._build_sec_document(
                        ordinal=ordinal,
                        company=company,
                        row=row,
                        config=config,
                        client=client,
                    )
                else:
                    document = self._build_legacy_document(
                        ordinal=ordinal,
                        company=company,
                        row=row,
                        manifest_file_name=legacy.manifest_file_name,
                        source_kind="legacy_official_pdf",
                        event_types=("share_repurchase",),
                        chunk_config=self._filing_chunk_config,
                    )
                documents.append(document)
                company_documents.append(document)
                ordinal += 1
            by_company[company.company_code] = company_documents

        tru_company = FinalCorpusCompany(
            ordinal=len(companies),
            company_code="TRU",
            company_name="TransUnion",
            cik="0001513514",
            industry="financials",
            benchmark_symbol="XLF",
            split="adversarial",
        )
        companies.append(tru_company)
        correction_documents = self._build_correction_documents(
            start_ordinal=ordinal,
            manifest_file_names=config.correction_documents,
            company=tru_company,
        )
        documents.extend(correction_documents)
        by_company["TRU"] = correction_documents

        chains = self._build_event_chains(
            companies=companies,
            by_company=by_company,
        )
        manifest = FinalCorpusManifest(
            schema_version="1.0",
            corpus_id="alphalens_final_corpus",
            corpus_version="alphalens_final_corpus_v1",
            frozen_on=config.frozen_on,
            report_date_from=config.report_date_from,
            report_date_to=config.report_date_to,
            filing_date_cutoff=config.filing_date_cutoff,
            split_policy="company_event_chain_isolated_with_final_holdback_v1",
            companies=tuple(companies),
            documents=tuple(documents),
            event_chains=tuple(chains),
            sec_submission_snapshot_sha256s=tuple(sorted(client.snapshot_sha256s)),
            legacy_temporal_corpus_fingerprint=_sha256_file(
                self._root / "data" / "corpora" / "temporal-repurchase-foundation-v1.json"
            ),
            legacy_correction_corpus_fingerprint=_sha256_file(
                self._root / "data" / "corpora" / "transunion-correction-foundation-v1.json"
            ),
            production_approved=False,
            limitations=(
                "110 scaled filings use official SEC Inline XBRL HTML source snapshots "
                "and deterministic PyMuPDF viewer-PDF projections.",
                "Ten accepted Apple/NVIDIA filing PDFs and three TransUnion correction "
                "PDFs retain their frozen upstream identities.",
                "M21 freezes data and split identities; unified quality, performance, "
                "security, and production gates remain M22-M23.",
            ),
        )
        validate_final_corpus_manifest(manifest)
        payload = canonical_final_corpus_manifest_bytes(manifest)
        self._output_path.parent.mkdir(parents=True, exist_ok=True)
        _write_immutable(self._output_path, payload)
        return _result(
            "FINAL_CORPUS_BUILT",
            manifest=manifest,
            output_path=self._output_path,
            root=self._root,
        )

    def verify(self) -> FinalCorpusBuildResult:
        from alphalens_core.final_corpus import parse_final_corpus_manifest_bytes

        if not self._output_path.is_file():
            raise FinalCorpusBuildError(
                "final_corpus_missing",
                "Run the explicit M21 builder before offline verification.",
            )
        manifest = parse_final_corpus_manifest_bytes(self._output_path.read_bytes())
        validate_final_corpus_manifest(manifest)
        for digest in manifest.sec_submission_snapshot_sha256s:
            path = self._final_raw_root / "sec-submissions" / f"{digest}.json"
            _require_file_identity(path, expected_sha256=digest)
        for document in manifest.documents:
            self._verify_document_artifacts(document)
        return _result(
            "FINAL_CORPUS_VERIFIED",
            manifest=manifest,
            output_path=self._output_path,
            root=self._root,
        )

    def _select_company_filings(
        self,
        client: _SecClient,
        *,
        company: _CompanyConfig,
        config: _BuildConfig,
    ) -> tuple[FilingRow, ...]:
        root_url = f"{config.sec_submissions_base_url}/CIK{company.cik}.json"
        root = client.get_json(root_url)
        filings = _require_mapping(root, "filings")
        rows = list(_rows_from_parallel(_require_mapping(filings, "recent")))
        for file_value in _require_sequence(filings.get("files", []), "files"):
            file_mapping = _as_mapping(file_value, "submission file")
            filing_from = date.fromisoformat(_as_string(file_mapping["filingFrom"]))
            filing_to = date.fromisoformat(_as_string(file_mapping["filingTo"]))
            if filing_to < config.report_date_from or filing_from > config.filing_date_cutoff:
                continue
            name = _as_string(file_mapping["name"])
            supplemental = client.get_json(f"{config.sec_submissions_base_url}/{name}")
            rows.extend(_rows_from_parallel(supplemental))
        return select_final_filings(
            rows,
            report_date_from=config.report_date_from,
            report_date_to=config.report_date_to,
            filing_date_cutoff=config.filing_date_cutoff,
            annual_years=config.annual_report_years,
            quarterly_count=config.quarterly_filings_per_company,
        )

    def _build_sec_document(
        self,
        *,
        ordinal: int,
        company: _CompanyConfig,
        row: FilingRow,
        config: _BuildConfig,
        client: _SecClient,
    ) -> FinalCorpusDocument:
        document_id = _sec_document_id(company.company_code, row)
        record_path = self._final_raw_root / "documents" / document_id / "record.json"
        if record_path.is_file():
            document = FinalCorpusDocument.model_validate_json(
                record_path.read_text(encoding="utf-8")
            )
            expected = (
                document.ordinal == ordinal
                and document.company_code == company.company_code
                and document.document_type == row.form
                and document.report_date == row.report_date
                and document.filing_date == row.filing_date
                and document.split == company.split
            )
            if not expected:
                raise FinalCorpusBuildError(
                    "cached_document_identity_conflict",
                    f"Cached M21 document conflicts with selection: {document_id}",
                )
            self._verify_document_artifacts(document)
            return document

        cik_unpadded = company.cik.lstrip("0")
        accession_compact = row.accession_number.replace("-", "")
        source_url = (
            f"{config.sec_archives_base_url}/{cik_unpadded}/"
            f"{accession_compact}/{row.primary_document}"
        )
        html = client.get_html(source_url)
        source_sha256 = hashlib.sha256(html).hexdigest()
        document_root = self._final_raw_root / "documents" / document_id
        source_path = document_root / "source" / f"{source_sha256}.html"
        _write_immutable(source_path, html)

        pdf = _project_html_to_pdf(
            html,
            projection=config.projection,
        )
        pdf_sha256 = hashlib.sha256(pdf).hexdigest()
        pdf_path = document_root / "viewer" / f"{pdf_sha256}.pdf"
        _write_immutable(pdf_path, pdf)
        with pymupdf.open(stream=pdf, filetype="pdf") as raw_projected:
            projected = cast(_PyMuPdfDocument, raw_projected)
            page_count = projected.page_count

        parser = PyMuPDFDocumentParser(self._parser_config)
        document_ir = parser.parse(
            pdf_path,
            document_id=document_id,
            source_sha256=pdf_sha256,
        )
        document_ir_payload = canonical_document_ir_bytes(document_ir)
        document_ir_hash = document_ir_sha256(document_ir_payload)
        _write_immutable(
            document_root / "document-ir" / f"{document_ir_hash}.json",
            document_ir_payload,
        )
        title = f"{company.company_name} Form {row.form} for {row.report_date.isoformat()}"
        chunk_document = _ChunkDocument(
            document_id=document_id,
            document_type=row.form,
            company_name=company.company_name,
            title=title,
            published_date=row.filing_date,
            source=_ChunkSource(expected_sha256=pdf_sha256),
        )
        chunk_set = ParentChildChunkBuilder(self._filing_chunk_config).build(
            document_ir,
            document_ir_sha256=document_ir_hash,
            document=cast(ChunkDocumentMetadata, chunk_document),
        )
        chunk_payload = canonical_chunk_set_bytes(chunk_set)
        chunk_hash = chunk_set_sha256(chunk_payload)
        _write_immutable(
            document_root / "chunk-set" / f"{chunk_hash}.json",
            chunk_payload,
        )
        anchor = _find_repurchase_anchor(
            document_ir,
            chunk_set=chunk_set,
            report_date=row.report_date,
        )
        document = FinalCorpusDocument(
            ordinal=ordinal,
            document_id=document_id,
            company_code=company.company_code,
            company_name=company.company_name,
            industry=company.industry,
            benchmark_symbol=company.benchmark_symbol,
            split=company.split,
            title=title,
            document_type=row.form,
            event_types=("share_repurchase",),
            filing_date=row.filing_date,
            report_date=row.report_date,
            report_period=f"period-ending-{row.report_date.isoformat()}",
            source=FinalSourceIdentity(
                source_kind="sec_inline_xbrl_html",
                source_url=TypeAdapter(AnyHttpUrl).validate_python(source_url),
                allowed_host="www.sec.gov",
                source_media_type="text/html",
                source_sha256=source_sha256,
                source_size_bytes=len(html),
                source_file_name=row.primary_document,
                accession_number=row.accession_number,
                primary_document=row.primary_document,
            ),
            viewer_pdf=FinalViewerPdfIdentity(
                viewer_kind="pymupdf_html_projection",
                pdf_sha256=pdf_sha256,
                pdf_size_bytes=len(pdf),
                page_count=page_count,
                renderer_name=config.projection.renderer_name,
                renderer_version=config.projection.renderer_version,
                renderer_config_version=config.projection.config_version,
                renderer_fingerprint=config.projection.fingerprint,
            ),
            parser_name="PyMuPDF",
            parser_version="1.28.0",
            parser_config_version=self._parser_config.config_version,
            parser_fingerprint=self._parser_config.fingerprint,
            parse_status=document_ir.parse_status,
            parse_quality=document_ir.parse_quality,
            document_ir_sha256=document_ir_hash,
            chunk_config_version=self._filing_chunk_config.config_version,
            chunk_config_fingerprint=self._filing_chunk_config.fingerprint,
            chunk_set_sha256=chunk_hash,
            parent_count=len(chunk_set.parents),
            child_count=len(chunk_set.children),
            text_character_count=_document_text_character_count(document_ir),
            evidence_anchors=(anchor,),
        )
        _write_immutable(
            record_path,
            _canonical_json_bytes(document.model_dump(mode="json")),
        )
        return document

    def _build_legacy_document(
        self,
        *,
        ordinal: int,
        company: _CompanyConfig | FinalCorpusCompany,
        row: FilingRow,
        manifest_file_name: str,
        source_kind: Literal["legacy_official_pdf", "legacy_correction_pdf"],
        event_types: tuple[Literal["share_repurchase", "correction"], ...],
        chunk_config: ChunkConfig,
        correction_anchor: StableEvidenceAnchor | None = None,
    ) -> FinalCorpusDocument:
        manifest = self._manifest_catalog.load_manifest(manifest_file_name)
        source = manifest.document.source
        source_path = self._raw_root / build_source_object_key(
            manifest.document.document_id,
            source.expected_sha256,
        )
        _require_file_identity(
            source_path,
            expected_sha256=source.expected_sha256,
            expected_size=source.expected_size_bytes,
        )
        ir_key = build_document_ir_object_key(
            manifest.document.document_id,
            source.expected_sha256,
            self._parser_config.fingerprint,
        )
        ir_payload = (self._raw_root / ir_key).read_bytes()
        document_ir = parse_document_ir_bytes(ir_payload)
        ir_hash = document_ir_sha256(ir_payload)
        chunk_key = build_chunk_set_object_key(
            manifest.document.document_id,
            ir_hash,
            chunk_config.fingerprint,
        )
        chunk_payload = (self._raw_root / chunk_key).read_bytes()
        chunk_set = parse_chunk_set_bytes(chunk_payload)
        chunk_hash = chunk_set_sha256(chunk_payload)
        anchor = correction_anchor or _find_repurchase_anchor(
            document_ir,
            chunk_set=chunk_set,
            report_date=row.report_date,
        )
        with pymupdf.open(source_path) as raw_pdf:
            pdf = cast(_PyMuPdfDocument, raw_pdf)
            page_count = pdf.page_count
        document_type = manifest.document.document_type
        if document_type not in {"10-K", "10-Q", "10-Q/A"}:
            raise FinalCorpusBuildError(
                "legacy_document_type_invalid",
                f"Unsupported legacy document type: {document_type}",
            )
        return FinalCorpusDocument(
            ordinal=ordinal,
            document_id=manifest.document.document_id,
            company_code=company.company_code,
            company_name=company.company_name,
            industry=company.industry,
            benchmark_symbol=company.benchmark_symbol,
            split=company.split,
            title=manifest.document.title,
            document_type=cast(Literal["10-K", "10-Q", "10-Q/A"], document_type),
            event_types=event_types,
            filing_date=manifest.document.published_date,
            report_date=row.report_date,
            report_period=manifest.document.report_period
            or f"period-ending-{row.report_date.isoformat()}",
            source=FinalSourceIdentity(
                source_kind=source_kind,
                source_url=source.url,
                allowed_host=source.allowed_host,
                source_media_type="application/pdf",
                source_sha256=source.expected_sha256,
                source_size_bytes=source.expected_size_bytes,
                source_file_name=source.file_name,
            ),
            viewer_pdf=FinalViewerPdfIdentity(
                viewer_kind="source_pdf",
                pdf_sha256=source.expected_sha256,
                pdf_size_bytes=source.expected_size_bytes,
                page_count=page_count,
            ),
            parser_name="PyMuPDF",
            parser_version="1.28.0",
            parser_config_version=self._parser_config.config_version,
            parser_fingerprint=self._parser_config.fingerprint,
            parse_status=document_ir.parse_status,
            parse_quality=document_ir.parse_quality,
            document_ir_sha256=ir_hash,
            chunk_config_version=chunk_config.config_version,
            chunk_config_fingerprint=chunk_config.fingerprint,
            chunk_set_sha256=chunk_hash,
            parent_count=len(chunk_set.parents),
            child_count=len(chunk_set.children),
            text_character_count=_document_text_character_count(document_ir),
            evidence_anchors=(anchor, *_legacy_multimodal_anchors(document_ir)),
            legacy_manifest_file_name=manifest_file_name,
        )

    def _build_correction_documents(
        self,
        *,
        start_ordinal: int,
        manifest_file_names: tuple[str, ...],
        company: FinalCorpusCompany,
    ) -> list[FinalCorpusDocument]:
        correction_path = (
            self._root / "data" / "corpora" / "transunion-correction-foundation-v1.json"
        )
        correction = json.loads(correction_path.read_text(encoding="utf-8"))
        evidence_by_document: dict[str, list[Mapping[str, Any]]] = {}
        for value in _require_sequence(correction["evidence"], "correction Evidence"):
            mapping = _as_mapping(value, "correction Evidence")
            evidence_by_document.setdefault(
                _as_string(mapping["document_id"]),
                [],
            ).append(mapping)
        report_dates = {
            "transunion-2023-q3-10q.original-v1.json": date(2023, 9, 30),
            "transunion-2023-q3-10qa.correction-v1.json": date(2023, 9, 30),
            "transunion-2024-q3-10q.supplement-v1.json": date(2024, 9, 30),
        }
        preferred_evidence = {
            "document_transunion_2023_q3_10q_original": ("evidence_tru_original_income_table"),
            "document_transunion_2023_q3_10qa_correction": ("evidence_tru_correction_error"),
            "document_transunion_2024_q3_10q_supplement": (
                "evidence_tru_supplement_comparative_table"
            ),
        }
        documents: list[FinalCorpusDocument] = []
        for offset, file_name in enumerate(manifest_file_names):
            manifest = self._manifest_catalog.load_manifest(file_name)
            candidates = evidence_by_document[manifest.document.document_id]
            selected_id = preferred_evidence[manifest.document.document_id]
            selected = next(
                value for value in candidates if _as_string(value["evidence_id"]) == selected_id
            )
            quote = _as_string(selected["quote"])
            anchor = StableEvidenceAnchor(
                evidence_id=selected_id,
                document_id=manifest.document.document_id,
                block_id=_as_string(selected["block_id"]),
                page_number=int(selected["page_number"]),
                quote=quote,
                quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
                evidence_kind="correction",
            )
            row = FilingRow(
                accession_number="0000000000-00-000000",
                filing_date=manifest.document.published_date,
                report_date=report_dates[file_name],
                form=cast(Literal["10-K", "10-Q"], "10-Q"),
                primary_document=manifest.document.source.file_name,
            )
            document = self._build_legacy_document(
                ordinal=start_ordinal + offset,
                company=company,
                row=row,
                manifest_file_name=file_name,
                source_kind="legacy_correction_pdf",
                event_types=("correction",),
                chunk_config=self._correction_chunk_config,
                correction_anchor=anchor,
            )
            documents.append(document)
        return documents

    def _build_event_chains(
        self,
        *,
        companies: Sequence[FinalCorpusCompany],
        by_company: Mapping[str, list[FinalCorpusDocument]],
    ) -> list[FinalCorpusEventChain]:
        chains: list[FinalCorpusEventChain] = []
        for company in companies:
            documents = sorted(
                by_company[company.company_code],
                key=lambda value: (
                    value.report_date,
                    value.filing_date,
                    value.document_id,
                ),
            )
            if company.company_code == "TRU":
                chains.append(
                    FinalCorpusEventChain(
                        ordinal=len(chains),
                        event_chain_id="event_tru_q3_2023_financial_restatement",
                        company_code="TRU",
                        event_type="correction",
                        split="adversarial",
                        document_ids=tuple(value.document_id for value in documents),
                        evidence_ids=tuple(
                            value.evidence_anchors[0].evidence_id for value in documents
                        ),
                        start_date=documents[0].report_date,
                        end_date=documents[-1].report_date,
                    )
                )
                continue
            if len(documents) != 12:
                raise FinalCorpusBuildError(
                    "company_document_count_invalid",
                    f"{company.company_code} does not contain 12 selected filings.",
                )
            for group_index in range(3):
                group = documents[group_index * 4 : (group_index + 1) * 4]
                chains.append(
                    FinalCorpusEventChain(
                        ordinal=len(chains),
                        event_chain_id=(
                            f"event_{company.company_code.lower()}_repurchase_"
                            f"chain_{group_index + 1:02d}"
                        ),
                        company_code=company.company_code,
                        event_type="share_repurchase",
                        split=company.split,
                        document_ids=tuple(value.document_id for value in group),
                        evidence_ids=tuple(
                            value.evidence_anchors[0].evidence_id for value in group
                        ),
                        start_date=group[0].report_date,
                        end_date=group[-1].report_date,
                    )
                )
        return chains

    def _verify_document_artifacts(self, document: FinalCorpusDocument) -> None:
        if document.source.source_kind == "sec_inline_xbrl_html":
            root = self._final_raw_root / "documents" / document.document_id
            _require_file_identity(
                root / "source" / f"{document.source.source_sha256}.html",
                expected_sha256=document.source.source_sha256,
                expected_size=document.source.source_size_bytes,
            )
            _require_file_identity(
                root / "viewer" / f"{document.viewer_pdf.pdf_sha256}.pdf",
                expected_sha256=document.viewer_pdf.pdf_sha256,
                expected_size=document.viewer_pdf.pdf_size_bytes,
            )
            ir_path = root / "document-ir" / f"{document.document_ir_sha256}.json"
            chunk_path = root / "chunk-set" / f"{document.chunk_set_sha256}.json"
            expected_derived_source_sha256 = document.viewer_pdf.pdf_sha256
        else:
            manifest = self._manifest_catalog.load_manifest(
                document.legacy_manifest_file_name or ""
            )
            source_path = self._raw_root / build_source_object_key(
                document.document_id,
                manifest.document.source.expected_sha256,
            )
            _require_file_identity(
                source_path,
                expected_sha256=document.source.source_sha256,
                expected_size=document.source.source_size_bytes,
            )
            ir_path = self._raw_root / build_document_ir_object_key(
                document.document_id,
                document.source.source_sha256,
                document.parser_fingerprint,
            )
            chunk_path = self._raw_root / build_chunk_set_object_key(
                document.document_id,
                document.document_ir_sha256,
                document.chunk_config_fingerprint,
            )
            expected_derived_source_sha256 = document.source.source_sha256
        _require_file_identity(
            ir_path,
            expected_sha256=document.document_ir_sha256,
        )
        ir_payload = ir_path.read_bytes()
        document_ir = parse_document_ir_bytes(ir_payload)
        if (
            document_ir_sha256(ir_payload) != document.document_ir_sha256
            or document_ir.document_id != document.document_id
            or document_ir.source_hash != expected_derived_source_sha256
            or document_ir.parser_name != document.parser_name
            or document_ir.parser_version != document.parser_version
            or document_ir.parser_config_version != document.parser_config_version
            or document_ir.parser_fingerprint != document.parser_fingerprint
            or document_ir.parse_status != document.parse_status
            or document_ir.parse_quality != document.parse_quality
            or _document_text_character_count(document_ir) != document.text_character_count
        ):
            raise FinalCorpusBuildError(
                "document_ir_identity_conflict",
                f"M21 DocumentIR drifted for {document.document_id}.",
            )
        _require_file_identity(
            chunk_path,
            expected_sha256=document.chunk_set_sha256,
        )
        chunk_payload = chunk_path.read_bytes()
        chunk_set = parse_chunk_set_bytes(chunk_payload)
        if (
            chunk_set_sha256(chunk_payload) != document.chunk_set_sha256
            or chunk_set.document_id != document.document_id
            or chunk_set.source_hash != expected_derived_source_sha256
            or chunk_set.document_ir_hash != document.document_ir_sha256
            or chunk_set.chunk_config_version != document.chunk_config_version
            or chunk_set.chunk_config_fingerprint != document.chunk_config_fingerprint
            or len(chunk_set.parents) != document.parent_count
            or len(chunk_set.children) != document.child_count
        ):
            raise FinalCorpusBuildError(
                "chunk_set_identity_conflict",
                f"M21 ChunkSet drifted for {document.document_id}.",
            )
        _verify_evidence_anchors(
            document=document,
            document_ir=document_ir,
            chunk_set=chunk_set,
            chunk_set_source_block_ids={
                block_id for child in chunk_set.children for block_id in child.source_block_ids
            },
        )
        if "share_repurchase" in document.event_types:
            expected_anchor = _find_repurchase_anchor(
                document_ir,
                chunk_set=chunk_set,
                report_date=document.report_date,
            )
            actual_anchor = next(
                (
                    value
                    for value in document.evidence_anchors
                    if value.evidence_kind == "repurchase"
                ),
                None,
            )
            if actual_anchor != expected_anchor:
                raise FinalCorpusBuildError(
                    "repurchase_evidence_selection_conflict",
                    f"Repurchase Evidence selection drifted for {document.document_id}.",
                )


def select_final_filings(
    rows: Iterable[FilingRow],
    *,
    report_date_from: date,
    report_date_to: date,
    filing_date_cutoff: date,
    annual_years: Sequence[int],
    quarterly_count: int,
) -> tuple[FilingRow, ...]:
    by_accession: dict[str, FilingRow] = {}
    for value in rows:
        if not (
            report_date_from <= value.report_date <= report_date_to
            and value.filing_date <= filing_date_cutoff
            and value.form in {"10-K", "10-Q"}
        ):
            continue
        existing = by_accession.get(value.accession_number)
        if existing is not None and existing != value:
            raise FinalCorpusBuildError(
                "duplicate_accession_conflict",
                f"SEC accession {value.accession_number} has conflicting filing rows.",
            )
        by_accession[value.accession_number] = value
    filtered = tuple(by_accession.values())
    annuals: list[FilingRow] = []
    for year in annual_years:
        candidates = [
            value for value in filtered if value.form == "10-K" and value.report_date.year == year
        ]
        if not candidates:
            raise FinalCorpusBuildError(
                "annual_filing_missing",
                f"No accepted 10-K exists for report year {year}.",
            )
        annuals.append(
            max(
                candidates,
                key=lambda value: (
                    value.report_date,
                    value.filing_date,
                    value.accession_number,
                ),
            )
        )
    annual_accessions = {value.accession_number for value in annuals}
    quarters = sorted(
        (
            value
            for value in filtered
            if value.form == "10-Q" and value.accession_number not in annual_accessions
        ),
        key=lambda value: (
            value.report_date,
            value.filing_date,
            value.accession_number,
        ),
        reverse=True,
    )[:quarterly_count]
    if len(quarters) != quarterly_count:
        raise FinalCorpusBuildError(
            "quarterly_filing_count_invalid",
            f"Expected {quarterly_count} accepted 10-Q filings.",
        )
    return tuple(
        sorted(
            (*annuals, *quarters),
            key=lambda value: (
                value.report_date,
                value.filing_date,
                value.accession_number,
            ),
        )
    )


def _rows_from_parallel(value: Mapping[str, Any]) -> tuple[FilingRow, ...]:
    required = (
        "accessionNumber",
        "filingDate",
        "reportDate",
        "form",
        "primaryDocument",
    )
    columns = {key: _require_sequence(value.get(key), key) for key in required}
    lengths = {len(column) for column in columns.values()}
    if len(lengths) != 1:
        raise FinalCorpusBuildError(
            "sec_parallel_array_mismatch",
            "SEC submissions arrays have inconsistent lengths.",
        )
    rows: list[FilingRow] = []
    for index in range(next(iter(lengths), 0)):
        form = _as_string(columns["form"][index])
        if form not in {"10-K", "10-Q"}:
            continue
        accession_number = _as_string(columns["accessionNumber"][index])
        report_date = _as_string(columns["reportDate"][index])
        primary_document = _as_string(columns["primaryDocument"][index])
        if not report_date or not primary_document:
            continue
        if (
            _SEC_ACCESSION_PATTERN.fullmatch(accession_number) is None
            or _SEC_PRIMARY_DOCUMENT_PATTERN.fullmatch(primary_document) is None
        ):
            raise FinalCorpusBuildError(
                "sec_filing_identity_invalid",
                "SEC accession or primary-document filename is outside the safe boundary.",
            )
        try:
            filing_date = date.fromisoformat(_as_string(columns["filingDate"][index]))
            parsed_report_date = date.fromisoformat(report_date)
        except ValueError as error:
            raise FinalCorpusBuildError(
                "sec_filing_date_invalid",
                "SEC filing or report date is not a valid ISO date.",
            ) from error
        rows.append(
            FilingRow(
                accession_number=accession_number,
                filing_date=filing_date,
                report_date=parsed_report_date,
                form=cast(Literal["10-K", "10-Q"], form),
                primary_document=primary_document,
            )
        )
    return tuple(rows)


def _project_html_to_pdf(
    html: bytes,
    *,
    projection: _ProjectionConfig,
) -> bytes:
    if (
        pymupdf.__version__ != projection.renderer_version
        or projection.external_network_during_projection
    ):
        raise FinalCorpusBuildError(
            "projection_runtime_conflict",
            "PyMuPDF projection runtime or network boundary has drifted.",
        )
    try:
        raw_document = pymupdf.open(stream=html, filetype="html")
        document = cast(_PyMuPdfDocument, raw_document)
        try:
            if document.page_count < 1:
                raise FinalCorpusBuildError(
                    "projection_has_no_pages",
                    "SEC HTML projection produced no pages.",
                )
            payload = document.convert_to_pdf()
        finally:
            document.close()
    except FinalCorpusBuildError:
        raise
    except Exception as error:
        raise FinalCorpusBuildError(
            "projection_failed",
            "PyMuPDF could not create the deterministic viewer PDF.",
        ) from error
    if not payload.startswith(b"%PDF-") or len(payload) < 1024:
        raise FinalCorpusBuildError(
            "projection_pdf_invalid",
            "Projected viewer bytes are not a valid non-empty PDF.",
        )
    return payload


def _find_repurchase_anchor(
    document_ir: DocumentIR,
    *,
    chunk_set: ChunkSet | None = None,
    report_date: date | None = None,
) -> StableEvidenceAnchor:
    """Select a substantive, Child-covered repurchase disclosure.

    SEC filings frequently repeat repurchase terms in tables of contents,
    headings, cross-references, risk factors, mortgage disclosures, and repo
    accounting notes. Stable Eval Evidence must instead prefer an executed
    amount/share disclosure, then a bounded authorization/remaining-capacity
    disclosure. Page order is only a deterministic tie-breaker.
    """

    candidates: list[tuple[int, int, str, PageIR, BlockIR, str]] = []
    child_spans = _child_spans_by_block(chunk_set)
    for page in document_ir.pages:
        for block in page.blocks:
            text = block.text
            if text is None or not any(pattern.search(text) for pattern in _REPURCHASE_PATTERNS):
                continue
            for quote in _repurchase_quote_candidates(
                text,
                block_id=block.block_id,
                child_spans=child_spans,
            ):
                score = _repurchase_evidence_score(
                    quote,
                    report_date=report_date,
                )
                if score < _REPURCHASE_MINIMUM_SCORE:
                    continue
                candidates.append(
                    (-score, page.page_index, block.block_id, page, block, quote)
                )
    if not candidates:
        raise FinalCorpusBuildError(
            "repurchase_evidence_missing",
            f"No substantive repurchase Evidence exists in {document_ir.document_id}.",
        )
    _, _, _, page, block, quote = min(
        candidates,
        key=lambda value: value[:3],
    )
    suffix = document_ir.document_id.removeprefix("document_")
    return StableEvidenceAnchor(
        evidence_id=f"evidence_{suffix}_repurchase",
        document_id=document_ir.document_id,
        block_id=block.block_id,
        page_number=page.page_number,
        quote=quote,
        quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
        evidence_kind="repurchase",
    )


def _child_spans_by_block(
    chunk_set: ChunkSet | None,
) -> dict[str, tuple[tuple[int, int, str], ...]] | None:
    if chunk_set is None:
        return None
    values: dict[str, list[tuple[int, int, str]]] = {}
    for child in chunk_set.children:
        for span in child.source_spans:
            values.setdefault(span.block_id, []).append(
                (span.start_char, span.end_char, child.content)
            )
    return {key: tuple(value) for key, value in values.items()}


def _repurchase_quote_candidates(
    text: str,
    *,
    block_id: str,
    child_spans: Mapping[str, tuple[tuple[int, int, str], ...]] | None,
) -> tuple[str, ...]:
    if child_spans is None:
        match_start = _preferred_repurchase_match_start(text)
        return (_bounded_quote(text, match_start=match_start),)
    candidates: list[str] = []
    for start_char, end_char, child_content in child_spans.get(block_id, ()):
        segment = text[start_char:end_char].strip()
        if not segment or not any(pattern.search(segment) for pattern in _REPURCHASE_PATTERNS):
            continue
        match_start = _preferred_repurchase_match_start(segment)
        quote = _bounded_quote(segment, match_start=match_start)
        if quote not in child_content:
            raise FinalCorpusBuildError(
                "repurchase_evidence_child_conflict",
                "Repurchase Evidence text is not fully covered by its Child.",
            )
        candidates.append(quote)
    return tuple(dict.fromkeys(candidates))


def _preferred_repurchase_match_start(text: str) -> int:
    actual = _REPURCHASE_ACTUAL_ACTIVITY_PATTERN.search(text)
    if actual is not None:
        return actual.start()
    authorization = _REPURCHASE_AUTHORIZATION_PATTERN.search(text)
    if authorization is not None:
        return authorization.start()
    starts = [
        match.start()
        for pattern in _REPURCHASE_PATTERNS
        for match in [pattern.search(text)]
        if match is not None
    ]
    return min(starts, default=0)


def _repurchase_evidence_score(
    text: str,
    *,
    report_date: date | None = None,
) -> int:
    normalized = " ".join(text.split())
    lowered = normalized.lower()
    digit_count = sum(character.isdigit() for character in normalized)
    has_amount = _REPURCHASE_AMOUNT_PATTERN.search(normalized) is not None
    has_equity = _REPURCHASE_EQUITY_PATTERN.search(normalized) is not None
    has_actual_activity = (
        _REPURCHASE_ACTUAL_ACTIVITY_PATTERN.search(normalized) is not None
    )
    has_authorization = (
        _REPURCHASE_AUTHORIZATION_PATTERN.search(normalized) is not None
    )
    score = 0
    score += 190 if has_actual_activity else 0
    score += 105 if has_equity else 0
    score += 85 if has_amount else 0
    score += 45 if _REPURCHASE_PERIOD_PATTERN.search(normalized) is not None else 0
    score += 35 if re.search(r"\brepurchased\b", normalized, re.IGNORECASE) else 0
    score += 30 if has_authorization else 0
    if report_date is not None:
        report_year = str(report_date.year)
        score += 120 if report_year in normalized else 0
        score += 45 if report_date.isoformat() in normalized else 0
    score += min(digit_count, 30)
    score += min(len(normalized), 800) // 40
    if len(normalized) < 100:
        score -= 180
    if digit_count == 0:
        score -= 140
    if not has_amount:
        score -= 80
    if not has_equity:
        score -= 90
    if (
        _NON_EQUITY_REPURCHASE_PATTERN.search(normalized) is not None
        and not has_equity
    ):
        score -= 250
    if ("item 5" in lowered or "table of contents" in lowered) and len(normalized) < 240:
        score -= 220
    if lowered.startswith(("refer to", "see ")) and not has_amount:
        score -= 180
    if "risk" in lowered and not has_amount:
        score -= 120
    return score


def _bounded_quote(text: str, *, match_start: int) -> str:
    normalized = text.strip()
    if len(normalized) <= 1200:
        return normalized
    start = max(0, match_start - 300)
    end = min(len(normalized), start + 1200)
    start = max(0, end - 1200)
    return normalized[start:end].strip()


def _sec_document_id(company_code: str, row: FilingRow) -> str:
    form = row.form.lower().replace("-", "")
    return f"document_sec_{company_code.lower()}_{row.report_date.strftime('%Y%m%d')}_{form}"


def _document_text_character_count(document_ir: DocumentIR) -> int:
    return sum(
        len(block.text)
        for page in document_ir.pages
        for block in page.blocks
        if block.text is not None
    )


def _legacy_multimodal_anchors(
    document_ir: DocumentIR,
) -> tuple[StableEvidenceAnchor, ...]:
    if document_ir.document_id != "document_apple_2024_10k":
        return ()
    blocks = {block.block_id: (page, block) for page in document_ir.pages for block in page.blocks}
    anchors: list[StableEvidenceAnchor] = []
    for evidence_id, block_id, artifact_id in _APPLE_MULTIMODAL_ANCHOR_SPECS:
        selected = blocks.get(block_id)
        if selected is None:
            raise FinalCorpusBuildError(
                "legacy_multimodal_evidence_missing",
                f"Frozen M20 Evidence Block is missing: {block_id}",
            )
        page, block = selected
        if block.text is None:
            raise FinalCorpusBuildError(
                "legacy_multimodal_evidence_missing",
                f"Frozen M20 Evidence Block is not text: {block_id}",
            )
        quote = block.text.strip()
        anchors.append(
            StableEvidenceAnchor(
                evidence_id=evidence_id,
                document_id=document_ir.document_id,
                block_id=block_id,
                artifact_id=artifact_id,
                page_number=page.page_number,
                quote=quote,
                quote_sha256=hashlib.sha256(quote.encode()).hexdigest(),
                evidence_kind="multimodal",
            )
        )
    return tuple(anchors)


def _verify_evidence_anchors(
    *,
    document: FinalCorpusDocument,
    document_ir: DocumentIR,
    chunk_set: ChunkSet,
    chunk_set_source_block_ids: set[str],
) -> None:
    blocks: dict[str, tuple[PageIR, BlockIR]] = {
        block.block_id: (page, block) for page in document_ir.pages for block in page.blocks
    }
    for anchor in document.evidence_anchors:
        selected = blocks.get(anchor.block_id)
        if selected is None:
            raise FinalCorpusBuildError(
                "evidence_block_missing",
                f"Evidence Block is missing for {document.document_id}.",
            )
        page, block = selected
        if (
            page.page_number != anchor.page_number
            or block.text is None
            or anchor.quote not in block.text
            or anchor.block_id not in chunk_set_source_block_ids
            or not any(
                anchor.block_id in child.source_block_ids
                and anchor.quote in child.content
                for child in chunk_set.children
            )
        ):
            raise FinalCorpusBuildError(
                "evidence_anchor_conflict",
                f"Evidence anchor drifted for {document.document_id}.",
            )


def _result(
    status: Literal["FINAL_CORPUS_BUILT", "FINAL_CORPUS_VERIFIED"],
    *,
    manifest: FinalCorpusManifest,
    output_path: Path,
    root: Path,
) -> FinalCorpusBuildResult:
    split_counts: dict[str, int] = {}
    for company in manifest.companies:
        split_counts[company.split] = split_counts.get(company.split, 0) + 1
    return FinalCorpusBuildResult(
        status=status,
        output_path=output_path.relative_to(root).as_posix(),
        corpus_fingerprint=manifest.fingerprint,
        company_count=len(manifest.companies),
        industry_count=len({value.industry for value in manifest.companies}),
        document_count=len(manifest.documents),
        sec_html_document_count=sum(
            value.source.source_kind == "sec_inline_xbrl_html" for value in manifest.documents
        ),
        legacy_pdf_document_count=sum(
            value.source.source_kind != "sec_inline_xbrl_html" for value in manifest.documents
        ),
        event_chain_count=len(manifest.event_chains),
        source_snapshot_count=len(manifest.sec_submission_snapshot_sha256s),
        parent_count=sum(value.parent_count for value in manifest.documents),
        child_count=sum(value.child_count for value in manifest.documents),
        split_company_counts=split_counts,
        production_approved=False,
    )


def _canonical_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _write_immutable(path: Path, payload: bytes) -> None:
    if path.is_file():
        if path.read_bytes() != payload:
            raise FinalCorpusBuildError(
                "immutable_artifact_conflict",
                f"Existing artifact bytes conflict at {path}.",
            )
        return
    if path.exists():
        raise FinalCorpusBuildError(
            "immutable_artifact_conflict",
            f"Artifact path is not a regular file: {path}.",
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


def _require_file_identity(
    path: Path,
    *,
    expected_sha256: str,
    expected_size: int | None = None,
) -> None:
    if not path.is_file():
        raise FinalCorpusBuildError(
            "artifact_missing",
            f"Required M21 artifact is missing: {path}",
        )
    if expected_size is not None and path.stat().st_size != expected_size:
        raise FinalCorpusBuildError(
            "artifact_size_conflict",
            f"M21 artifact size conflicts at {path}.",
        )
    if _sha256_file(path) != expected_sha256:
        raise FinalCorpusBuildError(
            "artifact_hash_conflict",
            f"M21 artifact SHA-256 conflicts at {path}.",
        )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require_mapping(value: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    nested = value.get(key)
    return _as_mapping(nested, key)


def _as_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FinalCorpusBuildError("sec_schema_invalid", f"{label} must be an object.")
    return cast(Mapping[str, Any], value)


def _require_sequence(value: object, label: str) -> Sequence[Any]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise FinalCorpusBuildError("sec_schema_invalid", f"{label} must be an array.")
    return cast(Sequence[Any], value)


def _as_string(value: object) -> str:
    if not isinstance(value, str):
        raise FinalCorpusBuildError("sec_schema_invalid", "SEC field must be text.")
    return value
