from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alphalens_core.temporal import (
    CorrectionCorpus,
    CorrectionItem,
    canonical_correction_corpus_bytes,
    load_correction_corpus,
    resolve_correction_as_of,
)
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[4]
CORPUS_PATH = ROOT / "data" / "corpora" / "transunion-correction-foundation-v1.json"
GOODWILL_FIELD = (
    "financials.goodwill_impairment.three_months_ended_2023_09_30"
)
REVENUE_FIELD = "financials.revenue.three_months_ended_2023_09_30"


def test_correction_corpus_is_canonical_and_source_bound() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)

    assert canonical_correction_corpus_bytes(corpus) == CORPUS_PATH.read_bytes()
    assert corpus.company_code == "TRU"
    assert len(corpus.documents) == 3
    assert len(corpus.correction_items) == 4
    assert corpus.fingerprint == (
        "8bead05da6eeb07024ba4a87f8498fef860745611b0281c12828fcca7dfa0d2e"
    )


def test_before_original_returns_no_document_without_future_leakage() -> None:
    resolution = resolve_correction_as_of(
        load_correction_corpus(CORPUS_PATH),
        as_of=date(2023, 10, 23),
        field_path=GOODWILL_FIELD,
    )

    assert resolution.status == "NO_DOCUMENT"
    assert resolution.effective_value is None
    assert resolution.available_document_ids == ()
    assert len(resolution.excluded_future_document_ids) == 3
    assert resolution.no_silent_merge is True


def test_original_value_remains_effective_before_amendment() -> None:
    resolution = resolve_correction_as_of(
        load_correction_corpus(CORPUS_PATH),
        as_of=date(2023, 12, 31),
        field_path=GOODWILL_FIELD,
    )

    assert resolution.status == "RESOLVED"
    assert resolution.old_value == Decimal("495.0")
    assert resolution.effective_value == Decimal("495.0")
    assert resolution.adjustment == Decimal("0")
    assert resolution.effective_evidence_id == "evidence_tru_original_income_table"
    assert resolution.correction_ids_applied == ()
    assert resolution.excluded_future_document_ids == (
        "document_transunion_2023_q3_10qa_correction",
        "document_transunion_2024_q3_10q_supplement",
    )
    assert resolution.document_states[0].version_status == "APPLICABLE"


def test_field_level_correction_adopts_new_value_and_preserves_original() -> None:
    resolution = resolve_correction_as_of(
        load_correction_corpus(CORPUS_PATH),
        as_of=date(2024, 2, 1),
        field_path=GOODWILL_FIELD,
    )

    assert resolution.status == "RESOLVED"
    assert resolution.old_value == Decimal("495.0")
    assert resolution.effective_value == Decimal("414.0")
    assert resolution.adjustment == Decimal("-81.0")
    assert resolution.old_evidence_id == "evidence_tru_original_income_table"
    assert resolution.effective_evidence_id == (
        "evidence_tru_correction_income_table"
    )
    assert resolution.field_level_correction_applied is True
    assert resolution.document_level_supersession_applied is False
    states = {value.role: value for value in resolution.document_states}
    assert states["ORIGINAL"].version_status == "PARTIALLY_CORRECTED"
    assert states["CORRECTION"].version_status == "CORRECTION"
    assert states["SUPPLEMENT"].availability == "NOT_YET_AVAILABLE"
    assert resolution.preserved_unchanged_fields[0].value == Decimal("968.7")


def test_unchanged_revenue_remains_citable_from_original_after_correction() -> None:
    resolution = resolve_correction_as_of(
        load_correction_corpus(CORPUS_PATH),
        as_of=date(2024, 2, 1),
        field_path=REVENUE_FIELD,
    )

    assert resolution.status == "RESOLVED"
    assert resolution.old_value == Decimal("968.7")
    assert resolution.effective_value == Decimal("968.7")
    assert resolution.adjustment == Decimal("0")
    assert resolution.old_evidence_id == "evidence_tru_original_revenue"
    assert resolution.effective_evidence_id == "evidence_tru_original_revenue"
    assert resolution.correction_ids_applied == ()


def test_later_supplement_is_available_without_silently_changing_value() -> None:
    resolution = resolve_correction_as_of(
        load_correction_corpus(CORPUS_PATH),
        as_of=date(2024, 10, 25),
        field_path=GOODWILL_FIELD,
    )

    assert resolution.effective_value == Decimal("414.0")
    assert resolution.relation_types_applied == ("CORRECTS", "SUPPLEMENTS")
    assert resolution.available_document_ids[-1] == (
        "document_transunion_2024_q3_10q_supplement"
    )
    supplement = next(
        value for value in resolution.document_states if value.role == "SUPPLEMENT"
    )
    assert supplement.version_status == "APPLICABLE"


def test_equally_applicable_incompatible_corrections_fail_conflicted() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    source = corpus.correction_items[0]
    conflict = CorrectionItem(
        correction_id="correction_tru_goodwill_impairment_conflict_fixture",
        relation_id=source.relation_id,
        field_path=source.field_path,
        field_label=source.field_label,
        report_period=source.report_period,
        unit=source.unit,
        old_value=source.old_value,
        new_value=Decimal("413.0"),
        adjustment=Decimal("-82.0"),
        effective_at=source.effective_at,
        old_evidence_id=source.old_evidence_id,
        new_evidence_id=source.new_evidence_id,
        rationale="Adversarial fixture with a conflicting equally effective value.",
    )
    payload = corpus.model_dump(mode="json")
    payload["correction_items"].append(conflict.model_dump(mode="json"))
    conflicted_corpus = CorrectionCorpus.model_validate(payload)

    resolution = resolve_correction_as_of(
        conflicted_corpus,
        as_of=date(2024, 2, 1),
        field_path=GOODWILL_FIELD,
    )

    assert resolution.status == "CONFLICTED"
    assert resolution.effective_value is None
    assert resolution.adjustment is None
    assert {value.value for value in resolution.conflicts} == {
        Decimal("414.0"),
        Decimal("413.0"),
    }
    assert resolution.no_silent_merge is True


def test_document_level_supersession_is_distinct_from_field_correction() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    payload = corpus.model_dump(mode="json")
    payload["relations"][0]["relation_type"] = "SUPERSEDES"
    payload["relations"][0]["scope"] = "DOCUMENT_LEVEL"
    replacement_corpus = CorrectionCorpus.model_validate(payload)

    resolution = resolve_correction_as_of(
        replacement_corpus,
        as_of=date(2024, 2, 1),
        field_path=GOODWILL_FIELD,
    )

    original = next(
        value for value in resolution.document_states if value.role == "ORIGINAL"
    )
    assert original.version_status == "SUPERSEDED"
    assert resolution.field_level_correction_applied is False
    assert resolution.document_level_supersession_applied is True


def test_correction_item_rejects_an_incorrect_adjustment() -> None:
    with pytest.raises(ValidationError, match="adjustment"):
        CorrectionItem(
            correction_id="correction_invalid_adjustment",
            relation_id="relation_invalid_adjustment",
            field_path=GOODWILL_FIELD,
            field_label="Goodwill impairment",
            report_period="2023-Q3",
            unit="USD millions",
            old_value=Decimal("495.0"),
            new_value=Decimal("414.0"),
            adjustment=Decimal("81.0"),
            effective_at=datetime(2024, 1, 22, tzinfo=UTC),
            old_evidence_id="evidence_invalid_old",
            new_evidence_id="evidence_invalid_new",
            rationale="The arithmetic direction is intentionally invalid for testing.",
        )
