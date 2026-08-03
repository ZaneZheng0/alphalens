import re
from datetime import date
from pathlib import Path

import pytest
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.retrieval import (
    ControlledQueryInput,
    load_controlled_retrieval_config,
    route_controlled_query,
)
from alphalens_core.temporal import (
    TemporalAsOfIntegrityError,
    TemporalAsOfNoDocumentError,
    TemporalAsOfResolution,
    TemporalDocumentDescriptor,
    TemporalRelationEvidenceLocator,
    load_temporal_as_of_config,
    load_temporal_corpus,
    resolve_temporal_as_of,
)
from pydantic import ValidationError


def test_apple_progression_as_of_selects_current_prior_and_verified_path() -> None:
    query = _route(
        "As of 2025-05-02, compare Apple share repurchase progress."
    )
    resolution = resolve_temporal_as_of(
        query=query,
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
        config=_temporal_config(),
        reference_date=date(2026, 8, 3),
    )

    assert resolution.mode == "PROGRESSION_COMPARE"
    assert resolution.effective_as_of == date(2025, 5, 2)
    assert resolution.as_of_source == "EXPLICIT_AS_OF"
    assert resolution.current_document_id == "document_apple_2025_q2_10q"
    assert resolution.prior_document_id == "document_apple_2025_q1_10q"
    assert resolution.retrieval_document_ids == (
        "document_apple_2025_q2_10q",
        "document_apple_2025_q1_10q",
    )
    assert len(resolution.available_document_ids) == 4
    assert resolution.excluded_future_document_ids == (
        "document_apple_2025_q3_10q",
        "document_apple_2025_10k",
    )
    assert len(resolution.progression_edges) == 3
    assert resolution.progression_edges[-1].evidence_page_number == 25
    assert resolution.relation_types_applied == ("PROGRESSES",)
    assert resolution.correction_resolution_applied is False
    assert resolution.supersession_resolution_applied is False
    assert len(resolution.fingerprint) == 64


def test_state_as_of_retrieves_only_current_document() -> None:
    resolution = resolve_temporal_as_of(
        query=_route(
            "As of 2024-08-28, what share repurchase authorization did "
            "NVIDIA disclose?"
        ),
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
        config=_temporal_config(),
        reference_date=date(2026, 8, 3),
    )

    assert resolution.mode == "STATE_AS_OF"
    assert resolution.current_document_id == (
        "document_nvidia_fy2025_q2_10q"
    )
    assert resolution.prior_document_id == (
        "document_nvidia_fy2025_q1_10q"
    )
    assert resolution.retrieval_document_ids == (
        "document_nvidia_fy2025_q2_10q",
    )
    assert len(resolution.progression_edges) == 1


def test_latest_mode_uses_reference_date_and_latest_available_filing() -> None:
    resolution = resolve_temporal_as_of(
        query=_route(
            "What is the latest Apple share repurchase state?"
        ),
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
        config=_temporal_config(),
        reference_date=date(2026, 8, 3),
    )

    assert resolution.mode == "LATEST_STATE"
    assert resolution.as_of_source == "REFERENCE_DATE"
    assert resolution.effective_as_of == date(2026, 8, 3)
    assert resolution.current_document_id == "document_apple_2025_10k"
    assert resolution.retrieval_document_ids == (
        "document_apple_2025_10k",
    )
    assert len(resolution.progression_edges) == 5


def test_document_type_filter_keeps_full_relation_path_without_leakage() -> None:
    resolution = resolve_temporal_as_of(
        query=_route(
            "As of 2025-08-01, compare Apple 10-K share repurchase progress."
        ),
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
        config=_temporal_config(),
        reference_date=date(2026, 8, 3),
    )

    assert resolution.eligible_document_ids == (
        "document_apple_2023_10k",
        "document_apple_2024_10k",
    )
    assert resolution.current_document_id == "document_apple_2024_10k"
    assert resolution.prior_document_id == "document_apple_2023_10k"
    assert len(resolution.progression_edges) == 1
    roles = {
        state.document_id: state.role for state in resolution.document_states
    }
    assert roles["document_apple_2025_q1_10q"] == "FILTERED_OUT"
    assert roles["document_apple_2025_q2_10q"] == "FILTERED_OUT"
    assert roles["document_apple_2025_q3_10q"] == "FILTERED_OUT"
    assert roles["document_apple_2025_10k"] == "FUTURE"


def test_cutoff_before_first_filing_has_no_eligible_document() -> None:
    with pytest.raises(TemporalAsOfNoDocumentError):
        resolve_temporal_as_of(
            query=_route(
                "As of 2020-01-01, what did Apple disclose?"
            ),
            corpus=_corpus(),
            documents=_documents(),
            relation_evidence=_relation_evidence(),
            config=_temporal_config(),
            reference_date=date(2026, 8, 3),
        )


def test_missing_relation_evidence_fails_closed() -> None:
    evidence = _relation_evidence()
    evidence.pop("block_document_apple_2025_q2_10q_p0025_b0023")

    with pytest.raises(TemporalAsOfIntegrityError):
        resolve_temporal_as_of(
            query=_route(
                "As of 2025-05-02, compare Apple share repurchase progress."
            ),
            corpus=_corpus(),
            documents=_documents(),
            relation_evidence=evidence,
            config=_temporal_config(),
            reference_date=date(2026, 8, 3),
        )


def test_temporal_config_has_canonical_stable_identity() -> None:
    config = _temporal_config()

    assert config.fingerprint == (
        "270a792b8865c6206e7aec820c69415a0736f5d24c71eb111d5646f437098b9a"
    )
    assert config.boundaries.correction_items_available is False
    assert config.resolution.supported_relation_types == ("PROGRESSES",)


def test_resolution_schema_rejects_scope_timeline_or_path_drift() -> None:
    resolution = resolve_temporal_as_of(
        query=_route(
            "As of 2025-05-02, compare Apple share repurchase progress."
        ),
        corpus=_corpus(),
        documents=_documents(),
        relation_evidence=_relation_evidence(),
        config=_temporal_config(),
        reference_date=date(2026, 8, 3),
    )
    payload = resolution.model_dump(mode="python")

    with pytest.raises(ValidationError):
        TemporalAsOfResolution.model_validate(
            {
                **payload,
                "retrieval_document_ids": (
                    "document_apple_2025_q2_10q",
                ),
            }
        )

    with pytest.raises(ValidationError):
        TemporalAsOfResolution.model_validate(
            {
                **payload,
                "progression_edges": payload["progression_edges"][:-1],
            }
        )

    drifted_states = list(payload["document_states"])
    drifted_states[0] = {
        **drifted_states[0],
        "availability": "NOT_YET_AVAILABLE",
    }
    with pytest.raises(ValidationError):
        TemporalAsOfResolution.model_validate(
            {
                **payload,
                "document_states": drifted_states,
            }
        )

    with pytest.raises(ValidationError):
        TemporalAsOfResolution.model_validate(
            {
                **payload,
                "document_states": tuple(reversed(payload["document_states"])),
            }
        )


def _route(raw_query: str):
    return route_controlled_query(
        ControlledQueryInput(
            raw_query=raw_query,
            reference_date=date(2026, 8, 3),
        ),
        config=load_controlled_retrieval_config(
            _root()
            / "configs"
            / "retrieval"
            / "controlled-online-retrieval-v1.json"
        ),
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
