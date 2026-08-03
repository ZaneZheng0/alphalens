import re
from datetime import date
from pathlib import Path

import pytest
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_core.temporal import (
    TemporalDocumentDescriptor,
    TemporalRelationEvidenceLocator,
    load_temporal_as_of_config,
    load_temporal_corpus,
)
from alphalens_eval import (
    TemporalAsOfEvalCase,
    TemporalAsOfEvalDataset,
    TemporalAsOfEvalIntegrityError,
    TemporalEvalExpectedOutcome,
    TemporalEvalRequest,
    build_temporal_as_of_report,
    canonical_temporal_as_of_dataset_bytes,
    canonical_temporal_as_of_report_bytes,
    evaluate_temporal_as_of_dataset,
    load_temporal_as_of_dataset,
    load_temporal_as_of_report,
    parse_temporal_as_of_dataset_bytes,
    parse_temporal_as_of_report_bytes,
    validate_temporal_as_of_report,
)


def test_temporal_as_of_dataset_evaluates_current_prior_path_and_no_document() -> None:
    dataset = _dataset()
    controlled = _controlled_config()
    temporal = _temporal_config()

    cases = evaluate_temporal_as_of_dataset(
        dataset,
        controlled_config=controlled,
        temporal_config=temporal,
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
    )
    report = build_temporal_as_of_report(
        dataset=dataset,
        cases=cases,
        executed_on=date(2026, 8, 3),
    )

    assert all(case.passed for case in cases)
    assert report.aggregate.case_count == 8
    assert report.aggregate.resolved_case_count == 6
    assert report.aggregate.no_document_case_count == 2
    assert report.aggregate.current_document_accuracy == 1
    assert report.aggregate.prior_document_accuracy == 1
    assert report.aggregate.retrieval_scope_accuracy == 1
    assert report.aggregate.progression_path_accuracy == 1
    assert report.aggregate.relation_evidence_coverage == 1
    assert report.aggregate.future_leakage_rate == 0
    validate_temporal_as_of_report(
        report,
        dataset=dataset,
        controlled_config=controlled,
        temporal_config=temporal,
        cases=cases,
    )


def test_temporal_as_of_dataset_and_report_have_canonical_identities() -> None:
    dataset = _dataset()
    cases = evaluate_temporal_as_of_dataset(
        dataset,
        controlled_config=_controlled_config(),
        temporal_config=_temporal_config(),
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
    )
    report = build_temporal_as_of_report(
        dataset=dataset,
        cases=cases,
        executed_on=date(2026, 8, 3),
    )

    assert (
        parse_temporal_as_of_dataset_bytes(
            canonical_temporal_as_of_dataset_bytes(dataset)
        )
        == dataset
    )
    assert (
        parse_temporal_as_of_report_bytes(
            canonical_temporal_as_of_report_bytes(report)
        )
        == report
    )
    assert len(dataset.fingerprint) == 64
    assert len(report.fingerprint) == 64
    assert len(report.run_id) == 64

    with pytest.raises(TemporalAsOfEvalIntegrityError):
        parse_temporal_as_of_report_bytes(
            canonical_temporal_as_of_report_bytes(report) + b" "
        )


def test_temporal_as_of_report_rejects_config_or_result_drift() -> None:
    dataset = _dataset()
    controlled = _controlled_config()
    temporal = _temporal_config()
    cases = evaluate_temporal_as_of_dataset(
        dataset,
        controlled_config=controlled,
        temporal_config=temporal,
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
    )
    report = build_temporal_as_of_report(
        dataset=dataset,
        cases=cases,
        executed_on=date(2026, 8, 3),
    )
    drifted_temporal = temporal.model_copy(
        update={
            "query_policy": temporal.query_policy.model_copy(
                update={
                    "comparison_terms": (
                        *temporal.query_policy.comparison_terms,
                        "delta",
                    )
                }
            )
        }
    )

    with pytest.raises(TemporalAsOfEvalIntegrityError):
        validate_temporal_as_of_report(
            report,
            dataset=dataset,
            controlled_config=controlled,
            temporal_config=drifted_temporal,
            cases=cases,
        )

    with pytest.raises(TemporalAsOfEvalIntegrityError):
        validate_temporal_as_of_report(
            report,
            dataset=dataset,
            controlled_config=controlled,
            temporal_config=temporal,
            cases=cases[:-1],
        )


def test_committed_temporal_as_of_artifacts_are_canonical_and_frozen() -> None:
    dataset = load_temporal_as_of_dataset(
        _root()
        / "data"
        / "eval"
        / "gold"
        / "temporal-as-of-resolution-foundation-v1.json"
    )
    report = load_temporal_as_of_report(
        _root()
        / "data"
        / "eval"
        / "runs"
        / "temporal-as-of-resolution-foundation-v1.json"
    )

    assert dataset.fingerprint == (
        "a5987e8095edcd07fba28c3f68aac1d6db5ed80e5891d0b23a3a1064f1df88ef"
    )
    assert report.fingerprint == (
        "92031f4fd0b3ebbd0cc8f6a8a2701475bb387394fbf457e402e04cb29a64bce1"
    )
    assert report.run_id == (
        "9918f2694c18ac36e48244f95d4050403b955811ba6bfa1f41c755145473b7f6"
    )
    assert report.dataset_fingerprint == dataset.fingerprint
    assert report.aggregate.case_count == 14
    assert report.aggregate.passed_case_count == 14
    assert report.aggregate.future_leakage_rate == 0
    assert report.production_approved is False
    assert report.generalization_claimable is False


def _dataset() -> TemporalAsOfEvalDataset:
    corpus = _corpus()
    controlled = _controlled_config()
    temporal = _temporal_config()
    cases = (
        _case(
            "aapl_before_first",
            "development",
            "As of 2023-11-02, what share repurchase state did Apple disclose?",
            "AAPL",
            date(2023, 11, 2),
            status="NO_DOCUMENT",
        ),
        _case(
            "aapl_2024_state",
            "development",
            "As of 2024-11-01, what share repurchase authorization did Apple disclose?",
            "AAPL",
            date(2024, 11, 1),
            current="document_apple_2024_10k",
            prior="document_apple_2023_10k",
            eligible=(
                "document_apple_2023_10k",
                "document_apple_2024_10k",
            ),
            retrieval=("document_apple_2024_10k",),
            future=(
                "document_apple_2025_q1_10q",
                "document_apple_2025_q2_10q",
                "document_apple_2025_q3_10q",
                "document_apple_2025_10k",
            ),
            relations=("relation_aapl_2024_10k_progresses_2023_10k",),
            evidence=("block_document_apple_2024_10k_p0022_b0027",),
        ),
        _case(
            "aapl_q2_compare",
            "development",
            "As of 2025-05-02, compare Apple share repurchase progress.",
            "AAPL",
            date(2025, 5, 2),
            mode="PROGRESSION_COMPARE",
            current="document_apple_2025_q2_10q",
            prior="document_apple_2025_q1_10q",
            eligible=(
                "document_apple_2023_10k",
                "document_apple_2024_10k",
                "document_apple_2025_q1_10q",
                "document_apple_2025_q2_10q",
            ),
            retrieval=(
                "document_apple_2025_q2_10q",
                "document_apple_2025_q1_10q",
            ),
            future=(
                "document_apple_2025_q3_10q",
                "document_apple_2025_10k",
            ),
            relations=(
                "relation_aapl_2024_10k_progresses_2023_10k",
                "relation_aapl_2025_q1_progresses_2024_10k",
                "relation_aapl_2025_q2_progresses_2025_q1",
            ),
            evidence=(
                "block_document_apple_2024_10k_p0022_b0027",
                "block_document_apple_2025_q1_10q_p0023_b0026",
                "block_document_apple_2025_q2_10q_p0025_b0023",
            ),
        ),
        _case(
            "aapl_latest",
            "development",
            "What is the latest Apple share repurchase state?",
            "AAPL",
            date(2026, 8, 3),
            mode="LATEST_STATE",
            source="REFERENCE_DATE",
            current="document_apple_2025_10k",
            prior="document_apple_2025_q3_10q",
            eligible=tuple(
                document.document_id
                for document in corpus.documents
                if document.company_code == "AAPL"
            ),
            retrieval=("document_apple_2025_10k",),
            future=(),
            relations=tuple(
                relation.relation_id
                for relation in corpus.relations
                if relation.event_id
                == "event_aapl_share_repurchase_progression"
            ),
            evidence=tuple(
                relation.evidence_block_id
                for relation in corpus.relations
                if relation.event_id
                == "event_aapl_share_repurchase_progression"
            ),
        ),
        _case(
            "nvda_before_first",
            "held_out",
            "As of 2024-05-28, what share repurchase state did NVIDIA disclose?",
            "NVDA",
            date(2024, 5, 28),
            status="NO_DOCUMENT",
        ),
        _case(
            "nvda_q1_state",
            "held_out",
            "As of 2024-05-29, what share repurchase state did NVIDIA disclose?",
            "NVDA",
            date(2024, 5, 29),
            current="document_nvidia_fy2025_q1_10q",
            prior=None,
            eligible=("document_nvidia_fy2025_q1_10q",),
            retrieval=("document_nvidia_fy2025_q1_10q",),
            future=(
                "document_nvidia_fy2025_q2_10q",
                "document_nvidia_fy2025_q3_10q",
                "document_nvidia_fy2025_10k",
            ),
            relations=(),
            evidence=(),
        ),
        _case(
            "nvda_q2_compare",
            "held_out",
            "As of 2024-08-28, compare NVIDIA share repurchase progress.",
            "NVDA",
            date(2024, 8, 28),
            mode="PROGRESSION_COMPARE",
            current="document_nvidia_fy2025_q2_10q",
            prior="document_nvidia_fy2025_q1_10q",
            eligible=(
                "document_nvidia_fy2025_q1_10q",
                "document_nvidia_fy2025_q2_10q",
            ),
            retrieval=(
                "document_nvidia_fy2025_q2_10q",
                "document_nvidia_fy2025_q1_10q",
            ),
            future=(
                "document_nvidia_fy2025_q3_10q",
                "document_nvidia_fy2025_10k",
            ),
            relations=("relation_nvda_2025_q2_progresses_2025_q1",),
            evidence=("block_document_nvidia_fy2025_q2_10q_p0020_b0009",),
        ),
        _case(
            "nvda_latest",
            "held_out",
            "What is the latest NVIDIA share repurchase state?",
            "NVDA",
            date(2026, 8, 3),
            mode="LATEST_STATE",
            source="REFERENCE_DATE",
            current="document_nvidia_fy2025_10k",
            prior="document_nvidia_fy2025_q3_10q",
            eligible=tuple(
                document.document_id
                for document in corpus.documents
                if document.company_code == "NVDA"
            ),
            retrieval=("document_nvidia_fy2025_10k",),
            future=(),
            relations=tuple(
                relation.relation_id
                for relation in corpus.relations
                if relation.event_id
                == "event_nvda_share_repurchase_progression"
            ),
            evidence=tuple(
                relation.evidence_block_id
                for relation in corpus.relations
                if relation.event_id
                == "event_nvda_share_repurchase_progression"
            ),
        ),
    )
    return TemporalAsOfEvalDataset(
        schema_version="1.0",
        dataset_id="temporal_as_of_resolution_foundation",
        dataset_version="temporal_as_of_resolution_foundation_v1",
        frozen_on=date(2026, 8, 3),
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        controlled_config_version=controlled.config_version,
        controlled_config_fingerprint=controlled.fingerprint,
        temporal_config_version=temporal.config_version,
        temporal_config_fingerprint=temporal.fingerprint,
        cases=cases,
        company_count=2,
        adversarial_split_available=False,
        production_approved=False,
        generalization_claimable=False,
        limitations=("Synthetic evaluator contract fixture.",),
    )


def _case(
    case_id: str,
    split: str,
    query: str,
    company: str,
    cutoff: date,
    *,
    status: str = "RESOLVED",
    mode: str = "STATE_AS_OF",
    source: str = "EXPLICIT_AS_OF",
    current: str | None = None,
    prior: str | None = None,
    eligible: tuple[str, ...] = (),
    retrieval: tuple[str, ...] = (),
    future: tuple[str, ...] = (),
    relations: tuple[str, ...] = (),
    evidence: tuple[str, ...] = (),
) -> TemporalAsOfEvalCase:
    return TemporalAsOfEvalCase.model_validate(
        {
            "case_id": case_id,
            "split": split,
            "request": TemporalEvalRequest(
                raw_query=query,
                explicit_company_code=company,
                reference_date=date(2026, 8, 3),
            ),
            "expected": TemporalEvalExpectedOutcome(
                status=status,
                company_code=company,
                route="temporal_rag",
                effective_as_of=cutoff,
                as_of_source=source,
                mode=mode if status == "RESOLVED" else None,
                current_document_id=current,
                prior_document_id=prior,
                eligible_document_ids=eligible,
                retrieval_document_ids=retrieval,
                excluded_future_document_ids=future,
                progression_relation_ids=relations,
                relation_evidence_block_ids=evidence,
            ),
            "tags": ("temporal_as_of",),
            "annotation_rationale": "Synthetic evaluator contract coverage.",
        }
    )


def _controlled_config():
    return load_controlled_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )


def _temporal_config():
    return load_temporal_as_of_config(
        _root()
        / "configs"
        / "temporal"
        / "temporal-as-of-resolution-v1.json"
    )


def _corpus():
    return load_temporal_corpus(
        _root()
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )


def _documents() -> dict[str, TemporalDocumentDescriptor]:
    catalog = DocumentManifestCatalog(_root() / "data" / "manifests")
    return {
        corpus_document.document_id: TemporalDocumentDescriptor(
            document_id=manifest.document.document_id,
            company_code=manifest.document.company_code,
            document_type=manifest.document.document_type,
            report_period=manifest.document.report_period,
            published_date=manifest.document.published_date,
        )
        for corpus_document in _corpus().documents
        for manifest in (
            catalog.load_manifest(corpus_document.manifest_file_name),
        )
    }


def _relation_evidence() -> dict[str, TemporalRelationEvidenceLocator]:
    return {
        relation.evidence_block_id: TemporalRelationEvidenceLocator(
            block_id=relation.evidence_block_id,
            page_number=_page_number(relation.evidence_block_id),
            chunk_ids=(f"chunk_relation_{index:02d}",),
        )
        for index, relation in enumerate(_corpus().relations, start=1)
    }


def _page_number(block_id: str) -> int:
    match = re.search(r"_p(?P<page>[0-9]{4})_", block_id)
    if match is None:
        raise AssertionError(block_id)
    return int(match.group("page"))


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
