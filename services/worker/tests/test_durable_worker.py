from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alphalens_api.agent.persistence import (
    AgentPersistenceStore,
    Base,
    JobFailureResult,
    JobLease,
)
from alphalens_api.database import (
    create_database_engine,
    create_session_factory,
)
from alphalens_core.agent import build_agent_event
from alphalens_worker.runner import DurableAgentWorker


@dataclass
class _Clock:
    value: datetime

    def __call__(self) -> datetime:
        return self.value

    def advance(self, *, seconds: int) -> None:
        self.value += timedelta(seconds=seconds)


def test_worker_claims_and_completes_one_job(tmp_path: Path) -> None:
    store, _, _, job_id = _store(tmp_path)
    seen: list[JobLease] = []
    worker = DurableAgentWorker(
        store=store,
        worker_id="worker-a",
        lease_seconds=10,
        heartbeat_seconds=1,
        retry_delay_seconds=5,
        processor=lambda lease: seen.append(lease) or "COMPLETED",
    )

    result = worker.run_once()

    assert result.outcome == "COMPLETED"
    assert len(seen) == 1
    assert seen[0].attempt_number == 1
    assert store.get_job(job_id).status == "COMPLETED"
    assert worker.run_once().outcome == "IDLE"


def test_worker_marks_running_cancellation_without_retry(tmp_path: Path) -> None:
    store, _, task_id, job_id = _store(tmp_path)

    def cancel_during_execution(lease: JobLease):
        assert lease.task_id == task_id
        store.request_cancellation(task_id)
        return "CANCELLED"

    worker = DurableAgentWorker(
        store=store,
        worker_id="worker-a",
        lease_seconds=10,
        heartbeat_seconds=1,
        retry_delay_seconds=5,
        processor=cancel_during_execution,
    )

    result = worker.run_once()

    assert result.outcome == "CANCELLED"
    assert store.get_job(job_id).status == "CANCELLED"
    assert store.cancellation_requested(task_id) is True


def test_worker_retry_and_exhaustion_are_bounded(tmp_path: Path) -> None:
    store, clock, _, job_id = _store(tmp_path, max_attempts=2)
    retries: list[JobFailureResult] = []
    failures: list[JobFailureResult] = []

    def fail(_lease: JobLease):
        raise RuntimeError("private failure detail")

    worker = DurableAgentWorker(
        store=store,
        worker_id="worker-a",
        lease_seconds=10,
        heartbeat_seconds=1,
        retry_delay_seconds=5,
        processor=fail,
        on_retry=lambda _lease, failure, _code: retries.append(failure),
        on_failed=lambda _lease, failure, _code: failures.append(failure),
    )

    first = worker.run_once()
    assert first.outcome == "RETRYING"
    assert len(retries) == 1
    assert store.get_job(job_id).status == "RETRYING"
    assert worker.run_once().outcome == "IDLE"

    clock.advance(seconds=5)
    second = worker.run_once()

    assert second.outcome == "FAILED"
    assert len(failures) == 1
    job = store.get_job(job_id)
    assert job.status == "FAILED"
    assert job.attempts == 2
    assert job.error_code == "worker_execution_failed"
    assert job.error_message is not None
    assert "private failure detail" not in job.error_message


def test_worker_fails_an_expired_final_lease_without_an_extra_attempt(
    tmp_path: Path,
) -> None:
    store, clock, _, job_id = _store(tmp_path, max_attempts=1)
    lease = store.claim_next_job(worker_id="worker-a", lease_seconds=10)
    assert lease is not None
    clock.advance(seconds=11)
    expired = []
    processor_calls = 0

    def should_not_execute(_lease: JobLease):
        nonlocal processor_calls
        processor_calls += 1
        return "COMPLETED"

    worker = DurableAgentWorker(
        store=store,
        worker_id="worker-b",
        lease_seconds=10,
        heartbeat_seconds=1,
        retry_delay_seconds=5,
        processor=should_not_execute,
        on_expired_failed=expired.append,
    )

    result = worker.run_once()

    assert result.outcome == "FAILED"
    assert result.error_code == "worker_lease_exhausted"
    assert processor_calls == 0
    assert len(expired) == 1
    job = store.get_job(job_id)
    assert job.status == "FAILED"
    assert job.attempts == 1
    attempts = store.list_job_attempts(job_id)
    assert len(attempts) == 1
    assert attempts[0].outcome == "FAILED"


def test_worker_loop_uses_injected_idle_wait_and_stop_signal(
    tmp_path: Path,
) -> None:
    store, _, task_id, _ = _store(tmp_path)
    store.request_cancellation(task_id)
    waits: list[float] = []
    outcomes: list[str] = []
    worker = DurableAgentWorker(
        store=store,
        worker_id="worker-a",
        lease_seconds=10,
        heartbeat_seconds=1,
        retry_delay_seconds=5,
        processor=lambda _lease: "COMPLETED",
    )

    worker.run_until_stopped(
        stop_requested=lambda: bool(waits),
        idle_wait=lambda seconds: waits.append(seconds),
        poll_interval_seconds=0.25,
        on_result=lambda result: outcomes.append(result.outcome),
    )

    assert waits == [0.25]
    assert outcomes == ["IDLE"]


def _store(
    tmp_path: Path,
    *,
    max_attempts: int = 3,
) -> tuple[AgentPersistenceStore, _Clock, str, str]:
    engine = create_database_engine(
        f"sqlite+pysqlite:///{tmp_path / 'worker.db'}"
    )
    Base.metadata.create_all(engine)
    clock = _Clock(datetime(2026, 8, 4, 0, 0, tzinfo=UTC))
    store = AgentPersistenceStore(
        create_session_factory(engine),
        clock=clock,
    )
    task_id = f"task_{'1' * 32}"
    job_id = f"job_{'1' * 32}"
    event = build_agent_event(
        task_id=task_id,
        trace_id="a" * 64,
        sequence=1,
        event_type="task.created",
        timestamp=clock.value,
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
        created_at=clock.value,
        first_event=event,
        job_id=job_id,
        job_type="agent_task",
        job_payload={"schema_version": "1.0", "task_id": task_id},
        idempotency_key=f"agent-task:{task_id}",
        max_attempts=max_attempts,
    )
    return store, clock, task_id, job_id
