"""Run the durable PostgreSQL-backed AlphaLens Agent Worker."""

import logging
import signal
from datetime import UTC, datetime
from threading import Event

from alphalens_api.agent.persistence import (
    AgentPersistenceStore,
    ExpiredJobFailure,
    JobFailureResult,
    JobLease,
)
from alphalens_api.agent.runtime import build_worker_agent_task_service
from alphalens_api.database import (
    create_database_engine,
    create_session_factory,
)
from alphalens_api.security import install_redacting_log_filter
from alphalens_api.settings import get_settings
from pydantic import BaseModel, ConfigDict

from alphalens_worker.runner import DurableAgentWorker, WorkerRunResult
from alphalens_worker.settings import get_worker_settings


class WorkerHeartbeat(BaseModel):
    """Observable process identity retained for health and unit tests."""

    model_config = ConfigDict(frozen=True)

    service: str = "worker"
    status: str = "idle"
    environment: str
    emitted_at: datetime


def build_heartbeat() -> WorkerHeartbeat:
    settings = get_worker_settings()
    return WorkerHeartbeat(
        environment=settings.environment,
        emitted_at=datetime.now(UTC),
    )


def serve() -> None:
    """Poll, claim, execute, heartbeat, and finish durable Agent Jobs."""

    worker_settings = get_worker_settings()
    api_settings = get_settings()
    logging.basicConfig(
        level=worker_settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    install_redacting_log_filter(logging.getLogger())
    logger = logging.getLogger("alphalens.worker")
    shutdown = Event()

    def request_shutdown(signum: int, frame: object) -> None:
        del frame
        logger.info("worker shutdown requested signal=%s", signum)
        shutdown.set()

    for signal_name in ("SIGINT", "SIGTERM"):
        value = getattr(signal, signal_name, None)
        if value is not None:
            signal.signal(value, request_shutdown)

    queue_engine = create_database_engine(worker_settings.database_url)
    store = AgentPersistenceStore(create_session_factory(queue_engine))
    service = build_worker_agent_task_service(api_settings)

    def process(lease: JobLease):
        return service.execute_task(
            lease.task_id,
            recovered=(
                lease.recovered_from_expired_lease
                or lease.attempt_number > 1
            ),
            attempt_number=lease.attempt_number,
            lease=lease,
        )

    def on_retry(
        lease: JobLease,
        failure: JobFailureResult,
        error_code: str,
    ) -> None:
        if failure.available_at is None:
            raise RuntimeError("retrying Job lacks available_at")
        service.record_job_retry(
            lease.task_id,
            attempt_number=failure.attempts,
            max_attempts=failure.max_attempts,
            available_at=failure.available_at,
            error_code=error_code,
        )

    def on_failed(
        lease: JobLease,
        failure: JobFailureResult,
        error_code: str,
    ) -> None:
        del failure
        service.fail_exhausted_job(
            lease.task_id,
            error_code=error_code,
            public_message=(
                "Worker 在有限重试后仍未完成任务; 请使用 Trace ID 排查。"
            ),
        )

    def on_expired_failed(failure: ExpiredJobFailure) -> None:
        service.fail_exhausted_job(
            failure.task_id,
            error_code=failure.error_code,
            public_message=(
                "Worker 最终 Lease 已过期; 任务已在有限尝试后终止。"
            ),
        )

    worker = DurableAgentWorker(
        store=store,
        worker_id=worker_settings.worker_id,
        lease_seconds=worker_settings.worker_lease_seconds,
        heartbeat_seconds=worker_settings.worker_heartbeat_seconds,
        retry_delay_seconds=worker_settings.worker_retry_delay_seconds,
        processor=process,
        on_retry=on_retry,
        on_failed=on_failed,
        on_expired_failed=on_expired_failed,
    )
    logger.info(
        "worker ready id=%s poll=%ss lease=%ss heartbeat=%ss",
        worker_settings.worker_id,
        worker_settings.worker_poll_interval_seconds,
        worker_settings.worker_lease_seconds,
        worker_settings.worker_heartbeat_seconds,
    )

    def log_result(result: WorkerRunResult) -> None:
        if result.outcome == "IDLE":
            return
        logger.info(
            "worker outcome=%s job=%s task=%s attempt=%s error=%s",
            result.outcome,
            result.job_id,
            result.task_id,
            result.attempt_number,
            result.error_code,
        )

    try:
        worker.run_until_stopped(
            stop_requested=shutdown.is_set,
            idle_wait=shutdown.wait,
            poll_interval_seconds=(
                worker_settings.worker_poll_interval_seconds
            ),
            on_result=log_result,
        )
    finally:
        service.close()
        queue_engine.dispose()
        logger.info("worker stopped")


def main() -> None:
    try:
        serve()
    except KeyboardInterrupt:
        logging.getLogger("alphalens.worker").info("worker interrupted")


if __name__ == "__main__":
    main()
