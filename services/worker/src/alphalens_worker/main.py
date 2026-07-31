"""Bootstrap worker process.

M0 intentionally does not claim jobs or execute RAG business workflows.
"""

import asyncio
import logging
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from alphalens_worker.settings import get_worker_settings


class WorkerHeartbeat(BaseModel):
    """Observable bootstrap state for the worker process."""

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


async def serve() -> None:
    """Keep the worker process alive until it receives cancellation."""

    settings = get_worker_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger("alphalens.worker")

    while True:
        logger.info("worker heartbeat %s", build_heartbeat().model_dump_json())
        await asyncio.sleep(settings.worker_poll_interval_seconds)


def main() -> None:
    try:
        asyncio.run(serve())
    except KeyboardInterrupt:
        logging.getLogger("alphalens.worker").info("worker stopped")


if __name__ == "__main__":
    main()
