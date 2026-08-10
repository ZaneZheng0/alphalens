from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.unified_eval.notes import (
    EvalBadCaseNoteConflict,
    EvalBadCaseNoteRepository,
    EvalBadCaseNoteRow,
)


def test_bad_case_note_round_trips_and_rejects_stale_version() -> None:
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    EvalBadCaseNoteRow.__table__.create(engine)
    current = [datetime(2026, 8, 5, 12, 0, tzinfo=UTC)]
    repository = EvalBadCaseNoteRepository(
        create_session_factory(engine),
        now=lambda: current[0],
    )

    created = repository.upsert(
        run_id="a" * 64,
        case_id="final_case_one",
        resolution_status="OPEN",
        note="  Retrieval missed the expected period.  ",
        expected_row_version=None,
    )

    assert created.note == "Retrieval missed the expected period."
    assert created.row_version == 1
    assert repository.get(
        run_id="a" * 64,
        case_id="final_case_one",
    ) == created

    current[0] += timedelta(minutes=5)
    updated = repository.upsert(
        run_id="a" * 64,
        case_id="final_case_one",
        resolution_status="RESOLVED",
        note="Resolved by the frozen query cleanup policy.",
        expected_row_version=1,
    )

    assert updated.row_version == 2
    assert updated.created_at == created.created_at
    assert updated.updated_at == current[0]
    assert repository.list_for_run("a" * 64) == (updated,)

    with pytest.raises(EvalBadCaseNoteConflict, match="stale"):
        repository.upsert(
            run_id="a" * 64,
            case_id="final_case_one",
            resolution_status="REVIEWED",
            note="A concurrent stale edit.",
            expected_row_version=1,
        )


def test_bad_case_note_is_bounded_and_empty_case_filter_returns_no_rows() -> None:
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    EvalBadCaseNoteRow.__table__.create(engine)
    repository = EvalBadCaseNoteRepository(create_session_factory(engine))

    assert repository.list_for_run("a" * 64, case_ids=()) == ()
    with pytest.raises(ValueError, match="between 1 and 2,000"):
        repository.upsert(
            run_id="a" * 64,
            case_id="final_case_one",
            resolution_status="OPEN",
            note=" ",
            expected_row_version=None,
        )
