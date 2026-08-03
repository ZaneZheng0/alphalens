"""Generate or validate the frozen M13 Temporal / As-Of acceptance artifacts."""

import argparse
import json
from datetime import date
from pathlib import Path

from alphalens_api.retrieval.online_corpus import ArtifactOnlineCorpusProvider
from alphalens_core.chunks import LocalChunkSetStore
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_core.temporal import (
    load_temporal_as_of_config,
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    TemporalAsOfEvalCase,
    TemporalAsOfEvalDataset,
    TemporalEvalExpectedOutcome,
    TemporalEvalRequest,
    build_temporal_as_of_report,
    canonical_temporal_as_of_dataset_bytes,
    canonical_temporal_as_of_report_bytes,
    evaluate_temporal_as_of_dataset,
    load_temporal_as_of_dataset,
    load_temporal_as_of_report,
    validate_temporal_as_of_report,
)

REFERENCE_DATE = date(2026, 8, 3)
EXPECTED_CORPUS_FINGERPRINT = (
    "2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4"
)
EXPECTED_BATCH_FINGERPRINT = (
    "bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f"
)
EXPECTED_CONTROLLED_CONFIG_FINGERPRINT = (
    "3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4"
)
EXPECTED_TEMPORAL_CONFIG_FINGERPRINT = (
    "270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a"
)
EXPECTED_DATASET_FINGERPRINT = (
    "a5987e8095edcd07fba28c3f68aac1d6db5ed80e5891d0b23a3a1064f1df88ef"
)
EXPECTED_REPORT_FINGERPRINT = (
    "92031f4fd0b3ebbd0cc8f6a8a2701475bb387394fbf457e402e04cb29a64bce1"
)
EXPECTED_RUN_ID = (
    "9918f2694c18ac36e48244f95d4050403b955811ba6bfa1f41c755145473b7f6"
)


def main() -> None:
    arguments = _parse_arguments()
    root = Path(__file__).resolve().parents[1]
    controlled = load_controlled_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    temporal = load_temporal_as_of_config(
        root
        / "configs"
        / "temporal"
        / "temporal-as-of-resolution-v1.json"
    )
    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    batch = load_temporal_batch_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "temporal-repurchase-foundation-v1.batch.json"
    )
    validate_temporal_batch_report(batch, corpus=corpus)
    _validate_frozen_upstream(
        controlled_fingerprint=controlled.fingerprint,
        temporal_fingerprint=temporal.fingerprint,
        corpus_fingerprint=corpus.fingerprint,
        batch_fingerprint=batch.fingerprint,
    )

    snapshot = ArtifactOnlineCorpusProvider(
        config=controlled,
        corpus_path=(
            root
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
        batch_report_path=(
            root
            / "data"
            / "corpora"
            / "reports"
            / "temporal-repurchase-foundation-v1.batch.json"
        ),
        manifest_catalog=DocumentManifestCatalog(root / "data" / "manifests"),
        chunk_set_store=LocalChunkSetStore(root / "data" / "raw"),
    ).load()
    dataset_path = (
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-as-of-resolution-foundation-v1.json"
    )
    report_path = (
        root
        / "data"
        / "eval"
        / "runs"
        / "temporal-as-of-resolution-foundation-v1.json"
    )
    if arguments.write:
        dataset = _build_dataset(
            corpus=corpus,
            controlled_fingerprint=controlled.fingerprint,
            temporal_fingerprint=temporal.fingerprint,
        )
        cases = evaluate_temporal_as_of_dataset(
            dataset,
            controlled_config=controlled,
            temporal_config=temporal,
            corpus=corpus,
            documents=snapshot.temporal_documents,
            relation_evidence=snapshot.relation_evidence,
        )
        report = build_temporal_as_of_report(
            dataset=dataset,
            cases=cases,
            executed_on=REFERENCE_DATE,
        )
        dataset_path.write_bytes(canonical_temporal_as_of_dataset_bytes(dataset))
        report_path.write_bytes(canonical_temporal_as_of_report_bytes(report))
    else:
        dataset = load_temporal_as_of_dataset(dataset_path)
        report = load_temporal_as_of_report(report_path)
        cases = evaluate_temporal_as_of_dataset(
            dataset,
            controlled_config=controlled,
            temporal_config=temporal,
            corpus=corpus,
            documents=snapshot.temporal_documents,
            relation_evidence=snapshot.relation_evidence,
        )
        validate_temporal_as_of_report(
            report,
            dataset=dataset,
            controlled_config=controlled,
            temporal_config=temporal,
            cases=cases,
        )
        _validate_frozen_eval_identities(
            dataset_fingerprint=dataset.fingerprint,
            report_fingerprint=report.fingerprint,
            run_id=report.run_id,
        )

    print(
        json.dumps(
            {
                "status": "M13_TEMPORAL_AS_OF_VALID",
                "write_mode": arguments.write,
                "corpus_fingerprint": corpus.fingerprint,
                "batch_fingerprint": batch.fingerprint,
                "controlled_config_fingerprint": controlled.fingerprint,
                "temporal_config_fingerprint": temporal.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "case_count": report.aggregate.case_count,
                "development_case_count": (
                    report.aggregate.development_case_count
                ),
                "held_out_case_count": report.aggregate.held_out_case_count,
                "resolved_case_count": report.aggregate.resolved_case_count,
                "no_document_case_count": (
                    report.aggregate.no_document_case_count
                ),
                "current_document_accuracy": (
                    report.aggregate.current_document_accuracy
                ),
                "prior_document_accuracy": (
                    report.aggregate.prior_document_accuracy
                ),
                "eligible_scope_accuracy": (
                    report.aggregate.eligible_scope_accuracy
                ),
                "retrieval_scope_accuracy": (
                    report.aggregate.retrieval_scope_accuracy
                ),
                "progression_path_accuracy": (
                    report.aggregate.progression_path_accuracy
                ),
                "relation_evidence_coverage": (
                    report.aggregate.relation_evidence_coverage
                ),
                "future_leakage_rate": (
                    report.aggregate.future_leakage_rate
                ),
                "no_document_handling_accuracy": (
                    report.aggregate.no_document_handling_accuracy
                ),
                "correction_resolution_enabled": False,
                "supersession_resolution_enabled": False,
                "answer_generation_enabled": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _build_dataset(
    *,
    corpus,
    controlled_fingerprint: str,
    temporal_fingerprint: str,
) -> TemporalAsOfEvalDataset:
    apple_relations = tuple(
        relation
        for relation in corpus.relations
        if relation.event_id == "event_aapl_share_repurchase_progression"
    )
    nvidia_relations = tuple(
        relation
        for relation in corpus.relations
        if relation.event_id == "event_nvda_share_repurchase_progression"
    )
    apple_documents = tuple(
        document.document_id
        for document in corpus.documents
        if document.company_code == "AAPL"
    )
    nvidia_documents = tuple(
        document.document_id
        for document in corpus.documents
        if document.company_code == "NVDA"
    )
    cases = (
        _case(
            "aapl_before_first_filing",
            "development",
            "As of 2023-11-02, what share repurchase state did Apple disclose?",
            "AAPL",
            date(2023, 11, 2),
            status="NO_DOCUMENT",
            tags=("state", "no_document", "future_leakage"),
        ),
        _case(
            "aapl_first_filing_state",
            "development",
            "As of 2023-11-03, what share repurchase state did Apple disclose?",
            "AAPL",
            date(2023, 11, 3),
            current="document_apple_2023_10k",
            eligible=("document_apple_2023_10k",),
            retrieval=("document_apple_2023_10k",),
            future=apple_documents[1:],
            tags=("state", "first_available"),
        ),
        _case(
            "aapl_2024_annual_state",
            "development",
            "As of 2024-11-01, what share repurchase authorization did Apple disclose?",
            "AAPL",
            date(2024, 11, 1),
            current="document_apple_2024_10k",
            prior="document_apple_2023_10k",
            eligible=apple_documents[:2],
            retrieval=("document_apple_2024_10k",),
            future=apple_documents[2:],
            relations=_relation_ids(apple_relations[:1]),
            evidence=_evidence_ids(apple_relations[:1]),
            tags=("state", "annual", "evidence_path"),
        ),
        _case(
            "aapl_2025_q1_compare",
            "development",
            "As of 2025-01-31, compare Apple share repurchase progress.",
            "AAPL",
            date(2025, 1, 31),
            mode="PROGRESSION_COMPARE",
            current="document_apple_2025_q1_10q",
            prior="document_apple_2024_10k",
            eligible=apple_documents[:3],
            retrieval=(
                "document_apple_2025_q1_10q",
                "document_apple_2024_10k",
            ),
            future=apple_documents[3:],
            relations=_relation_ids(apple_relations[:2]),
            evidence=_evidence_ids(apple_relations[:2]),
            tags=("comparison", "current_prior", "evidence_path"),
        ),
        _case(
            "aapl_2025_q2_compare",
            "development",
            "As of 2025-05-02, compare Apple share repurchase progress.",
            "AAPL",
            date(2025, 5, 2),
            mode="PROGRESSION_COMPARE",
            current="document_apple_2025_q2_10q",
            prior="document_apple_2025_q1_10q",
            eligible=apple_documents[:4],
            retrieval=(
                "document_apple_2025_q2_10q",
                "document_apple_2025_q1_10q",
            ),
            future=apple_documents[4:],
            relations=_relation_ids(apple_relations[:3]),
            evidence=_evidence_ids(apple_relations[:3]),
            tags=("comparison", "current_prior", "future_leakage"),
        ),
        _case(
            "aapl_2025_q3_state",
            "development",
            "As of 2025-08-01, what is Apple's share repurchase state?",
            "AAPL",
            date(2025, 8, 1),
            current="document_apple_2025_q3_10q",
            prior="document_apple_2025_q2_10q",
            eligible=apple_documents[:5],
            retrieval=("document_apple_2025_q3_10q",),
            future=apple_documents[5:],
            relations=_relation_ids(apple_relations[:4]),
            evidence=_evidence_ids(apple_relations[:4]),
            tags=("state", "future_leakage"),
        ),
        _case(
            "aapl_10k_filter_compare",
            "development",
            "As of 2025-08-01, compare Apple's 10-K share repurchase progress.",
            "AAPL",
            date(2025, 8, 1),
            mode="PROGRESSION_COMPARE",
            document_types=("10-K",),
            current="document_apple_2024_10k",
            prior="document_apple_2023_10k",
            eligible=apple_documents[:2],
            retrieval=(
                "document_apple_2024_10k",
                "document_apple_2023_10k",
            ),
            future=("document_apple_2025_10k",),
            relations=_relation_ids(apple_relations[:1]),
            evidence=_evidence_ids(apple_relations[:1]),
            tags=("comparison", "document_type_filter", "filtered_out"),
        ),
        _case(
            "aapl_published_to_compare",
            "development",
            "Compare Apple's share repurchase progress through the selected cutoff.",
            "AAPL",
            date(2025, 5, 2),
            mode="PROGRESSION_COMPARE",
            source="PUBLISHED_TO",
            published_to=date(2025, 5, 2),
            current="document_apple_2025_q2_10q",
            prior="document_apple_2025_q1_10q",
            eligible=apple_documents[:4],
            retrieval=(
                "document_apple_2025_q2_10q",
                "document_apple_2025_q1_10q",
            ),
            future=apple_documents[4:],
            relations=_relation_ids(apple_relations[:3]),
            evidence=_evidence_ids(apple_relations[:3]),
            tags=("comparison", "published_to", "cutoff_source"),
        ),
        _case(
            "aapl_latest_reference",
            "development",
            "What is the latest Apple share repurchase state?",
            "AAPL",
            REFERENCE_DATE,
            mode="LATEST_STATE",
            source="REFERENCE_DATE",
            current="document_apple_2025_10k",
            prior="document_apple_2025_q3_10q",
            eligible=apple_documents,
            retrieval=("document_apple_2025_10k",),
            future=(),
            relations=_relation_ids(apple_relations),
            evidence=_evidence_ids(apple_relations),
            tags=("latest", "reference_date", "full_path"),
        ),
        _case(
            "nvda_before_first_filing",
            "held_out",
            "As of 2024-05-28, what share repurchase state did NVIDIA disclose?",
            "NVDA",
            date(2024, 5, 28),
            status="NO_DOCUMENT",
            tags=("state", "no_document", "held_out"),
        ),
        _case(
            "nvda_2025_q1_state",
            "held_out",
            "截至 2024-05-29, 英伟达披露的股票回购状态是什么?",
            "NVDA",
            date(2024, 5, 29),
            current="document_nvidia_fy2025_q1_10q",
            eligible=nvidia_documents[:1],
            retrieval=("document_nvidia_fy2025_q1_10q",),
            future=nvidia_documents[1:],
            tags=("state", "zh-CN", "held_out"),
        ),
        _case(
            "nvda_2025_q2_compare",
            "held_out",
            "As of 2024-08-28, compare NVIDIA share repurchase progress.",
            "NVDA",
            date(2024, 8, 28),
            mode="PROGRESSION_COMPARE",
            current="document_nvidia_fy2025_q2_10q",
            prior="document_nvidia_fy2025_q1_10q",
            eligible=nvidia_documents[:2],
            retrieval=(
                "document_nvidia_fy2025_q2_10q",
                "document_nvidia_fy2025_q1_10q",
            ),
            future=nvidia_documents[2:],
            relations=_relation_ids(nvidia_relations[:1]),
            evidence=_evidence_ids(nvidia_relations[:1]),
            tags=("comparison", "current_prior", "held_out"),
        ),
        _case(
            "nvda_2025_q3_compare",
            "held_out",
            "As of 2024-11-20, compare NVIDIA share repurchase progress.",
            "NVDA",
            date(2024, 11, 20),
            mode="PROGRESSION_COMPARE",
            current="document_nvidia_fy2025_q3_10q",
            prior="document_nvidia_fy2025_q2_10q",
            eligible=nvidia_documents[:3],
            retrieval=(
                "document_nvidia_fy2025_q3_10q",
                "document_nvidia_fy2025_q2_10q",
            ),
            future=nvidia_documents[3:],
            relations=_relation_ids(nvidia_relations[:2]),
            evidence=_evidence_ids(nvidia_relations[:2]),
            tags=("comparison", "future_leakage", "held_out"),
        ),
        _case(
            "nvda_latest_reference",
            "held_out",
            "What is the latest NVIDIA share repurchase state?",
            "NVDA",
            REFERENCE_DATE,
            mode="LATEST_STATE",
            source="REFERENCE_DATE",
            current="document_nvidia_fy2025_10k",
            prior="document_nvidia_fy2025_q3_10q",
            eligible=nvidia_documents,
            retrieval=("document_nvidia_fy2025_10k",),
            future=(),
            relations=_relation_ids(nvidia_relations),
            evidence=_evidence_ids(nvidia_relations),
            tags=("latest", "reference_date", "held_out"),
        ),
    )
    return TemporalAsOfEvalDataset(
        schema_version="1.0",
        dataset_id="temporal_as_of_resolution_foundation",
        dataset_version="temporal_as_of_resolution_foundation_v1",
        frozen_on=REFERENCE_DATE,
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        controlled_config_version="controlled-online-retrieval-v1",
        controlled_config_fingerprint=controlled_fingerprint,
        temporal_config_version="temporal-as-of-resolution-v1",
        temporal_config_fingerprint=temporal_fingerprint,
        cases=cases,
        company_count=2,
        adversarial_split_available=False,
        production_approved=False,
        generalization_claimable=False,
        limitations=(
            "The Dataset is a deterministic acceptance set over the frozen "
            "two-company M7 corpus, not a statistical quality benchmark.",
            "Apple Cases are development and NVIDIA Cases retain the existing "
            "company-held-out boundary; there is no third-company final test.",
            "Expected outputs cover only source-backed PROGRESSES chronology, "
            "not correction, supersession, cancellation, or conflict semantics.",
        ),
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
    document_types: tuple[str, ...] = (),
    published_to: date | None = None,
    current: str | None = None,
    prior: str | None = None,
    eligible: tuple[str, ...] = (),
    retrieval: tuple[str, ...] = (),
    future: tuple[str, ...] = (),
    relations: tuple[str, ...] = (),
    evidence: tuple[str, ...] = (),
    tags: tuple[str, ...],
) -> TemporalAsOfEvalCase:
    return TemporalAsOfEvalCase.model_validate(
        {
            "case_id": case_id,
            "split": split,
            "request": TemporalEvalRequest(
                raw_query=query,
                explicit_company_code=company,
                document_types=document_types,
                published_to=published_to,
                reference_date=REFERENCE_DATE,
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
            "tags": tags,
            "annotation_rationale": (
                "Frozen deterministic expectation for M13 As-Of resolution."
            ),
        }
    )


def _relation_ids(relations) -> tuple[str, ...]:
    return tuple(relation.relation_id for relation in relations)


def _evidence_ids(relations) -> tuple[str, ...]:
    return tuple(relation.evidence_block_id for relation in relations)


def _validate_frozen_upstream(
    *,
    controlled_fingerprint: str,
    temporal_fingerprint: str,
    corpus_fingerprint: str,
    batch_fingerprint: str,
) -> None:
    if (
        controlled_fingerprint != EXPECTED_CONTROLLED_CONFIG_FINGERPRINT
        or temporal_fingerprint != EXPECTED_TEMPORAL_CONFIG_FINGERPRINT
        or corpus_fingerprint != EXPECTED_CORPUS_FINGERPRINT
        or batch_fingerprint != EXPECTED_BATCH_FINGERPRINT
    ):
        raise ValueError("M13 upstream identity changed without a new version.")


def _validate_frozen_eval_identities(
    *,
    dataset_fingerprint: str,
    report_fingerprint: str,
    run_id: str,
) -> None:
    if (
        dataset_fingerprint != EXPECTED_DATASET_FINGERPRINT
        or report_fingerprint != EXPECTED_REPORT_FINGERPRINT
        or run_id != EXPECTED_RUN_ID
    ):
        raise ValueError("M13 Eval identity changed without a new freeze.")


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the canonical M13 Dataset and Report before freezing IDs.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
