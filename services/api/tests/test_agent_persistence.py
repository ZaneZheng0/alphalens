from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alphalens_api.agent.persistence import (
    AgentPersistenceStore,
    Base,
    JobLeaseLostError,
    PersistenceConflictError,
)
from alphalens_api.database import (
    create_database_engine,
    create_session_factory,
)
from alphalens_core.agent import (
    AgentToolCallSnapshot,
    build_agent_event,
)
from sqlalchemy import Engine, event


@dataclass
class _Clock:
    value: datetime

    def __call__(self) -> datetime:
        return self.value

    def advance(self, *, seconds: int) -> None:
        self.value += timedelta(seconds=seconds)


def test_task_event_and_completed_tool_checkpoints_are_immutable(
    tmp_path: Path,
) -> None:
    store, _, task_id, job_id, _ = _store(tmp_path)
    persisted = store.get_task(task_id)

    assert persisted.status == "QUEUED"
    assert persisted.job_status == "QUEUED"
    assert [event.type for event in persisted.events] == ["task.created"]
    assert persisted.latest_event_sequence == 1

    second = build_agent_event(
        task_id=task_id,
        trace_id="a" * 64,
        sequence=2,
        event_type="task.started",
        timestamp=datetime(2026, 8, 4, 0, 0, 1, tzinfo=UTC),
        payload={"status": "PLANNING"},
    )
    store.append_event(second)
    with pytest.raises(PersistenceConflictError):
        store.append_event(second)

    pending = AgentToolCallSnapshot(
        call_id="call_01_search_documents",
        sequence=1,
        tool_name="search_documents",
        status="PENDING",
        arguments={"query": "NVIDIA repurchase"},
    )
    store.upsert_tool_call(task_id=task_id, call=pending)
    completed = pending.model_copy(
        update={
            "status": "COMPLETED",
            "result": {"evidence_id": "E1"},
            "started_at": datetime(2026, 8, 4, 0, 0, 2, tzinfo=UTC),
            "completed_at": datetime(2026, 8, 4, 0, 0, 3, tzinfo=UTC),
            "duration_milliseconds": 1_000.0,
        }
    )
    store.upsert_tool_call(task_id=task_id, call=completed)
    store.upsert_tool_call(task_id=task_id, call=completed)
    with pytest.raises(PersistenceConflictError):
        store.upsert_tool_call(
            task_id=task_id,
            call=completed.model_copy(update={"result": {"evidence_id": "E2"}}),
        )

    reloaded = store.get_task(task_id)
    assert [event.sequence for event in reloaded.events] == [1, 2]
    assert reloaded.tool_calls == (completed,)
    assert store.get_job(job_id).status == "QUEUED"


def test_checkpoint_task_commits_projection_tools_and_events_atomically(
    tmp_path: Path,
) -> None:
    store, _, task_id, _, _ = _store(tmp_path)
    initial = store.get_task(task_id)
    pending = AgentToolCallSnapshot(
        call_id="call_01_search_documents",
        sequence=1,
        tool_name="search_documents",
        status="PENDING",
        arguments={"query": "NVIDIA repurchase"},
    )
    second = build_agent_event(
        task_id=task_id,
        trace_id="a" * 64,
        sequence=2,
        event_type="task.started",
        timestamp=datetime(2026, 8, 4, 0, 0, 1, tzinfo=UTC),
        payload={"status": "PLANNING"},
    )

    version = store.checkpoint_task(
        task_id=task_id,
        status="PLANNING",
        started_at=second.timestamp,
        completed_at=None,
        plan_payload=None,
        result_payload=None,
        answer_payload=None,
        citations_payload=None,
        validation_payload=None,
        answer_runtime_payload=None,
        error_payload=None,
        capability_payload={"durable_restart_recovery": True},
        tool_calls=(pending,),
        events=(*initial.events, second),
    )

    committed = store.get_task(task_id)
    assert version == 2
    assert committed.status == "PLANNING"
    assert committed.started_at == second.timestamp
    assert committed.tool_calls == (pending,)
    assert [event.sequence for event in committed.events] == [1, 2]

    conflicting_second = build_agent_event(
        task_id=task_id,
        trace_id="a" * 64,
        sequence=2,
        event_type="task.started",
        timestamp=second.timestamp,
        payload={"status": "TOOL_RUNNING"},
    )
    with pytest.raises(PersistenceConflictError):
        store.checkpoint_task(
            task_id=task_id,
            status="FAILED",
            started_at=second.timestamp,
            completed_at=second.timestamp,
            plan_payload=None,
            result_payload={"outcome": "FAILED"},
            answer_payload=None,
            citations_payload=None,
            validation_payload=None,
            answer_runtime_payload=None,
            error_payload={"code": "should_rollback"},
            capability_payload={"durable_restart_recovery": True},
            tool_calls=(pending,),
            events=(*initial.events, conflicting_second),
        )

    rolled_back = store.get_task(task_id)
    assert rolled_back.status == "PLANNING"
    assert rolled_back.completed_at is None
    assert rolled_back.result_payload is None
    assert rolled_back.error_payload is None
    assert rolled_back.row_version == version
    assert rolled_back.events == committed.events


def test_idempotency_key_and_queued_cancellation_are_enforced(
    tmp_path: Path,
) -> None:
    store, _, task_id, job_id, _ = _store(tmp_path)

    with pytest.raises(PersistenceConflictError):
        _create_task(
            store,
            task_id=f"task_{'2' * 32}",
            job_id="job_duplicate",
            idempotency_key="agent-task:1",
        )

    task_status, job_status = store.request_cancellation(task_id)

    assert task_status == "QUEUED"
    assert job_status == "CANCELLED"
    assert store.cancellation_requested(task_id) is True
    assert store.get_job(job_id).status == "CANCELLED"


def test_job_claim_heartbeat_and_completion_use_one_live_lease(
    tmp_path: Path,
) -> None:
    store, clock, _, job_id, _ = _store(tmp_path)

    lease = store.claim_next_job(worker_id="worker-a", lease_seconds=30)

    assert lease is not None
    assert lease.attempt_number == 1
    assert lease.recovered_from_expired_lease is False
    assert (
        store.claim_next_job(
            worker_id="worker-b",
            lease_seconds=30,
        )
        is None
    )

    clock.advance(seconds=10)
    extended_until = store.heartbeat_job(lease, lease_seconds=30)
    assert extended_until == clock.value + timedelta(seconds=30)

    store.complete_job(lease)

    completed = store.get_job(job_id)
    assert completed.status == "COMPLETED"
    assert completed.attempts == 1
    assert completed.locked_by is None
    assert completed.lease_token is None


def test_expired_lease_is_recovered_and_retry_budget_is_bounded(
    tmp_path: Path,
) -> None:
    store, clock, _, job_id, _ = _store(tmp_path, max_attempts=2)
    first = store.claim_next_job(worker_id="worker-a", lease_seconds=30)
    assert first is not None

    clock.advance(seconds=31)
    recovered = store.claim_next_job(
        worker_id="worker-b",
        lease_seconds=30,
    )

    assert recovered is not None
    assert recovered.attempt_number == 2
    assert recovered.recovered_from_expired_lease is True
    with pytest.raises(JobLeaseLostError):
        store.heartbeat_job(first, lease_seconds=30)
    checkpoint = store.get_task(first.task_id)
    with pytest.raises(JobLeaseLostError):
        store.checkpoint_task(
            task_id=checkpoint.task_id,
            status=checkpoint.status,
            started_at=checkpoint.started_at,
            completed_at=checkpoint.completed_at,
            plan_payload=checkpoint.plan_payload,
            result_payload=checkpoint.result_payload,
            answer_payload=checkpoint.answer_payload,
            citations_payload=checkpoint.citations_payload,
            validation_payload=checkpoint.validation_payload,
            answer_runtime_payload=checkpoint.answer_runtime_payload,
            error_payload=checkpoint.error_payload,
            capability_payload=checkpoint.capability_payload,
            tool_calls=checkpoint.tool_calls,
            events=checkpoint.events,
            lease=first,
        )
    attempts = store.list_job_attempts(job_id)
    assert attempts[0].outcome == "LEASE_LOST"
    assert attempts[0].finished_at == clock.value
    assert attempts[1].outcome == "RUNNING"

    failure = store.fail_job(
        recovered,
        error_code="worker_crashed",
        error_message="bounded public failure",
        retry_delay_seconds=5,
    )

    assert failure.status == "FAILED"
    assert failure.available_at is None
    failed = store.get_job(job_id)
    assert failed.status == "FAILED"
    assert failed.attempts == 2
    assert (
        store.claim_next_job(
            worker_id="worker-c",
            lease_seconds=30,
        )
        is None
    )


def test_non_exhausted_failure_schedules_a_deterministic_retry(
    tmp_path: Path,
) -> None:
    store, clock, _, job_id, _ = _store(tmp_path, max_attempts=3)
    lease = store.claim_next_job(worker_id="worker-a", lease_seconds=30)
    assert lease is not None

    failure = store.fail_job(
        lease,
        error_code="temporary_failure",
        error_message="retry later",
        retry_delay_seconds=5,
    )

    assert failure.status == "RETRYING"
    assert failure.available_at == clock.value + timedelta(seconds=5)
    assert (
        store.claim_next_job(
            worker_id="worker-b",
            lease_seconds=30,
        )
        is None
    )

    clock.advance(seconds=5)
    retry = store.claim_next_job(worker_id="worker-b", lease_seconds=30)
    assert retry is not None
    assert retry.attempt_number == 2
    assert store.get_job(job_id).status == "RUNNING"


def test_get_task_reads_projection_tools_and_events_in_one_statement(
    tmp_path: Path,
) -> None:
    store, _, task_id, _, engine = _store(tmp_path)
    statements: list[str] = []

    def capture_statement(
        _connection: Any,
        _cursor: Any,
        statement: str,
        _parameters: Any,
        _context: Any,
        _executemany: bool,
    ) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture_statement)
    try:
        persisted = store.get_task(task_id)
    finally:
        event.remove(engine, "before_cursor_execute", capture_statement)

    assert persisted.latest_event_sequence == persisted.events[-1].sequence
    assert len(statements) == 1
    assert "agent_tool_calls" in statements[0]
    assert "task_events" in statements[0]


def _store(
    tmp_path: Path,
    *,
    max_attempts: int = 3,
) -> tuple[AgentPersistenceStore, _Clock, str, str, Engine]:
    engine = create_database_engine(f"sqlite+pysqlite:///{tmp_path / 'persistence.db'}")
    Base.metadata.create_all(engine)
    clock = _Clock(datetime(2026, 8, 4, 0, 0, tzinfo=UTC))
    ids = iter(f"{value:032x}" for value in range(1, 100))
    store = AgentPersistenceStore(
        create_session_factory(engine),
        clock=clock,
        id_factory=lambda: next(ids),
    )
    task_id = f"task_{'1' * 32}"
    job_id = "job_agent_task_1"
    _create_task(
        store,
        task_id=task_id,
        job_id=job_id,
        idempotency_key="agent-task:1",
        max_attempts=max_attempts,
    )
    return store, clock, task_id, job_id, engine


def _create_task(
    store: AgentPersistenceStore,
    *,
    task_id: str,
    job_id: str,
    idempotency_key: str,
    max_attempts: int = 3,
) -> None:
    created_at = datetime(2026, 8, 4, 0, 0, tzinfo=UTC)
    event = build_agent_event(
        task_id=task_id,
        trace_id="a" * 64,
        sequence=1,
        event_type="task.created",
        timestamp=created_at,
        payload={
            "status": "QUEUED",
            "mode": "user",
            "config_version": "single-agent-tools-v1",
            "config_fingerprint": "b" * 64,
        },
    )
    store.create_task_and_job(
        task_id=task_id,
        trace_id="a" * 64,
        request_payload={
            "query": "NVIDIA repurchase event return",
            "filters": {"company_codes": ["NVDA"]},
            "mode": "user",
        },
        config_version="single-agent-tools-v1",
        config_fingerprint="b" * 64,
        created_at=created_at,
        first_event=event,
        job_id=job_id,
        job_type="agent_task",
        job_payload={"task_id": task_id},
        idempotency_key=idempotency_key,
        max_attempts=max_attempts,
    )
