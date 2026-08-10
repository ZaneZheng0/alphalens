"""Validate one real PostgreSQL + Worker M17 execution end to end."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from queue import Empty, Queue
from threading import Event, Thread
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from alphalens_api.agent.schemas import AgentTaskSnapshot
from alphalens_api.database import create_database_engine
from sqlalchemy import text

_TERMINAL = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
_M17_SCHEMA_REVISION = "0001_durable_tasks_jobs"
_ALLOWED_FORWARD_SCHEMA_REVISIONS = {
    _M17_SCHEMA_REVISION,
    "0002_research_sql_market",
}


def main() -> None:
    api_url = os.getenv("ALPHALENS_API_URL", "http://127.0.0.1:8000").rstrip("/")
    database_url = os.getenv(
        "ALPHALENS_DATABASE_URL",
        "postgresql+psycopg://alphalens:change-me@127.0.0.1:5432/alphalens",
    )
    task_id = os.getenv("ALPHALENS_M17_TASK_ID") or _create_task(api_url)
    snapshot = _wait_for_terminal(api_url, task_id)
    _validate_snapshot(snapshot)
    replay = _read_sse(api_url, task_id)
    events = [event.model_dump(mode="json", by_alias=True) for event in snapshot.events]
    if replay != events:
        raise AssertionError("durable SSE replay differs from the Task Snapshot")
    database = _validate_database(database_url, task_id, snapshot)
    print(
        json.dumps(
            {
                "status": "PASS",
                "task_id": task_id,
                "task_status": snapshot.status,
                "job": (
                    snapshot.job.model_dump(mode="json", by_alias=True)
                    if snapshot.job is not None
                    else None
                ),
                "event_count": len(events),
                "citation_count": len(snapshot.citations),
                "database": database,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )


def _create_task(api_url: str) -> str:
    payload = {
        "query": (
            "As of 2024-08-28 calculate NVIDIA share repurchase event "
            "return versus SPY for two trading days."
        ),
        "filters": {"companyCodes": ["NVDA"]},
        "mode": "user",
    }
    result = _json_request(
        f"{api_url}/api/v1/research/tasks",
        method="POST",
        payload=payload,
        headers={"Idempotency-Key": f"m17-validator-{uuid4().hex}"},
    )
    task_id = result.get("taskId")
    if not isinstance(task_id, str):
        raise AssertionError("Task create response lacks taskId")
    return task_id


def _wait_for_terminal(api_url: str, task_id: str) -> AgentTaskSnapshot:
    deadline = time.monotonic() + 180
    stop = Event()
    failures: Queue[str] = Queue()
    readers = tuple(
        Thread(
            target=_poll_snapshot_reader,
            args=(api_url, task_id, stop, failures),
            name=f"m17-snapshot-reader-{index}",
            daemon=True,
        )
        for index in range(6)
    )
    for reader in readers:
        reader.start()
    terminal: AgentTaskSnapshot | None = None
    try:
        while time.monotonic() < deadline:
            failure = _next_failure(failures)
            if failure is not None:
                raise AssertionError(f"concurrent Task Snapshot read failed: {failure}")
            snapshot = _read_snapshot(api_url, task_id)
            job_status = snapshot.job.status if snapshot.job is not None else None
            if snapshot.status in _TERMINAL and job_status in {
                "COMPLETED",
                "FAILED",
                "CANCELLED",
            }:
                terminal = snapshot
                break
            time.sleep(0.05)
    finally:
        stop.set()
        for reader in readers:
            reader.join(timeout=5)
    failure = _next_failure(failures)
    if failure is not None:
        raise AssertionError(f"concurrent Task Snapshot read failed: {failure}")
    if terminal is None:
        raise AssertionError("M17 Task did not reach a stable terminal state")
    return terminal


def _poll_snapshot_reader(
    api_url: str,
    task_id: str,
    stop: Event,
    failures: Queue[str],
) -> None:
    while not stop.wait(0.005):
        try:
            _read_snapshot(api_url, task_id)
        except Exception as error:
            failures.put(f"{type(error).__name__}: {error}")
            stop.set()
            return


def _read_snapshot(api_url: str, task_id: str) -> AgentTaskSnapshot:
    return AgentTaskSnapshot.model_validate(
        _json_request(f"{api_url}/api/v1/research/tasks/{task_id}")
    )


def _next_failure(failures: Queue[str]) -> str | None:
    try:
        return failures.get_nowait()
    except Empty:
        return None


def _validate_snapshot(snapshot: AgentTaskSnapshot) -> None:
    if snapshot.status != "COMPLETED":
        raise AssertionError(f"Task did not complete: {snapshot.status}")
    if snapshot.task_store != "postgresql_job_table_v1":
        raise AssertionError("Task did not use the PostgreSQL store")
    if not snapshot.capability_boundary.durable_restart_recovery:
        raise AssertionError("durable restart recovery is not disclosed")
    job = snapshot.job
    if job is None or job.status != "COMPLETED":
        raise AssertionError("durable Job is not completed")
    if not 1 <= job.attempts <= 3:
        raise AssertionError("Job attempts are outside the bounded policy")
    events = snapshot.events
    if not events:
        raise AssertionError("Task has no durable events")
    sequences = [event.sequence for event in events]
    if sequences != list(range(1, len(events) + 1)):
        raise AssertionError("Task Event sequence is not contiguous")
    event_ids = [event.event_id for event in events]
    if len(event_ids) != len(set(event_ids)):
        raise AssertionError("Task Event IDs are not unique")
    tool_calls = snapshot.tool_calls
    if len(tool_calls) != 4:
        raise AssertionError("Task does not expose the fixed four Tool Calls")
    for call in tool_calls:
        if call.status != "COMPLETED":
            raise AssertionError("one Tool Call is not completed")
        if not 0 <= call.retry_count <= 2:
            raise AssertionError("Tool retry count is outside the bound")
    if snapshot.result is None or snapshot.result.outcome != "ANSWER_COMPLETED":
        raise AssertionError("validated Answer outcome is missing")
    if len(snapshot.citations) != 6:
        raise AssertionError("validated Citation ledger is incomplete")


def _read_sse(api_url: str, task_id: str) -> list[dict[str, Any]]:
    request = Request(
        f"{api_url}/api/v1/research/tasks/{task_id}/events?after_sequence=0",
        headers={"Accept": "text/event-stream"},
    )
    with urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return [
        cast(dict[str, Any], json.loads(line.removeprefix("data: ")))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


def _validate_database(
    database_url: str,
    task_id: str,
    snapshot: AgentTaskSnapshot,
) -> dict[str, Any]:
    engine = create_database_engine(database_url)
    try:
        with engine.connect() as connection:
            revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
            row = (
                connection.execute(
                    text(
                        """
                    SELECT r.latest_event_sequence,
                           j.status,
                           j.attempts,
                           j.max_attempts,
                           j.locked_by,
                           j.lease_token,
                           (SELECT count(*) FROM task_events e
                             WHERE e.task_id = r.task_id) AS event_count,
                           (SELECT count(*) FROM agent_tool_calls t
                             WHERE t.task_id = r.task_id
                               AND t.status = 'COMPLETED') AS completed_tools,
                           (SELECT count(*) FROM job_attempts a
                             WHERE a.job_id = j.job_id) AS attempt_count
                      FROM research_tasks r
                      JOIN jobs j ON j.task_id = r.task_id
                     WHERE r.task_id = :task_id
                    """
                    ),
                    {"task_id": task_id},
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    if revision not in _ALLOWED_FORWARD_SCHEMA_REVISIONS:
        raise AssertionError(
            "database revision is not the M17 schema or an audited forward "
            f"revision: {revision}"
        )
    expected_events = len(snapshot.events)
    if row["latest_event_sequence"] != expected_events:
        raise AssertionError("Task latest sequence differs from Snapshot")
    if row["event_count"] != expected_events:
        raise AssertionError("durable Event row count differs from Snapshot")
    if row["status"] != "COMPLETED" or row["completed_tools"] != 4:
        raise AssertionError("database Task/Tool terminal projection is incomplete")
    if row["attempt_count"] != row["attempts"]:
        raise AssertionError("Job attempt ledger count drifted")
    if row["locked_by"] is not None or row["lease_token"] is not None:
        raise AssertionError("completed Job retained a live lease")
    return {
        "alembic_revision": revision,
        "events": row["event_count"],
        "completed_tools": row["completed_tools"],
        "attempts": row["attempts"],
        "max_attempts": row["max_attempts"],
    }


def _json_request(
    url: str,
    *,
    method: str = "GET",
    payload: Mapping[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request_headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        request_headers["Content-Type"] = "application/json"
    request = Request(
        url,
        data=body,
        headers=request_headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            value = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise AssertionError(f"HTTP {error.code} for {method} {url}: {detail}") from error
    if not isinstance(value, dict):
        raise AssertionError(f"expected JSON object from {url}")
    return cast(dict[str, Any], value)


if __name__ == "__main__":
    main()
