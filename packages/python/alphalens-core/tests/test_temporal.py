from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.temporal import (
    CorporateEvent,
    CorpusDocument,
    DocumentRelation,
    TemporalBatchDocumentResult,
    TemporalCorpusBatchReport,
    TemporalCorpusCatalog,
    TemporalCorpusError,
    TemporalCorpusIntegrityError,
    TemporalCorpusManifest,
    canonical_temporal_batch_report_bytes,
    canonical_temporal_corpus_bytes,
    parse_temporal_batch_report_bytes,
    parse_temporal_corpus_bytes,
    validate_temporal_batch_report,
    validate_temporal_corpus_manifests,
)
from pydantic import ValidationError


def test_temporal_corpus_is_canonical_and_manifest_verified(
    tmp_path: Path,
) -> None:
    catalog = _write_manifest_catalog(tmp_path)
    corpus = _fixture_corpus()
    payload = canonical_temporal_corpus_bytes(corpus)

    assert parse_temporal_corpus_bytes(payload) == corpus
    validation = validate_temporal_corpus_manifests(
        corpus,
        catalog=catalog,
        relation_evidence_block_ids={
            "block_document_aapl_later_p0001_b0001"
        },
    )
    assert validation.company_count == 2
    assert validation.document_count == 4
    assert validation.development_document_count == 2
    assert validation.held_out_document_count == 2
    assert validation.relation_chronology_verified is True

    with pytest.raises(TemporalCorpusIntegrityError, match="not canonical"):
        parse_temporal_corpus_bytes(payload + b"\n")


def test_temporal_corpus_rejects_company_split_leakage() -> None:
    corpus = _fixture_corpus()
    leaked_document = corpus.documents[1].model_copy(
        update={"split": "held_out"}
    )

    with pytest.raises(ValidationError, match="CorporateEvent crosses corpus splits"):
        TemporalCorpusManifest.model_validate(
            corpus.model_copy(
                update={
                    "documents": (
                        corpus.documents[0],
                        leaked_document,
                        *corpus.documents[2:],
                    )
                }
            ).model_dump(mode="json")
        )


def test_temporal_corpus_rejects_relation_self_loop() -> None:
    corpus = _fixture_corpus()
    relation_payload = corpus.relations[0].model_dump(mode="json")
    relation_payload["target_document_id"] = relation_payload[
        "source_document_id"
    ]

    with pytest.raises(ValidationError, match="self-loop"):
        DocumentRelation.model_validate(relation_payload)


def test_temporal_corpus_rejects_non_progress_relation() -> None:
    corpus = _fixture_corpus()
    relation = corpus.relations[0].model_copy(
        update={"relation_type": "CORRECTS"}
    )

    with pytest.raises(
        ValidationError,
        match="only supports PROGRESSES",
    ):
        TemporalCorpusManifest.model_validate(
            corpus.model_copy(
                update={"relations": (relation,)}
            ).model_dump(mode="json")
        )


def test_temporal_corpus_rejects_non_reciprocal_event_document_reference() -> None:
    corpus = _fixture_corpus()
    extra_event = corpus.events[0].model_copy(
        update={"event_id": "event_aapl_secondary_repurchase"}
    )

    with pytest.raises(
        ValidationError,
        match="references are not reciprocal",
    ):
        TemporalCorpusManifest.model_validate(
            corpus.model_copy(
                update={
                    "events": (*corpus.events, extra_event),
                    "event_count": corpus.event_count + 1,
                }
            ).model_dump(mode="json")
        )


def test_temporal_corpus_manifest_validation_rejects_non_chronological_progress(
    tmp_path: Path,
) -> None:
    catalog = _write_manifest_catalog(tmp_path)
    corpus = _fixture_corpus()
    relation = corpus.relations[0].model_copy(
        update={
            "source_document_id": "document_aapl_earlier",
            "target_document_id": "document_aapl_later",
        }
    )
    drifted = corpus.model_copy(update={"relations": (relation,)})

    with pytest.raises(
        TemporalCorpusIntegrityError,
        match="not chronological",
    ):
        validate_temporal_corpus_manifests(
            drifted,
            catalog=catalog,
            relation_evidence_block_ids={
                "block_document_aapl_later_p0001_b0001"
            },
        )


def test_temporal_corpus_manifest_validation_rejects_evidence_from_wrong_source(
    tmp_path: Path,
) -> None:
    catalog = _write_manifest_catalog(tmp_path)
    corpus = _fixture_corpus()
    relation = corpus.relations[0].model_copy(
        update={
            "evidence_block_id": (
                "block_document_nvda_later_p0001_b0001"
            )
        }
    )
    drifted = corpus.model_copy(update={"relations": (relation,)})

    with pytest.raises(
        TemporalCorpusIntegrityError,
        match="does not belong to its source document",
    ):
        validate_temporal_corpus_manifests(
            drifted,
            catalog=catalog,
            relation_evidence_block_ids={
                "block_document_nvda_later_p0001_b0001"
            },
        )


def test_temporal_batch_report_is_canonical_and_cross_verified() -> None:
    corpus = _fixture_corpus()
    report = _fixture_batch_report(corpus)
    payload = canonical_temporal_batch_report_bytes(report)

    assert parse_temporal_batch_report_bytes(payload) == report
    validate_temporal_batch_report(report, corpus=corpus)

    with pytest.raises(TemporalCorpusIntegrityError, match="not canonical"):
        parse_temporal_batch_report_bytes(payload + b"\n")

    drifted = report.model_copy(update={"corpus_fingerprint": "f" * 64})
    with pytest.raises(
        TemporalCorpusIntegrityError,
        match="conflicts with corpus identity",
    ):
        validate_temporal_batch_report(drifted, corpus=corpus)


def test_temporal_corpus_catalog_rejects_unsafe_and_missing(
    tmp_path: Path,
) -> None:
    catalog = TemporalCorpusCatalog(tmp_path)

    with pytest.raises(TemporalCorpusError, match="safe JSON filename"):
        catalog.load_corpus("../corpus.json")
    with pytest.raises(TemporalCorpusError, match="does not exist"):
        catalog.load_corpus("missing.json")


def _fixture_corpus() -> TemporalCorpusManifest:
    apple_event = CorporateEvent(
        event_id="event_aapl_repurchase",
        company_code="AAPL",
        event_type="share_repurchase",
        event_date=date(2024, 1, 1),
        market_effective_trade_date=date(2024, 1, 2),
        status="IN_PROGRESS",
        split="development",
        title="Apple share repurchase filing progression",
        document_ids=("document_aapl_earlier", "document_aapl_later"),
    )
    nvidia_event = CorporateEvent(
        event_id="event_nvda_repurchase",
        company_code="NVDA",
        event_type="share_repurchase",
        event_date=date(2024, 1, 1),
        market_effective_trade_date=date(2024, 1, 2),
        status="IN_PROGRESS",
        split="held_out",
        title="NVIDIA share repurchase filing progression",
        document_ids=("document_nvda_earlier", "document_nvda_later"),
    )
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
                event_ids=(apple_event.event_id,),
            ),
            CorpusDocument(
                manifest_file_name="aapl-later.json",
                document_id="document_aapl_later",
                company_code="AAPL",
                split="development",
                event_ids=(apple_event.event_id,),
            ),
            CorpusDocument(
                manifest_file_name="nvda-earlier.json",
                document_id="document_nvda_earlier",
                company_code="NVDA",
                split="held_out",
                event_ids=(nvidia_event.event_id,),
            ),
            CorpusDocument(
                manifest_file_name="nvda-later.json",
                document_id="document_nvda_later",
                company_code="NVDA",
                split="held_out",
                event_ids=(nvidia_event.event_id,),
            ),
        ),
        events=(apple_event, nvidia_event),
        relations=(
            DocumentRelation(
                relation_id="relation_aapl_progress",
                event_id=apple_event.event_id,
                source_document_id="document_aapl_later",
                target_document_id="document_aapl_earlier",
                relation_type="PROGRESSES",
                effective_at=datetime(2025, 1, 1, tzinfo=UTC),
                evidence_block_id="block_document_aapl_later_p0001_b0001",
                rationale="Later filing reports a newer state of the same program.",
            ),
        ),
        company_count=2,
        document_count=4,
        event_count=2,
        relation_count=1,
        adversarial_split_available=False,
        production_model_selection_eligible=False,
        limitations=("Synthetic temporal unit-test corpus.",),
    )


def _fixture_batch_report(
    corpus: TemporalCorpusManifest,
) -> TemporalCorpusBatchReport:
    dates = {
        "document_aapl_earlier": date(2024, 1, 1),
        "document_aapl_later": date(2025, 1, 1),
        "document_nvda_earlier": date(2024, 1, 1),
        "document_nvda_later": date(2025, 1, 1),
    }
    return TemporalCorpusBatchReport(
        schema_version="1.0",
        report_id="temporal_fixture_batch",
        report_version="temporal_fixture_batch_v1",
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        verified_on=corpus.frozen_on,
        parser_config_version="pymupdf-v1",
        parser_fingerprint="a" * 64,
        chunk_config_version="parent-child-filings-v2",
        chunk_config_fingerprint="b" * 64,
        documents=tuple(
            TemporalBatchDocumentResult(
                manifest_file_name=document.manifest_file_name,
                document_id=document.document_id,
                company_code=document.company_code,
                split=document.split,
                published_date=dates[document.document_id],
                source_artifact_status="ALREADY_PRESENT",
                parse_artifact_status="ALREADY_PRESENT",
                parse_status="PARSED",
                chunk_artifact_status="ALREADY_PRESENT",
                source_hash="c" * 64,
                source_size_bytes=10,
                document_ir_hash="d" * 64,
                parser_fingerprint="a" * 64,
                page_count=1,
                text_block_count=1,
                parse_quality=1,
                chunk_set_hash="e" * 64,
                chunk_config_fingerprint="b" * 64,
                parent_count=1,
                child_count=1,
                represented_source_character_ratio=1,
                relation_evidence_block_ids=(
                    (
                        "block_document_aapl_later_p0001_b0001",
                    )
                    if document.document_id == "document_aapl_later"
                    else ()
                ),
            )
            for document in corpus.documents
        ),
        document_count=4,
        source_artifacts_verified=True,
        document_ir_artifacts_verified=True,
        chunk_set_artifacts_verified=True,
        relation_evidence_blocks_verified=True,
        model_selection_status="MODEL_SELECTION_NOT_RUN",
        adversarial_split_status="ADVERSARIAL_SPLIT_DEFERRED",
        limitations=("Synthetic temporal unit-test batch.",),
    )


def _write_manifest_catalog(tmp_path: Path) -> DocumentManifestCatalog:
    directory = tmp_path / "manifests"
    directory.mkdir()
    for file_name, document_id, company_code, published_date in (
        ("aapl-earlier.json", "document_aapl_earlier", "AAPL", "2024-01-01"),
        ("aapl-later.json", "document_aapl_later", "AAPL", "2025-01-01"),
        ("nvda-earlier.json", "document_nvda_earlier", "NVDA", "2024-01-01"),
        ("nvda-later.json", "document_nvda_later", "NVDA", "2025-01-01"),
    ):
        payload = {
            "schema_version": "1.0",
            "manifest_id": file_name.removesuffix(".json").replace("-", "."),
            "verified_at": "2026-08-03",
            "document": {
                "document_id": document_id,
                "company_code": company_code,
                "company_name": company_code,
                "title": f"{company_code} filing",
                "document_type": "10-Q",
                "published_date": published_date,
                "report_period": "fixture",
                "source": {
                    "name": "Fixture",
                    "url": f"https://example.com/{file_name}.pdf",
                    "allowed_host": "example.com",
                    "media_type": "application/pdf",
                    "expected_sha256": "a" * 64,
                    "expected_size_bytes": 10,
                    "file_name": f"{file_name}.pdf",
                },
            },
        }
        (directory / file_name).write_text(
            __import__("json").dumps(payload),
            encoding="utf-8",
        )
    return DocumentManifestCatalog(directory)
