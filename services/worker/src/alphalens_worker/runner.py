"""Lease-safe bounded Worker loop for durable Agent jobs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from threading import Event, Thread
from typing import Literal

from alphalens_api.agent.persistence import (
    AgentPersistenceStore,
    ExpiredJobFailure,
    JobFailureResult,
    JobLease,
    JobLeaseLostError,
)
from alphalens_core.agent import AgentTaskStatus

WorkerRunOutcome = Literal[
    "IDLE",
    "COMPLETED",
    "CANCELLED",
    "RETRYING",
    "FAILED",
    "LEASE_LOST",
]
JobProcessor = Callable[[JobLease], AgentTaskStatus]
RetryObserver = Callable[[JobLease, JobFailureResult, str], None]
FailureObserver = Callable[[JobLease, JobFailureResult, str], None]
ExpiredFailureObserver = Callable[[ExpiredJobFailure], None]
WorkerResultObserver = Callable[["WorkerRunResult"], None]


@dataclass(frozen=True)
class WorkerRunResult:
    outcome: WorkerRunOutcome
    job_id: str | None = None
    task_id: str | None = None
    attempt_number: int | None = None
    error_code: str | None = None


class DurableAgentWorker:
    """Claim one Job at a time and fence every checkpoint by its lease."""

    def __init__(
        self,
        *,
        store: AgentPersistenceStore,
        worker_id: str,
        lease_seconds: int,
        heartbeat_seconds: float,
        retry_delay_seconds: int,
        processor: JobProcessor,
        on_retry: RetryObserver | None = None,
        on_failed: FailureObserver | None = None,
        on_expired_failed: ExpiredFailureObserver | None = None,
    ) -> None:
        if not worker_id or worker_id != worker_id.strip():
            raise ValueError("worker_id must be a non-empty trimmed value")
        if lease_seconds < 2:
            raise ValueError("lease_seconds must be at least two")
        if heartbeat_seconds <= 0 or heartbeat_seconds >= lease_seconds:
            raise ValueError("heartbeat interval must be inside the lease window")
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds cannot be negative")
        self._store = store
        self._worker_id = worker_id
        self._lease_seconds = lease_seconds
        self._heartbeat_seconds = heartbeat_seconds
        self._retry_delay_seconds = retry_delay_seconds
        self._processor = processor
        self._on_retry = on_retry
        self._on_failed = on_failed
        self._on_expired_failed = on_expired_failed

    def run_once(self) -> WorkerRunResult:
        expired = self._store.fail_expired_exhausted_job()
        if expired is not None:
            if self._on_expired_failed is not None:
                self._on_expired_failed(expired)
            return WorkerRunResult(
                outcome="FAILED",
                job_id=expired.job_id,
                task_id=expired.task_id,
                attempt_number=expired.attempts,
                error_code=expired.error_code,
            )
        lease = self._store.claim_next_job(
            worker_id=self._worker_id,
            lease_seconds=self._lease_seconds,
        )
        if lease is None:
            return WorkerRunResult(outcome="IDLE")
        heartbeat = _LeaseHeartbeat(
            store=self._store,
            lease=lease,
            lease_seconds=self._lease_seconds,
            interval_seconds=self._heartbeat_seconds,
        )
        heartbeat.start()
        try:
            status = self._processor(lease)
            heartbeat.stop()
            heartbeat.raise_if_unhealthy()
            if status == "CANCELLED":
                self._store.cancel_job(lease)
                outcome: WorkerRunOutcome = "CANCELLED"
            else:
                self._store.complete_job(lease)
                outcome = "COMPLETED"
            return WorkerRunResult(
                outcome=outcome,
                job_id=lease.job_id,
                task_id=lease.task_id,
                attempt_number=lease.attempt_number,
            )
        except JobLeaseLostError:
            heartbeat.stop()
            return WorkerRunResult(
                outcome="LEASE_LOST",
                job_id=lease.job_id,
                task_id=lease.task_id,
                attempt_number=lease.attempt_number,
                error_code="worker_lease_lost",
            )
        except Exception as error:
            heartbeat.stop()
            if heartbeat.unhealthy:
                return WorkerRunResult(
                    outcome="LEASE_LOST",
                    job_id=lease.job_id,
                    task_id=lease.task_id,
                    attempt_number=lease.attempt_number,
                    error_code="worker_heartbeat_failed",
                )
            error_code = "worker_execution_failed"
            public_message = (
                "Worker execution failed before a terminal checkpoint; "
                f"failure type={type(error).__name__}."
            )
            try:
                failure = self._store.fail_job(
                    lease,
                    error_code=error_code,
                    error_message=public_message,
                    retry_delay_seconds=self._retry_delay_seconds,
                )
            except JobLeaseLostError:
                return WorkerRunResult(
                    outcome="LEASE_LOST",
                    job_id=lease.job_id,
                    task_id=lease.task_id,
                    attempt_number=lease.attempt_number,
                    error_code="worker_lease_lost",
                )
            if failure.status == "RETRYING":
                if self._on_retry is not None:
                    self._on_retry(lease, failure, error_code)
                outcome = "RETRYING"
            else:
                if self._on_failed is not None:
                    self._on_failed(lease, failure, error_code)
                outcome = "FAILED"
            return WorkerRunResult(
                outcome=outcome,
                job_id=lease.job_id,
                task_id=lease.task_id,
                attempt_number=lease.attempt_number,
                error_code=error_code,
            )

    def run_until_stopped(
        self,
        *,
        stop_requested: Callable[[], bool],
        idle_wait: Callable[[float], object],
        poll_interval_seconds: float,
        on_result: WorkerResultObserver | None = None,
    ) -> None:
        """Run with injected shutdown, sleeper, and result observation."""

        if poll_interval_seconds <= 0:
            raise ValueError("poll interval must be positive")
        while not stop_requested():
            result = self.run_once()
            if on_result is not None:
                on_result(result)
            if result.outcome == "IDLE":
                idle_wait(poll_interval_seconds)


class _LeaseHeartbeat:
    def __init__(
        self,
        *,
        store: AgentPersistenceStore,
        lease: JobLease,
        lease_seconds: int,
        interval_seconds: float,
    ) -> None:
        self._store = store
        self._lease = lease
        self._lease_seconds = lease_seconds
        self._interval_seconds = interval_seconds
        self._stop = Event()
        self._error: Exception | None = None
        self._thread = Thread(
            target=self._run,
            name=f"alphalens-lease-{lease.job_id}",
            daemon=True,
        )

    @property
    def unhealthy(self) -> bool:
        return self._error is not None

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=self._interval_seconds + 1.0)

    def raise_if_unhealthy(self) -> None:
        if self._error is not None:
            raise JobLeaseLostError(self._lease.job_id) from self._error

    def _run(self) -> None:
        while not self._stop.wait(self._interval_seconds):
            try:
                self._store.heartbeat_job(
                    self._lease,
                    lease_seconds=self._lease_seconds,
                )
            except Exception as error:
                self._error = error
                self._stop.set()
                return


__all__ = ["DurableAgentWorker", "WorkerRunResult"]
