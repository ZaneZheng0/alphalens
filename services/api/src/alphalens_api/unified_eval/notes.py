"""PostgreSQL persistence for bounded M22 Bad Case review notes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from alphalens_api.agent.persistence import Base

BadCaseResolutionStatus = Literal["OPEN", "REVIEWED", "RESOLVED", "WONT_FIX"]


class EvalBadCaseNoteRow(Base):
    __tablename__ = "eval_bad_case_notes"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    resolution_status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "resolution_status IN ('OPEN', 'REVIEWED', 'RESOLVED', 'WONT_FIX')"
        ),
        CheckConstraint("length(note) BETWEEN 1 AND 2000"),
        CheckConstraint("row_version >= 1"),
    )


@dataclass(frozen=True)
class EvalBadCaseNote:
    run_id: str
    case_id: str
    resolution_status: BadCaseResolutionStatus
    note: str
    created_at: datetime
    updated_at: datetime
    row_version: int


class EvalBadCaseNoteConflict(RuntimeError):
    """Raised when a bounded optimistic note update loses its version race."""


class EvalBadCaseNoteRepository:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._now = now or (lambda: datetime.now(UTC))

    def list_for_run(
        self,
        run_id: str,
        *,
        case_ids: Sequence[str] | None = None,
    ) -> tuple[EvalBadCaseNote, ...]:
        with self._session_factory() as session:
            statement = select(EvalBadCaseNoteRow).where(
                EvalBadCaseNoteRow.run_id == run_id
            )
            if case_ids is not None:
                if not case_ids:
                    return ()
                statement = statement.where(EvalBadCaseNoteRow.case_id.in_(case_ids))
            rows = session.scalars(
                statement.order_by(EvalBadCaseNoteRow.case_id)
            ).all()
            return tuple(_project(value) for value in rows)

    def get(self, *, run_id: str, case_id: str) -> EvalBadCaseNote | None:
        with self._session_factory() as session:
            row = session.get(EvalBadCaseNoteRow, (run_id, case_id))
            return None if row is None else _project(row)

    def upsert(
        self,
        *,
        run_id: str,
        case_id: str,
        resolution_status: BadCaseResolutionStatus,
        note: str,
        expected_row_version: int | None,
    ) -> EvalBadCaseNote:
        normalized_note = note.strip()
        if not 1 <= len(normalized_note) <= 2_000:
            raise ValueError("Bad Case note must contain between 1 and 2,000 characters.")
        now = self._normalized_now()
        with self._session_factory.begin() as session:
            row = session.get(
                EvalBadCaseNoteRow,
                (run_id, case_id),
                with_for_update=True,
            )
            if row is None:
                if expected_row_version not in (None, 0):
                    raise EvalBadCaseNoteConflict("Bad Case note was created concurrently.")
                row = EvalBadCaseNoteRow(
                    run_id=run_id,
                    case_id=case_id,
                    resolution_status=resolution_status,
                    note=normalized_note,
                    created_at=now,
                    updated_at=now,
                    row_version=1,
                )
                session.add(row)
            else:
                if (
                    expected_row_version is not None
                    and expected_row_version != row.row_version
                ):
                    raise EvalBadCaseNoteConflict("Bad Case note row version is stale.")
                row.resolution_status = resolution_status
                row.note = normalized_note
                row.updated_at = now
                row.row_version += 1
            session.flush()
            return _project(row)

    def _normalized_now(self) -> datetime:
        value = self._now()
        if value.tzinfo is None:
            raise ValueError("Bad Case note clock must be timezone-aware.")
        return value.astimezone(UTC)


def _project(row: EvalBadCaseNoteRow) -> EvalBadCaseNote:
    return EvalBadCaseNote(
        run_id=row.run_id,
        case_id=row.case_id,
        resolution_status=_status(row.resolution_status),
        note=row.note,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
        row_version=row.row_version,
    )


def _status(value: str) -> BadCaseResolutionStatus:
    if value not in {"OPEN", "REVIEWED", "RESOLVED", "WONT_FIX"}:
        raise ValueError("Persisted Bad Case resolution status is invalid.")
    return cast(BadCaseResolutionStatus, value)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
