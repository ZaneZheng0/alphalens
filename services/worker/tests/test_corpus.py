import hashlib
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alphalens_core.chunks import load_chunk_config
from alphalens_core.documents import (
    BlockIR,
    DocumentIR,
    DocumentManifestCatalog,
    DocumentPreflight,
    NormalizedRect,
    PageIR,
    PageQuality,
    ParseQualityMetrics,
    ParserQualityWeights,
    build_block_id,
    canonical_document_ir_bytes,
    load_pdf_parser_config,
)
from alphalens_core.temporal import (
    CorporateEvent,
    CorpusDocument,
    DocumentRelation,
    TemporalCorpusManifest,
    canonical_temporal_batch_report_bytes,
)
from alphalens_worker.chunking.service import DocumentChunkResult
from alphalens_worker.corpus.service import (
    TemporalCorpusBatchError,
    TemporalCorpusBatchService,
)
from alphalens_worker.ingestion.service import DocumentIngestionResult
from alphalens_worker.parsing.service import DocumentParseResult


def test_temporal_corpus_batch_is_deterministic_and_idempotent(
    tmp_path: Path,
) -> None:
    fixture = _build_fixture(tmp_path)
    service = fixture.service

    first = service.run(fixture.corpus)
    second = service.run(fixture.corpus)

    assert canonical_temporal_batch_report_bytes(first) == (
        canonical_temporal_batch_report_bytes(second)
    )
    assert first.document_count == 4
    assert {
        block_id
        for document in first.documents
        for block_id in document.relation_evidence_block_ids
    } == {
        "block_document_aapl_later_p0001_b0000",
        "block_document_nvda_later_p0001_b0000",
    }
    expected_order = [
        "aapl-earlier.json",
        "aapl-later.json",
        "nvda-earlier.json",
        "nvda-later.json",
    ]
    assert fixture.ingestion.calls == expected_order * 2
    assert fixture.parsing.calls == expected_order * 2
    assert fixture.chunking.calls == expected_order * 2


def test_temporal_corpus_batch_attributes_stage_failure(
    tmp_path: Path,
) -> None:
    fixture = _build_fixture(
        tmp_path,
        chunk_failure_manifest="nvda-earlier.json",
    )

    with pytest.raises(TemporalCorpusBatchError) as captured:
        fixture.service.run(fixture.corpus)

    assert captured.value.code == "document_chunk_failed"
    assert captured.value.stage == "chunk"
    assert captured.value.document_id == "document_nvda_earlier"


class _Fixture:
    def __init__(
        self,
        *,
        corpus: TemporalCorpusManifest,
        service: TemporalCorpusBatchService,
        ingestion: "_IngestionStub",
        parsing: "_ParsingStub",
        chunking: "_ChunkingStub",
    ) -> None:
        self.corpus = corpus
        self.service = service
        self.ingestion = ingestion
        self.parsing = parsing
        self.chunking = chunking


class _DocumentIRStoreStub:
    def __init__(self, payloads: dict[str, bytes]) -> None:
        self._payloads = payloads

    def read_bytes(self, object_key: str) -> bytes:
        return self._payloads[object_key]


class _IngestionStub:
    def __init__(
        self,
        results: dict[str, DocumentIngestionResult],
    ) -> None:
        self._results = results
        self.calls: list[str] = []

    def acquire(self, manifest_file_name: str) -> DocumentIngestionResult:
        self.calls.append(manifest_file_name)
        return self._results[manifest_file_name]


class _ParsingStub:
    def __init__(
        self,
        results: dict[str, DocumentParseResult],
    ) -> None:
        self._results = results
        self.calls: list[str] = []

    def parse(self, manifest_file_name: str) -> DocumentParseResult:
        self.calls.append(manifest_file_name)
        return self._results[manifest_file_name]


class _ChunkingStub:
    def __init__(
        self,
        results: dict[str, DocumentChunkResult],
        *,
        failure_manifest: str | None,
    ) -> None:
        self._results = results
        self._failure_manifest = failure_manifest
        self.calls: list[str] = []

    def chunk(self, manifest_file_name: str) -> DocumentChunkResult:
        self.calls.append(manifest_file_name)
        if manifest_file_name == self._failure_manifest:
            raise RuntimeError("synthetic chunk failure")
        return self._results[manifest_file_name]


def _build_fixture(
    tmp_path: Path,
    *,
    chunk_failure_manifest: str | None = None,
) -> _Fixture:
    root = Path(__file__).resolve().parents[3]
    parser_config = load_pdf_parser_config(
        root / "configs" / "parser" / "pymupdf-v1.json"
    )
    chunk_config = load_chunk_config(
        root
        / "configs"
        / "chunking"
        / "parent-child-filings-v2.json"
    )
    manifest_directory = tmp_path / "manifests"
    manifest_directory.mkdir()
    entries = (
        (
            "aapl-earlier.json",
            "document_aapl_earlier",
            "AAPL",
            "2024-01-01",
        ),
        (
            "aapl-later.json",
            "document_aapl_later",
            "AAPL",
            "2025-01-01",
        ),
        (
            "nvda-earlier.json",
            "document_nvda_earlier",
            "NVDA",
            "2024-01-01",
        ),
        (
            "nvda-later.json",
            "document_nvda_later",
            "NVDA",
            "2025-01-01",
        ),
    )
    source_hashes: dict[str, str] = {}
    for file_name, document_id, company_code, published_date in entries:
        source_hash = hashlib.sha256(document_id.encode()).hexdigest()
        source_hashes[document_id] = source_hash
        payload = {
            "schema_version": "1.0",
            "manifest_id": file_name.removesuffix(".json"),
            "verified_at": "2026-08-03",
            "document": {
                "document_id": document_id,
                "company_code": company_code,
                "company_name": company_code,
                "title": f"{company_code} fixture filing",
                "document_type": "10-Q",
                "published_date": published_date,
                "report_period": "fixture",
                "source": {
                    "name": "Fixture",
                    "url": f"https://example.com/{file_name}.pdf",
                    "allowed_host": "example.com",
                    "media_type": "application/pdf",
                    "expected_sha256": source_hash,
                    "expected_size_bytes": 10,
                    "file_name": f"{file_name}.pdf",
                },
            },
        }
        (manifest_directory / file_name).write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

    corpus = _fixture_corpus()
    ir_payloads: dict[str, bytes] = {}
    ingestion_results: dict[str, DocumentIngestionResult] = {}
    parsing_results: dict[str, DocumentParseResult] = {}
    chunking_results: dict[str, DocumentChunkResult] = {}
    for file_name, document_id, _, _ in entries:
        document_ir = _document_ir(
            document_id=document_id,
            source_hash=source_hashes[document_id],
            parser_fingerprint=parser_config.fingerprint,
        )
        ir_payload = canonical_document_ir_bytes(document_ir)
        document_ir_hash = hashlib.sha256(ir_payload).hexdigest()
        object_key = f"fixture/{document_id}.json"
        ir_payloads[object_key] = ir_payload
        chunk_set_hash = hashlib.sha256(
            f"chunks:{document_id}".encode()
        ).hexdigest()
        ingestion_results[file_name] = DocumentIngestionResult(
            status="ALREADY_PRESENT",
            manifest_id=file_name.removesuffix(".json"),
            document_id=document_id,
            object_key=(
                f"documents/{document_id}/source/"
                f"{source_hashes[document_id]}.pdf"
            ),
            source_hash=f"sha256:{source_hashes[document_id]}",
            size_bytes=10,
            content_type="application/pdf",
        )
        parsing_results[file_name] = DocumentParseResult(
            artifact_status="ALREADY_PRESENT",
            parse_status="PARSED",
            manifest_id=file_name.removesuffix(".json"),
            document_id=document_id,
            source_hash=f"sha256:{source_hashes[document_id]}",
            parser_name=parser_config.parser_name,
            parser_version=parser_config.parser_version,
            parser_config_version=parser_config.config_version,
            parser_fingerprint=parser_config.fingerprint,
            document_ir_hash=f"sha256:{document_ir_hash}",
            object_key=object_key,
            size_bytes=len(ir_payload),
            page_count=1,
            text_block_count=1,
            image_block_count=0,
            parse_quality=1,
        )
        chunking_results[file_name] = DocumentChunkResult(
            artifact_status="ALREADY_PRESENT",
            manifest_id=file_name.removesuffix(".json"),
            document_id=document_id,
            source_hash=f"sha256:{source_hashes[document_id]}",
            document_ir_hash=f"sha256:{document_ir_hash}",
            chunk_config_version=chunk_config.config_version,
            chunk_config_fingerprint=chunk_config.fingerprint,
            strategy=chunk_config.strategy,
            tokenizer_name=chunk_config.tokenizer.name,
            tokenizer_version=chunk_config.tokenizer.version,
            context_prefix_version=chunk_config.contextual_prefix.version,
            chunk_set_hash=f"sha256:{chunk_set_hash}",
            object_key=f"fixture/{document_id}-chunks.json",
            size_bytes=100,
            parent_count=1,
            child_count=1,
            maximum_child_units=20,
            maximum_contextualized_child_units=30,
            forced_overlap_child_count=0,
            excluded_boilerplate_block_count=0,
            represented_source_character_ratio=1,
        )

    ingestion = _IngestionStub(ingestion_results)
    parsing = _ParsingStub(parsing_results)
    chunking = _ChunkingStub(
        chunking_results,
        failure_manifest=chunk_failure_manifest,
    )
    service = TemporalCorpusBatchService(
        manifest_catalog=DocumentManifestCatalog(manifest_directory),
        document_ir_store=_DocumentIRStoreStub(ir_payloads),  # type: ignore[arg-type]
        ingestion_service=ingestion,  # type: ignore[arg-type]
        parsing_service=parsing,  # type: ignore[arg-type]
        chunking_service=chunking,  # type: ignore[arg-type]
        parser_config=parser_config,
        chunk_config=chunk_config,
    )
    return _Fixture(
        corpus=corpus,
        service=service,
        ingestion=ingestion,
        parsing=parsing,
        chunking=chunking,
    )


def _fixture_corpus() -> TemporalCorpusManifest:
    apple_event_id = "event_aapl_repurchase"
    nvidia_event_id = "event_nvda_repurchase"
    return TemporalCorpusManifest(
        schema_version="1.0",
        corpus_id="temporal_fixture",
        corpus_version="temporal_fixture_v1",
        frozen_on=date(2026, 8, 3),
        split_policy="company_event_chain_isolated_v1",
        chunk_config_version="parent-child-filings-v2",
        documents=(
            CorpusDocument(
                manifest_file_name="aapl-earlier.json",
                document_id="document_aapl_earlier",
                company_code="AAPL",
                split="development",
                event_ids=(apple_event_id,),
            ),
            CorpusDocument(
                manifest_file_name="aapl-later.json",
                document_id="document_aapl_later",
                company_code="AAPL",
                split="development",
                event_ids=(apple_event_id,),
            ),
            CorpusDocument(
                manifest_file_name="nvda-earlier.json",
                document_id="document_nvda_earlier",
                company_code="NVDA",
                split="held_out",
                event_ids=(nvidia_event_id,),
            ),
            CorpusDocument(
                manifest_file_name="nvda-later.json",
                document_id="document_nvda_later",
                company_code="NVDA",
                split="held_out",
                event_ids=(nvidia_event_id,),
            ),
        ),
        events=(
            CorporateEvent(
                event_id=apple_event_id,
                company_code="AAPL",
                event_type="share_repurchase",
                event_date=date(2024, 1, 1),
                status="IN_PROGRESS",
                split="development",
                title="Apple share repurchase fixture progression",
                document_ids=(
                    "document_aapl_earlier",
                    "document_aapl_later",
                ),
            ),
            CorporateEvent(
                event_id=nvidia_event_id,
                company_code="NVDA",
                event_type="share_repurchase",
                event_date=date(2024, 1, 1),
                status="IN_PROGRESS",
                split="held_out",
                title="NVIDIA share repurchase fixture progression",
                document_ids=(
                    "document_nvda_earlier",
                    "document_nvda_later",
                ),
            ),
        ),
        relations=(
            DocumentRelation(
                relation_id="relation_aapl_progress",
                event_id=apple_event_id,
                source_document_id="document_aapl_later",
                target_document_id="document_aapl_earlier",
                relation_type="PROGRESSES",
                effective_at=datetime(2025, 1, 1, tzinfo=UTC),
                evidence_block_id=(
                    "block_document_aapl_later_p0001_b0000"
                ),
                rationale="Later fixture filing reports a newer program state.",
            ),
            DocumentRelation(
                relation_id="relation_nvda_progress",
                event_id=nvidia_event_id,
                source_document_id="document_nvda_later",
                target_document_id="document_nvda_earlier",
                relation_type="PROGRESSES",
                effective_at=datetime(2025, 1, 1, tzinfo=UTC),
                evidence_block_id=(
                    "block_document_nvda_later_p0001_b0000"
                ),
                rationale="Later fixture filing reports a newer program state.",
            ),
        ),
        company_count=2,
        document_count=4,
        event_count=2,
        relation_count=2,
        adversarial_split_available=False,
        production_model_selection_eligible=False,
        limitations=("Synthetic worker corpus fixture.",),
    )


def _document_ir(
    *,
    document_id: str,
    source_hash: str,
    parser_fingerprint: str,
) -> DocumentIR:
    text = "Share repurchase state progressed."
    block_id = build_block_id(
        document_id=document_id,
        page_index=0,
        source_block_number=0,
    )
    bbox = NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2)
    return DocumentIR(
        schema_version="1.0",
        document_id=document_id,
        source_hash=source_hash,
        parser_name="PyMuPDF",
        parser_version="1.28.0",
        parser_config_version="pymupdf-v1",
        parser_fingerprint=parser_fingerprint,
        coordinate_system="normalized_top_left",
        parse_status="PARSED",
        preflight=DocumentPreflight(
            page_count=1,
            needs_password=False,
            pdf_page_label_rule_count=0,
            has_pdf_page_labels=False,
        ),
        pages=(
            PageIR(
                page_index=0,
                page_number=1,
                page_label=None,
                width=612,
                height=792,
                source_rotation=0,
                blocks=(
                    BlockIR(
                        block_id=block_id,
                        block_type="text",
                        text=text,
                        section_path=("Fixture",),
                        bbox=bbox,
                        reading_order=0,
                        source_block_number=0,
                    ),
                ),
                quality=PageQuality(
                    extraction_succeeded=True,
                    failure_code=None,
                    text_character_count=len(text),
                    text_block_count=1,
                    image_block_count=0,
                    invalid_bbox_count=0,
                    unsupported_block_count=0,
                    low_text=False,
                ),
            ),
        ),
        artifacts=(),
        parse_quality=1,
        quality_weights=ParserQualityWeights(
            page_success=0.4,
            text_coverage=0.4,
            bbox_validity=0.2,
        ),
        quality_metrics=ParseQualityMetrics(
            semantic_accuracy_evaluated=False,
            page_success_ratio=1,
            text_coverage_ratio=1,
            bbox_validity_ratio=1,
            failed_page_count=0,
            low_text_page_count=0,
            total_text_characters=len(text),
            text_block_count=1,
            image_block_count=0,
            invalid_bbox_count=0,
            unsupported_block_count=0,
        ),
    )
