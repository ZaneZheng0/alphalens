"""PostgreSQL-backed M17 Task/Event/Tool/Job persistence primitives."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast
from uuid import uuid4

from alphalens_core.agent import AgentTaskEvent, AgentToolCallSnapshot
from pydantic import JsonValue
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
    desc,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

JobStatus = Literal[
    "QUEUED",
    "RUNNING",
    "RETRYING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
]
JobAttemptOutcome = Literal[
    "RUNNING",
    "COMPLETED",
    "RETRY_SCHEDULED",
    "FAILED",
    "CANCELLED",
    "LEASE_LOST",
]

_JSON = JSON().with_variant(JSONB(), "postgresql")


class PersistenceError(RuntimeError):
    """Base class for stable M17 persistence failures."""


class PersistenceConflictError(PersistenceError):
    """Raised when an immutable or unique persistence contract conflicts."""


class PersistedTaskNotFoundError(PersistenceError):
    """Raised when a Task does not exist."""


class JobLeaseLostError(PersistenceError):
    """Raised when a Worker no longer owns the current Job lease."""


class Base(DeclarativeBase):
    """M17 SQLAlchemy metadata root."""


class ResearchTaskRow(Base):
    __tablename__ = "research_tasks"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    trace_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    request_payload: Mapped[dict[str, JsonValue]] = mapped_column(
        _JSON,
        nullable=False,
    )
    query_bundle_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(
        _JSON
    )
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    parent_task_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="SET NULL"),
    )
    root_task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="RESTRICT"),
        nullable=False,
    )
    retry_from_call_id: Mapped[str | None] = mapped_column(String(120))
    config_version: Mapped[str] = mapped_column(String(120), nullable=False)
    config_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    cancellation_requested: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    plan_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    result_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    answer_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    citations_payload: Mapped[list[JsonValue] | None] = mapped_column(_JSON)
    validation_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    answer_runtime_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    error_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    capability_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    latest_event_sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    job_status: Mapped[str | None] = mapped_column(String(32))
    row_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )

    __table_args__ = (
        CheckConstraint("latest_event_sequence >= 0"),
        CheckConstraint("row_version >= 1"),
        CheckConstraint(
            "operation IN ('CREATE', 'RERUN', 'RETRY_FAILED_STEP')"
        ),
        Index("ix_research_tasks_parent", "parent_task_id", "created_at"),
        Index("ix_research_tasks_root", "root_task_id", "created_at"),
    )


class AgentToolCallRow(Base):
    __tablename__ = "agent_tool_calls"

    task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        primary_key=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    call_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    arguments_payload: Mapped[dict[str, JsonValue]] = mapped_column(
        _JSON,
        nullable=False,
    )
    result_payload: Mapped[dict[str, JsonValue] | None] = mapped_column(_JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_milliseconds: Mapped[float | None] = mapped_column(Float)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(160))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("task_id", "call_id"),
        CheckConstraint("sequence >= 1 AND sequence <= 4"),
        CheckConstraint("retry_count >= 0"),
    )


class TaskEventRow(Base):
    __tablename__ = "task_events"

    task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        primary_key=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, JsonValue]] = mapped_column(_JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (CheckConstraint("sequence >= 1"),)


class JobRow(Base):
    __tablename__ = "jobs"

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    job_type: Mapped[str] = mapped_column(String(80), nullable=False)
    task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("research_tasks.task_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    payload: Mapped[dict[str, JsonValue]] = mapped_column(_JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    locked_by: Mapped[str | None] = mapped_column(String(160))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[str | None] = mapped_column(String(80), unique=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(
        String(200),
        unique=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(160))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("attempts >= 0"),
        CheckConstraint("max_attempts >= 1"),
        Index(
            "ix_jobs_claim",
            "status",
            "available_at",
            "priority",
            "created_at",
        ),
    )


class JobAttemptRow(Base):
    __tablename__ = "job_attempts"

    job_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("jobs.job_id", ondelete="CASCADE"),
        primary_key=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    worker_id: Mapped[str] = mapped_column(String(160), nullable=False)
    lease_token: Mapped[str] = mapped_column(String(80), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(160))
    error_message: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (CheckConstraint("attempt_number >= 1"),)


@dataclass(frozen=True)
class JobLease:
    job_id: str
    task_id: str
    job_type: str
    payload: dict[str, JsonValue]
    worker_id: str
    lease_token: str
    attempt_number: int
    locked_until: datetime
    recovered_from_expired_lease: bool


@dataclass(frozen=True)
class JobFailureResult:
    job_id: str
    status: Literal["RETRYING", "FAILED"]
    attempts: int
    max_attempts: int
    available_at: datetime | None


@dataclass(frozen=True)
class ExpiredJobFailure:
    job_id: str
    task_id: str
    attempts: int
    max_attempts: int
    error_code: str


@dataclass(frozen=True)
class PersistedJobAttempt:
    job_id: str
    attempt_number: int
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    outcome: JobAttemptOutcome
    error_code: str | None
    error_message: str | None


@dataclass(frozen=True)
class PersistedTask:
    task_id: str
    trace_id: str
    request_payload: dict[str, JsonValue]
    query_bundle_payload: dict[str, JsonValue] | None
    operation: str
    parent_task_id: str | None
    root_task_id: str
    retry_from_call_id: str | None
    config_version: str
    config_fingerprint: str
    status: str
    cancellation_requested: bool
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    plan_payload: dict[str, JsonValue] | None
    result_payload: dict[str, JsonValue] | None
    answer_payload: dict[str, JsonValue] | None
    citations_payload: list[JsonValue] | None
    validation_payload: dict[str, JsonValue] | None
    answer_runtime_payload: dict[str, JsonValue] | None
    error_payload: dict[str, JsonValue] | None
    capability_payload: dict[str, JsonValue] | None
    latest_event_sequence: int
    job_status: str | None
    row_version: int
    tool_calls: tuple[AgentToolCallSnapshot, ...]
    events: tuple[AgentTaskEvent, ...]


@dataclass(frozen=True)
class PersistedJob:
    job_id: str
    task_id: str
    status: JobStatus
    attempts: int
    max_attempts: int
    locked_by: str | None
    locked_until: datetime | None
    lease_token: str | None
    available_at: datetime
    error_code: str | None
    error_message: str | None


@dataclass(frozen=True)
class PersistedTaskSummary:
    task_id: str
    trace_id: str
    request_payload: dict[str, JsonValue]
    query_bundle_payload: dict[str, JsonValue] | None
    operation: str
    parent_task_id: str | None
    root_task_id: str
    retry_from_call_id: str | None
    result_payload: dict[str, JsonValue] | None
    error_payload: dict[str, JsonValue] | None
    status: str
    created_at: datetime
    completed_at: datetime | None
    latest_event_sequence: int
    job_status: JobStatus
    attempts: int
    max_attempts: int


class AgentPersistenceStore:
    """Transactional Task/Event/Tool repository and bounded PostgreSQL queue."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: uuid4().hex)

    def create_task_and_job(
        self,
        *,
        task_id: str,
        trace_id: str,
        request_payload: dict[str, JsonValue],
        config_version: str,
        config_fingerprint: str,
        created_at: datetime,
        first_event: AgentTaskEvent,
        job_id: str,
        job_type: str,
        job_payload: dict[str, JsonValue],
        idempotency_key: str,
        max_attempts: int,
        priority: int = 0,
        operation: Literal["CREATE", "RERUN", "RETRY_FAILED_STEP"] = "CREATE",
        parent_task_id: str | None = None,
        root_task_id: str | None = None,
        retry_from_call_id: str | None = None,
    ) -> None:
        if first_event.task_id != task_id or first_event.sequence != 1:
            raise PersistenceConflictError("first Task Event must belong to the Task at sequence 1")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        with self._session_factory.begin() as session:
            try:
                session.add(
                    ResearchTaskRow(
                        task_id=task_id,
                        trace_id=trace_id,
                        request_payload=request_payload,
                        query_bundle_payload=None,
                        operation=operation,
                        parent_task_id=parent_task_id,
                        root_task_id=root_task_id or task_id,
                        retry_from_call_id=retry_from_call_id,
                        config_version=config_version,
                        config_fingerprint=config_fingerprint,
                        status="QUEUED",
                        cancellation_requested=False,
                        created_at=created_at,
                        latest_event_sequence=1,
                        job_status="QUEUED",
                    )
                )
                # ORM objects have no relationship attributes by design. Flush
                # the parent row first so PostgreSQL can enforce both child FKs
                # while the whole Task/Event/Job creation stays transactional.
                session.flush()
                session.add(_event_row(first_event))
                session.add(
                    JobRow(
                        job_id=job_id,
                        job_type=job_type,
                        task_id=task_id,
                        payload=job_payload,
                        status="QUEUED",
                        priority=priority,
                        attempts=0,
                        max_attempts=max_attempts,
                        available_at=created_at,
                        idempotency_key=idempotency_key,
                        created_at=created_at,
                    )
                )
                session.flush()
            except IntegrityError as error:
                raise PersistenceConflictError(
                    "Task, Trace, Job, or idempotency key already exists"
                ) from error

    def get_task(self, task_id: str) -> PersistedTask:
        with self._session_factory() as session:
            # Keep the Task projection, Tool checkpoints, and Event tape on one
            # PostgreSQL statement snapshot.  Three independent SELECTs under
            # READ COMMITTED can otherwise observe the Task row before a
            # checkpoint commit and its child rows after that same commit,
            # producing a transient latest_event_sequence mismatch.
            rows = cast(
                tuple[
                    tuple[
                        ResearchTaskRow,
                        AgentToolCallRow | None,
                        TaskEventRow | None,
                    ],
                    ...,
                ],
                tuple(
                    session.execute(
                        select(
                            ResearchTaskRow,
                            AgentToolCallRow,
                            TaskEventRow,
                        )
                        .outerjoin(
                            AgentToolCallRow,
                            AgentToolCallRow.task_id == ResearchTaskRow.task_id,
                        )
                        .outerjoin(
                            TaskEventRow,
                            TaskEventRow.task_id == ResearchTaskRow.task_id,
                        )
                        .where(ResearchTaskRow.task_id == task_id)
                    ).tuples()
                ),
            )
            if not rows:
                raise PersistedTaskNotFoundError(task_id)
            task = rows[0][0]
            tool_rows_by_sequence: dict[int, AgentToolCallRow] = {}
            event_rows_by_sequence: dict[int, TaskEventRow] = {}
            for _, tool_row, event_row in rows:
                if tool_row is not None:
                    tool_rows_by_sequence[tool_row.sequence] = tool_row
                if event_row is not None:
                    event_rows_by_sequence[event_row.sequence] = event_row
            tool_rows = tuple(
                tool_rows_by_sequence[sequence] for sequence in sorted(tool_rows_by_sequence)
            )
            event_rows = tuple(
                event_rows_by_sequence[sequence] for sequence in sorted(event_rows_by_sequence)
            )
            return _persisted_task(task, tool_rows, event_rows)

    def get_job(self, job_id: str) -> PersistedJob:
        with self._session_factory() as session:
            job = session.get(JobRow, job_id)
            if job is None:
                raise PersistedTaskNotFoundError(job_id)
            return PersistedJob(
                job_id=job.job_id,
                task_id=job.task_id,
                status=job.status,  # type: ignore[arg-type]
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                locked_by=job.locked_by,
                locked_until=(_as_utc(job.locked_until) if job.locked_until is not None else None),
                lease_token=job.lease_token,
                available_at=_as_utc(job.available_at),
                error_code=job.error_code,
                error_message=job.error_message,
            )

    def get_task_by_idempotency_key(
        self,
        idempotency_key: str,
    ) -> PersistedTask | None:
        with self._session_factory() as session:
            task_id = session.scalar(
                select(JobRow.task_id).where(JobRow.idempotency_key == idempotency_key)
            )
        return self.get_task(task_id) if task_id is not None else None

    def list_tasks(self, *, limit: int = 20) -> tuple[PersistedTaskSummary, ...]:
        if limit < 1 or limit > 100:
            raise ValueError("Task history limit must be between one and 100")
        with self._session_factory() as session:
            rows = session.execute(
                select(ResearchTaskRow, JobRow)
                .join(JobRow, JobRow.task_id == ResearchTaskRow.task_id)
                .order_by(
                    desc(ResearchTaskRow.created_at),
                    desc(ResearchTaskRow.task_id),
                )
                .limit(limit)
            )
            return tuple(
                PersistedTaskSummary(
                    task_id=task.task_id,
                    trace_id=task.trace_id,
                    request_payload=dict(task.request_payload),
                    query_bundle_payload=(
                        dict(task.query_bundle_payload)
                        if task.query_bundle_payload
                        else None
                    ),
                    operation=task.operation,
                    parent_task_id=task.parent_task_id,
                    root_task_id=task.root_task_id,
                    retry_from_call_id=task.retry_from_call_id,
                    result_payload=(
                        dict(task.result_payload) if task.result_payload else None
                    ),
                    error_payload=(
                        dict(task.error_payload) if task.error_payload else None
                    ),
                    status=task.status,
                    created_at=_as_utc(task.created_at),
                    completed_at=(
                        _as_utc(task.completed_at) if task.completed_at is not None else None
                    ),
                    latest_event_sequence=task.latest_event_sequence,
                    job_status=job.status,  # type: ignore[arg-type]
                    attempts=job.attempts,
                    max_attempts=job.max_attempts,
                )
                for task, job in rows
            )

    def list_job_attempts(
        self,
        job_id: str,
    ) -> tuple[PersistedJobAttempt, ...]:
        with self._session_factory() as session:
            rows = tuple(
                session.scalars(
                    select(JobAttemptRow)
                    .where(JobAttemptRow.job_id == job_id)
                    .order_by(JobAttemptRow.attempt_number)
                )
            )
            return tuple(
                PersistedJobAttempt(
                    job_id=row.job_id,
                    attempt_number=row.attempt_number,
                    worker_id=row.worker_id,
                    started_at=_as_utc(row.started_at),
                    finished_at=(_as_utc(row.finished_at) if row.finished_at is not None else None),
                    outcome=row.outcome,  # type: ignore[arg-type]
                    error_code=row.error_code,
                    error_message=row.error_message,
                )
                for row in rows
            )

    def save_task_projection(
        self,
        *,
        task_id: str,
        status: str,
        started_at: datetime | None,
        completed_at: datetime | None,
        plan_payload: dict[str, JsonValue] | None,
        result_payload: dict[str, JsonValue] | None,
        answer_payload: dict[str, JsonValue] | None,
        citations_payload: list[JsonValue] | None,
        validation_payload: dict[str, JsonValue] | None,
        answer_runtime_payload: dict[str, JsonValue] | None,
        error_payload: dict[str, JsonValue] | None,
        capability_payload: dict[str, JsonValue] | None,
        query_bundle_payload: dict[str, JsonValue] | None = None,
    ) -> int:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ResearchTaskRow).where(ResearchTaskRow.task_id == task_id).with_for_update()
            )
            if task is None:
                raise PersistedTaskNotFoundError(task_id)
            task.status = status
            task.started_at = started_at
            task.completed_at = completed_at
            task.plan_payload = plan_payload
            task.query_bundle_payload = query_bundle_payload
            task.result_payload = result_payload
            task.answer_payload = answer_payload
            task.citations_payload = citations_payload
            task.validation_payload = validation_payload
            task.answer_runtime_payload = answer_runtime_payload
            task.error_payload = error_payload
            task.capability_payload = capability_payload
            task.row_version += 1
            return task.row_version

    def checkpoint_task(
        self,
        *,
        task_id: str,
        status: str,
        started_at: datetime | None,
        completed_at: datetime | None,
        plan_payload: dict[str, JsonValue] | None,
        result_payload: dict[str, JsonValue] | None,
        answer_payload: dict[str, JsonValue] | None,
        citations_payload: list[JsonValue] | None,
        validation_payload: dict[str, JsonValue] | None,
        answer_runtime_payload: dict[str, JsonValue] | None,
        error_payload: dict[str, JsonValue] | None,
        capability_payload: dict[str, JsonValue] | None,
        tool_calls: tuple[AgentToolCallSnapshot, ...],
        events: tuple[AgentTaskEvent, ...],
        query_bundle_payload: dict[str, JsonValue] | None = None,
        lease: JobLease | None = None,
    ) -> int:
        """Commit one complete execution checkpoint in one transaction."""

        with self._session_factory.begin() as session:
            if lease is not None:
                self._locked_leased_job(
                    session,
                    lease,
                    now=self._utc_now(),
                )
            task = session.scalar(
                select(ResearchTaskRow).where(ResearchTaskRow.task_id == task_id).with_for_update()
            )
            if task is None:
                raise PersistedTaskNotFoundError(task_id)
            for call in tool_calls:
                key = {"task_id": task_id, "sequence": call.sequence}
                current = session.get(AgentToolCallRow, key)
                payload = call.model_dump(mode="json")
                if current is not None and current.status == "COMPLETED":
                    if _tool_row_payload(current) != payload:
                        raise PersistenceConflictError(
                            "completed Tool Call checkpoints are immutable"
                        )
                    continue
                if current is None:
                    session.add(_tool_call_row(task_id, call))
                else:
                    _apply_tool_call(current, call)
            latest = task.latest_event_sequence
            for event in events:
                if event.task_id != task_id:
                    raise PersistenceConflictError(
                        "Task checkpoint contains an Event for another Task"
                    )
                if event.sequence <= latest:
                    existing = session.get(
                        TaskEventRow,
                        {"task_id": task_id, "sequence": event.sequence},
                    )
                    if existing is None or existing.fingerprint != event.fingerprint:
                        raise PersistenceConflictError("persisted Task Event cannot be replaced")
                    continue
                expected = latest + 1
                if event.sequence != expected:
                    raise PersistenceConflictError(
                        f"Task Event sequence must be {expected}, got {event.sequence}"
                    )
                session.add(_event_row(event))
                latest = event.sequence
            task.status = status
            task.started_at = started_at
            task.completed_at = completed_at
            task.plan_payload = plan_payload
            task.query_bundle_payload = query_bundle_payload
            task.result_payload = result_payload
            task.answer_payload = answer_payload
            task.citations_payload = citations_payload
            task.validation_payload = validation_payload
            task.answer_runtime_payload = answer_runtime_payload
            task.error_payload = error_payload
            task.capability_payload = capability_payload
            task.latest_event_sequence = latest
            task.row_version += 1
            return task.row_version

    def append_event(self, event: AgentTaskEvent) -> None:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ResearchTaskRow)
                .where(ResearchTaskRow.task_id == event.task_id)
                .with_for_update()
            )
            if task is None:
                raise PersistedTaskNotFoundError(event.task_id)
            expected = task.latest_event_sequence + 1
            if event.sequence != expected:
                raise PersistenceConflictError(
                    f"Task Event sequence must be {expected}, got {event.sequence}"
                )
            session.add(_event_row(event))
            task.latest_event_sequence = event.sequence
            task.row_version += 1

    def upsert_tool_call(
        self,
        *,
        task_id: str,
        call: AgentToolCallSnapshot,
    ) -> None:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ResearchTaskRow).where(ResearchTaskRow.task_id == task_id).with_for_update()
            )
            if task is None:
                raise PersistedTaskNotFoundError(task_id)
            key = {"task_id": task_id, "sequence": call.sequence}
            current = session.get(AgentToolCallRow, key)
            payload = call.model_dump(mode="json")
            if current is not None and current.status == "COMPLETED":
                if _tool_row_payload(current) != payload:
                    raise PersistenceConflictError("completed Tool Call checkpoints are immutable")
                return
            if current is None:
                session.add(_tool_call_row(task_id, call))
            else:
                _apply_tool_call(current, call)
            task.row_version += 1

    def request_cancellation(self, task_id: str) -> tuple[str, str | None]:
        with self._session_factory.begin() as session:
            job = session.scalar(select(JobRow).where(JobRow.task_id == task_id).with_for_update())
            task = session.scalar(
                select(ResearchTaskRow).where(ResearchTaskRow.task_id == task_id).with_for_update()
            )
            if task is None:
                raise PersistedTaskNotFoundError(task_id)
            task.cancellation_requested = True
            task.row_version += 1
            if job is not None and job.status in {"QUEUED", "RETRYING"}:
                now = self._utc_now()
                job.status = "CANCELLED"
                job.finished_at = now
                job.locked_by = None
                job.locked_until = None
                job.lease_token = None
                job.heartbeat_at = None
                task.job_status = "CANCELLED"
            return task.status, task.job_status

    def cancellation_requested(self, task_id: str) -> bool:
        with self._session_factory() as session:
            value = session.scalar(
                select(ResearchTaskRow.cancellation_requested).where(
                    ResearchTaskRow.task_id == task_id
                )
            )
            if value is None:
                raise PersistedTaskNotFoundError(task_id)
            return value

    def claim_next_job(
        self,
        *,
        worker_id: str,
        lease_seconds: int,
    ) -> JobLease | None:
        if lease_seconds < 1:
            raise ValueError("lease_seconds must be at least one")
        now = self._utc_now()
        with self._session_factory.begin() as session:
            claimable = or_(
                JobRow.status.in_(("QUEUED", "RETRYING")),
                and_(
                    JobRow.status == "RUNNING",
                    JobRow.locked_until.is_not(None),
                    JobRow.locked_until < now,
                ),
            )
            job = session.scalar(
                select(JobRow)
                .where(
                    claimable,
                    JobRow.available_at <= now,
                    JobRow.attempts < JobRow.max_attempts,
                )
                .order_by(
                    desc(JobRow.priority),
                    JobRow.created_at,
                    JobRow.job_id,
                )
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if job is None:
                return None
            recovered = job.status == "RUNNING"
            if recovered:
                previous_attempt = session.get(
                    JobAttemptRow,
                    {
                        "job_id": job.job_id,
                        "attempt_number": job.attempts,
                    },
                )
                if previous_attempt is None or previous_attempt.outcome != "RUNNING":
                    raise PersistenceConflictError("expired Job lacks one live attempt row")
                previous_attempt.finished_at = now
                previous_attempt.outcome = "LEASE_LOST"
                previous_attempt.error_code = "worker_lease_expired"
                previous_attempt.error_message = (
                    "Worker lease expired before a terminal Job checkpoint."
                )
            attempt_number = job.attempts + 1
            lease_token = f"lease_{self._id_factory()}"
            locked_until = now + timedelta(seconds=lease_seconds)
            job.status = "RUNNING"
            job.attempts = attempt_number
            job.locked_by = worker_id
            job.locked_until = locked_until
            job.lease_token = lease_token
            job.heartbeat_at = now
            job.started_at = job.started_at or now
            job.finished_at = None
            job.error_code = None
            job.error_message = None
            task = session.get(ResearchTaskRow, job.task_id)
            if task is None:
                raise PersistenceConflictError("Job Task does not exist")
            task.job_status = "RUNNING"
            task.row_version += 1
            session.add(
                JobAttemptRow(
                    job_id=job.job_id,
                    attempt_number=attempt_number,
                    worker_id=worker_id,
                    lease_token=lease_token,
                    started_at=now,
                    outcome="RUNNING",
                )
            )
            return JobLease(
                job_id=job.job_id,
                task_id=job.task_id,
                job_type=job.job_type,
                payload=dict(job.payload),
                worker_id=worker_id,
                lease_token=lease_token,
                attempt_number=attempt_number,
                locked_until=locked_until,
                recovered_from_expired_lease=recovered,
            )

    def fail_expired_exhausted_job(self) -> ExpiredJobFailure | None:
        """Fail one expired Job that has no remaining lease attempt."""

        now = self._utc_now()
        with self._session_factory.begin() as session:
            job = session.scalar(
                select(JobRow)
                .where(
                    JobRow.status == "RUNNING",
                    JobRow.locked_until.is_not(None),
                    JobRow.locked_until <= now,
                    JobRow.attempts >= JobRow.max_attempts,
                )
                .order_by(JobRow.created_at, JobRow.job_id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if job is None:
                return None
            error_code = "worker_lease_exhausted"
            error_message = "Final Worker lease expired before a terminal checkpoint."
            attempt = session.get(
                JobAttemptRow,
                {
                    "job_id": job.job_id,
                    "attempt_number": job.attempts,
                },
            )
            if attempt is None or attempt.outcome != "RUNNING":
                raise PersistenceConflictError("expired exhausted Job lacks one live attempt row")
            attempt.finished_at = now
            attempt.outcome = "FAILED"
            attempt.error_code = error_code
            attempt.error_message = error_message
            job.status = "FAILED"
            job.finished_at = now
            job.error_code = error_code
            job.error_message = error_message
            _clear_lease(job)
            task = session.get(ResearchTaskRow, job.task_id)
            if task is None:
                raise PersistenceConflictError("Job Task does not exist")
            task.job_status = "FAILED"
            task.row_version += 1
            return ExpiredJobFailure(
                job_id=job.job_id,
                task_id=job.task_id,
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                error_code=error_code,
            )

    def heartbeat_job(
        self,
        lease: JobLease,
        *,
        lease_seconds: int,
    ) -> datetime:
        now = self._utc_now()
        with self._session_factory.begin() as session:
            job = self._locked_leased_job(session, lease, now=now)
            locked_until = now + timedelta(seconds=lease_seconds)
            job.locked_until = locked_until
            job.heartbeat_at = now
            return locked_until

    def complete_job(self, lease: JobLease) -> None:
        now = self._utc_now()
        with self._session_factory.begin() as session:
            job = self._locked_leased_job(session, lease, now=now)
            job.status = "COMPLETED"
            job.finished_at = now
            _clear_lease(job)
            task = session.get(ResearchTaskRow, job.task_id)
            if task is None:
                raise PersistenceConflictError("Job Task does not exist")
            task.job_status = "COMPLETED"
            task.row_version += 1
            attempt = self._attempt(session, lease)
            attempt.finished_at = now
            attempt.outcome = "COMPLETED"

    def cancel_job(self, lease: JobLease) -> None:
        now = self._utc_now()
        with self._session_factory.begin() as session:
            job = self._locked_leased_job(session, lease, now=now)
            job.status = "CANCELLED"
            job.finished_at = now
            _clear_lease(job)
            task = session.get(ResearchTaskRow, job.task_id)
            if task is None:
                raise PersistenceConflictError("Job Task does not exist")
            task.job_status = "CANCELLED"
            task.row_version += 1
            attempt = self._attempt(session, lease)
            attempt.finished_at = now
            attempt.outcome = "CANCELLED"

    def fail_job(
        self,
        lease: JobLease,
        *,
        error_code: str,
        error_message: str,
        retry_delay_seconds: int,
    ) -> JobFailureResult:
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds cannot be negative")
        now = self._utc_now()
        with self._session_factory.begin() as session:
            job = self._locked_leased_job(session, lease, now=now)
            exhausted = job.attempts >= job.max_attempts
            job.error_code = error_code
            job.error_message = error_message
            attempt = self._attempt(session, lease)
            attempt.finished_at = now
            attempt.error_code = error_code
            attempt.error_message = error_message
            task = session.get(ResearchTaskRow, job.task_id)
            if task is None:
                raise PersistenceConflictError("Job Task does not exist")
            if exhausted:
                job.status = "FAILED"
                job.finished_at = now
                attempt.outcome = "FAILED"
                available_at: datetime | None = None
            else:
                job.status = "RETRYING"
                job.available_at = now + timedelta(seconds=retry_delay_seconds)
                attempt.outcome = "RETRY_SCHEDULED"
                available_at = job.available_at
            _clear_lease(job)
            task.job_status = job.status
            task.row_version += 1
            return JobFailureResult(
                job_id=job.job_id,
                status="FAILED" if exhausted else "RETRYING",
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                available_at=available_at,
            )

    def _locked_leased_job(
        self,
        session: Session,
        lease: JobLease,
        *,
        now: datetime,
    ) -> JobRow:
        job = session.scalar(select(JobRow).where(JobRow.job_id == lease.job_id).with_for_update())
        if (
            job is None
            or job.status != "RUNNING"
            or job.locked_by != lease.worker_id
            or job.lease_token != lease.lease_token
            or job.locked_until is None
            or _as_utc(job.locked_until) <= now
        ):
            raise JobLeaseLostError(lease.job_id)
        return job

    @staticmethod
    def _attempt(session: Session, lease: JobLease) -> JobAttemptRow:
        attempt = session.get(
            JobAttemptRow,
            {
                "job_id": lease.job_id,
                "attempt_number": lease.attempt_number,
            },
        )
        if attempt is None or attempt.lease_token != lease.lease_token:
            raise JobLeaseLostError(lease.job_id)
        return attempt

    def _utc_now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("persistence clock must be timezone-aware")
        return value.astimezone(UTC)


def _event_row(event: AgentTaskEvent) -> TaskEventRow:
    return TaskEventRow(
        task_id=event.task_id,
        sequence=event.sequence,
        event_id=event.event_id,
        trace_id=event.trace_id,
        schema_version=event.schema_version,
        event_type=event.type,
        payload=event.payload,
        created_at=event.timestamp,
        fingerprint=event.fingerprint,
    )


def _tool_call_row(
    task_id: str,
    call: AgentToolCallSnapshot,
) -> AgentToolCallRow:
    row = AgentToolCallRow(
        task_id=task_id,
        sequence=call.sequence,
        call_id=call.call_id,
        tool_name=call.tool_name,
        status=call.status,
        arguments_payload=call.arguments,
    )
    _apply_tool_call(row, call)
    return row


def _apply_tool_call(
    row: AgentToolCallRow,
    call: AgentToolCallSnapshot,
) -> None:
    row.call_id = call.call_id
    row.tool_name = call.tool_name
    row.status = call.status
    row.arguments_payload = call.arguments
    row.result_payload = call.result
    row.started_at = call.started_at
    row.completed_at = call.completed_at
    row.duration_milliseconds = call.duration_milliseconds
    row.retry_count = call.retry_count
    row.error_code = call.error_code
    row.error_message = call.error_message


def _tool_row_payload(row: AgentToolCallRow) -> dict[str, JsonValue]:
    return AgentToolCallSnapshot(
        call_id=row.call_id,
        sequence=row.sequence,
        tool_name=row.tool_name,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        arguments=row.arguments_payload,
        result=row.result_payload,
        started_at=_as_utc(row.started_at) if row.started_at else None,
        completed_at=(_as_utc(row.completed_at) if row.completed_at else None),
        duration_milliseconds=row.duration_milliseconds,
        retry_count=row.retry_count,
        error_code=row.error_code,
        error_message=row.error_message,
    ).model_dump(mode="json")


def _persisted_task(
    row: ResearchTaskRow,
    tool_rows: tuple[AgentToolCallRow, ...],
    event_rows: tuple[TaskEventRow, ...],
) -> PersistedTask:
    return PersistedTask(
        task_id=row.task_id,
        trace_id=row.trace_id,
        request_payload=dict(row.request_payload),
        query_bundle_payload=(
            dict(row.query_bundle_payload) if row.query_bundle_payload else None
        ),
        operation=row.operation,
        parent_task_id=row.parent_task_id,
        root_task_id=row.root_task_id,
        retry_from_call_id=row.retry_from_call_id,
        config_version=row.config_version,
        config_fingerprint=row.config_fingerprint,
        status=row.status,
        cancellation_requested=row.cancellation_requested,
        created_at=_as_utc(row.created_at),
        started_at=_as_utc(row.started_at) if row.started_at else None,
        completed_at=(_as_utc(row.completed_at) if row.completed_at else None),
        plan_payload=(dict(row.plan_payload) if row.plan_payload else None),
        result_payload=(dict(row.result_payload) if row.result_payload else None),
        answer_payload=(dict(row.answer_payload) if row.answer_payload else None),
        citations_payload=(list(row.citations_payload) if row.citations_payload else None),
        validation_payload=(dict(row.validation_payload) if row.validation_payload else None),
        answer_runtime_payload=(
            dict(row.answer_runtime_payload) if row.answer_runtime_payload else None
        ),
        error_payload=(dict(row.error_payload) if row.error_payload else None),
        capability_payload=(dict(row.capability_payload) if row.capability_payload else None),
        latest_event_sequence=row.latest_event_sequence,
        job_status=row.job_status,
        row_version=row.row_version,
        tool_calls=tuple(
            AgentToolCallSnapshot(
                call_id=item.call_id,
                sequence=item.sequence,
                tool_name=item.tool_name,  # type: ignore[arg-type]
                status=item.status,  # type: ignore[arg-type]
                arguments=item.arguments_payload,
                result=item.result_payload,
                started_at=(_as_utc(item.started_at) if item.started_at else None),
                completed_at=(_as_utc(item.completed_at) if item.completed_at else None),
                duration_milliseconds=item.duration_milliseconds,
                retry_count=item.retry_count,
                error_code=item.error_code,
                error_message=item.error_message,
            )
            for item in tool_rows
        ),
        events=tuple(
            AgentTaskEvent(
                event_id=item.event_id,
                trace_id=item.trace_id,
                task_id=item.task_id,
                sequence=item.sequence,
                schema_version="1.0",
                type=item.event_type,  # type: ignore[arg-type]
                timestamp=_as_utc(item.created_at),
                payload=item.payload,
                fingerprint=item.fingerprint,
            )
            for item in event_rows
        ),
    )


def _clear_lease(job: JobRow) -> None:
    job.locked_by = None
    job.locked_until = None
    job.lease_token = None
    job.heartbeat_at = None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
