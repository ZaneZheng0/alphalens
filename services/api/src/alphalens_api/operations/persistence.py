"""PostgreSQL persistence for typed M23 document operations."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from alphalens_api.agent.persistence import Base

DocumentOperationAction = Literal[
    "VERIFY_PIPELINE",
    "REPARSE",
    "RECHUNK",
    "REEMBED",
    "REINDEX",
    "DELETE",
]
DocumentOperationStatus = Literal[
    "QUEUED",
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "BLOCKED",
]
DocumentOperationStage = Literal[
    "uploaded",
    "parsing",
    "cleaning",
    "chunking",
    "embedding",
    "indexed",
    "failed",
]
DocumentOperationExecutionMode = Literal["api_verify", "explicit_cli"]


class DocumentOperationRow(Base):
    __tablename__ = "document_operations"

    operation_id: Mapped[str] = mapped_column(String(35), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(
        String(160), nullable=False, unique=True
    )
    document_id: Mapped[str] = mapped_column(String(160), nullable=False)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    trace_id: Mapped[str] = mapped_column(String(160), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(160))
    public_detail: Mapped[str] = mapped_column(Text, nullable=False)
    row_version: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "action IN ('VERIFY_PIPELINE', 'REPARSE', 'RECHUNK', "
            "'REEMBED', 'REINDEX', 'DELETE')"
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'BLOCKED')"
        ),
        CheckConstraint(
            "stage IN ('uploaded', 'parsing', 'cleaning', 'chunking', "
            "'embedding', 'indexed', 'failed')"
        ),
        CheckConstraint("execution_mode IN ('api_verify', 'explicit_cli')"),
        CheckConstraint("length(public_detail) BETWEEN 1 AND 2000"),
        CheckConstraint("row_version >= 1"),
    )


@dataclass(frozen=True)
class DocumentOperation:
    operation_id: str
    idempotency_key: str
    document_id: str
    action: DocumentOperationAction
    status: DocumentOperationStatus
    stage: DocumentOperationStage
    execution_mode: DocumentOperationExecutionMode
    trace_id: str
    requested_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    failure_code: str | None
    public_detail: str
    row_version: int


class DocumentOperationConflict(RuntimeError):
    """Raised when an operation transition loses its optimistic version race."""


class DocumentOperationRepository:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._now = now or (lambda: datetime.now(UTC))

    def create(
        self,
        *,
        idempotency_key: str,
        document_id: str,
        action: DocumentOperationAction,
        status: DocumentOperationStatus,
        stage: DocumentOperationStage,
        execution_mode: DocumentOperationExecutionMode,
        trace_id: str,
        public_detail: str,
        failure_code: str | None = None,
    ) -> DocumentOperation:
        normalized_key = idempotency_key.strip()
        normalized_detail = public_detail.strip()
        if not 8 <= len(normalized_key) <= 160:
            raise ValueError("Operation idempotency key length is invalid.")
        if not 1 <= len(normalized_detail) <= 2_000:
            raise ValueError("Operation detail length is invalid.")
        operation_id = _operation_id(normalized_key)
        now = self._normalized_now()
        with self._session_factory.begin() as session:
            existing = session.scalar(
                select(DocumentOperationRow).where(
                    DocumentOperationRow.idempotency_key == normalized_key
                )
            )
            if existing is not None:
                operation = _project(existing)
                if operation.document_id != document_id or operation.action != action:
                    raise DocumentOperationConflict(
                        "Idempotency key belongs to a different document operation."
                    )
                return operation
            terminal = status in {"COMPLETED", "FAILED", "BLOCKED"}
            row = DocumentOperationRow(
                operation_id=operation_id,
                idempotency_key=normalized_key,
                document_id=document_id,
                action=action,
                status=status,
                stage=stage,
                execution_mode=execution_mode,
                trace_id=trace_id,
                requested_at=now,
                started_at=now if status in {"RUNNING", "COMPLETED", "FAILED"} else None,
                completed_at=now if terminal else None,
                failure_code=failure_code,
                public_detail=normalized_detail,
                row_version=1,
            )
            session.add(row)
            session.flush()
            return _project(row)

    def get(self, operation_id: str) -> DocumentOperation | None:
        with self._session_factory() as session:
            row = session.get(DocumentOperationRow, operation_id)
            return None if row is None else _project(row)

    def list(
        self,
        *,
        document_id: str | None = None,
        status: DocumentOperationStatus | None = None,
        limit: int = 100,
    ) -> tuple[DocumentOperation, ...]:
        if not 1 <= limit <= 500:
            raise ValueError("Operation history limit is invalid.")
        with self._session_factory() as session:
            statement = select(DocumentOperationRow)
            if document_id is not None:
                statement = statement.where(
                    DocumentOperationRow.document_id == document_id
                )
            if status is not None:
                statement = statement.where(DocumentOperationRow.status == status)
            rows = session.scalars(
                statement.order_by(
                    DocumentOperationRow.requested_at.desc(),
                    DocumentOperationRow.operation_id.desc(),
                ).limit(limit)
            ).all()
            return tuple(_project(value) for value in rows)

    def transition(
        self,
        *,
        operation_id: str,
        expected_row_version: int,
        status: DocumentOperationStatus,
        stage: DocumentOperationStage,
        public_detail: str,
        failure_code: str | None = None,
    ) -> DocumentOperation:
        normalized_detail = public_detail.strip()
        if not 1 <= len(normalized_detail) <= 2_000:
            raise ValueError("Operation detail length is invalid.")
        now = self._normalized_now()
        with self._session_factory.begin() as session:
            row = session.get(DocumentOperationRow, operation_id, with_for_update=True)
            if row is None:
                raise LookupError("Document operation does not exist.")
            if row.row_version != expected_row_version:
                raise DocumentOperationConflict("Document operation row version is stale.")
            if row.status in {"COMPLETED", "FAILED", "BLOCKED"}:
                return _project(row)
            row.status = status
            row.stage = stage
            row.public_detail = normalized_detail
            row.failure_code = failure_code
            if row.started_at is None:
                row.started_at = now
            if status in {"COMPLETED", "FAILED", "BLOCKED"}:
                row.completed_at = now
            row.row_version += 1
            session.flush()
            return _project(row)

    def _normalized_now(self) -> datetime:
        value = self._now()
        if value.tzinfo is None:
            raise ValueError("Document operation clock must be timezone-aware.")
        return value.astimezone(UTC)


def _operation_id(idempotency_key: str) -> str:
    digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
    return f"op_{digest[:32]}"


def _project(row: DocumentOperationRow) -> DocumentOperation:
    return DocumentOperation(
        operation_id=row.operation_id,
        idempotency_key=row.idempotency_key,
        document_id=row.document_id,
        action=_action(row.action),
        status=_status(row.status),
        stage=_stage(row.stage),
        execution_mode=_execution_mode(row.execution_mode),
        trace_id=row.trace_id,
        requested_at=_as_utc(row.requested_at),
        started_at=None if row.started_at is None else _as_utc(row.started_at),
        completed_at=(
            None if row.completed_at is None else _as_utc(row.completed_at)
        ),
        failure_code=row.failure_code,
        public_detail=row.public_detail,
        row_version=row.row_version,
    )


def _action(value: str) -> DocumentOperationAction:
    allowed = {"VERIFY_PIPELINE", "REPARSE", "RECHUNK", "REEMBED", "REINDEX", "DELETE"}
    if value not in allowed:
        raise ValueError("Persisted document operation action is invalid.")
    return cast(DocumentOperationAction, value)


def _status(value: str) -> DocumentOperationStatus:
    allowed = {"QUEUED", "RUNNING", "COMPLETED", "FAILED", "BLOCKED"}
    if value not in allowed:
        raise ValueError("Persisted document operation status is invalid.")
    return cast(DocumentOperationStatus, value)


def _stage(value: str) -> DocumentOperationStage:
    allowed = {"uploaded", "parsing", "cleaning", "chunking", "embedding", "indexed", "failed"}
    if value not in allowed:
        raise ValueError("Persisted document operation stage is invalid.")
    return cast(DocumentOperationStage, value)


def _execution_mode(value: str) -> DocumentOperationExecutionMode:
    if value not in {"api_verify", "explicit_cli"}:
        raise ValueError("Persisted document operation execution mode is invalid.")
    return cast(DocumentOperationExecutionMode, value)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
