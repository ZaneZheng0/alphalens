"""Run an isolated empty-volume Compose smoke and restart acceptance."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
from alphalens_eval import (
    load_m23_operations_report,
    require_release_execution_commit,
)

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "alphalens-final-empty-acceptance"
PORTS = {
    "WEB_PORT": "14173",
    "API_PORT": "18000",
    "POSTGRES_PORT": "15432",
    "ELASTICSEARCH_PORT": "19200",
    "MINIO_API_PORT": "19000",
    "MINIO_CONSOLE_PORT": "19001",
}
OUTPUT_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-empty-compose-acceptance-v1.json"
)
OPERATIONS_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-document-operations-acceptance-v1.json"
)
TERMINAL_TASK_STATUSES = frozenset(
    {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Start a disposable empty-volume Compose project and probe restart persistence."
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--keep", action="store_true", help="Keep the isolated stack running")
    parser.add_argument("--task-timeout-seconds", type=float, default=120.0)
    parser.add_argument(
        "--executed-on",
        help="Execution date in YYYY-MM-DD; defaults to the current local date.",
    )
    arguments = parser.parse_args()

    operations = load_m23_operations_report(OPERATIONS_PATH)
    git_commit = require_release_execution_commit(
        ROOT,
        allowed_dirty_paths={
            "data/eval/runs/m23-document-operations-acceptance-v1.json",
            "data/eval/runs/m23-empty-compose-acceptance-v1.json",
        },
    )
    _require(operations.git_commit == git_commit, "M23 operations Git identity")

    environment = os.environ.copy()
    environment.update(PORTS)
    _compose(environment, ["down", "-v", "--remove-orphans"], timeout=300)
    status = "FAILED"
    details: dict[str, Any] = {}
    try:
        _compose(
            environment,
            ["up", "-d", "--build", "migrate", "api", "worker", "web"],
            timeout=1800,
        )
        _wait_http("http://127.0.0.1:18000/api/v1/health/ready", arguments.task_timeout_seconds)
        _wait_http("http://127.0.0.1:14173", arguments.task_timeout_seconds)
        compose_ps = _compose(
            environment,
            ["ps", "-a"],
            timeout=120,
            check=False,
        )
        _require("migrate" in compose_ps.stdout, "migrate service appears")
        _require(
            "Exited (0)" in compose_ps.stdout or "exited (0)" in compose_ps.stdout,
            "migration exited successfully",
        )

        with httpx.Client(base_url="http://127.0.0.1:18000", timeout=30) as client:
            ready_before = _get_json(client, "/api/v1/health/ready")
            created = client.post(
                "/api/v1/research/tasks",
                headers={"Idempotency-Key": f"m23-empty-{uuid4().hex}"},
                json={
                    "query": "Should I buy Apple stock based on its filings?",
                    "filters": {"companyCodes": ["AAPL"]},
                    "mode": "user",
                },
            )
            created.raise_for_status()
            created_payload = _mapping(created.json())
            task_id = _string(created_payload, "taskId")
            before_restart = _get_json(client, f"/api/v1/research/tasks/{task_id}")

        _compose(environment, ["restart", "api", "worker"], timeout=300)
        _wait_http("http://127.0.0.1:18000/api/v1/health/ready", arguments.task_timeout_seconds)

        with httpx.Client(base_url="http://127.0.0.1:18000", timeout=30) as client:
            after_restart = _wait_for_task(
                client,
                task_id=task_id,
                timeout_seconds=arguments.task_timeout_seconds,
            )
            _require(after_restart.get("taskId") == task_id, "task identity after restart")
            _require(
                after_restart.get("status") in TERMINAL_TASK_STATUSES,
                "restart task reaches a terminal state",
            )
            ready_after = _get_json(client, "/api/v1/health/ready")

        status = "M23_EMPTY_COMPOSE_ACCEPTED"
        details = {
            "project": PROJECT,
            "ports": PORTS,
            "migration": "EXITED_0",
            "api_ready_before_restart": ready_before.get("status"),
            "task_id": task_id,
            "task_status_before_restart": before_restart.get("status"),
            "task_status_after_restart": after_restart.get("status"),
            "api_ready_after_restart": ready_after.get("status"),
            "runtime_network_access": False,
            "production_approved": False,
        }
    finally:
        if not arguments.keep:
            _compose(environment, ["down", "-v", "--remove-orphans"], timeout=300)

    report = {
        "schema_version": "1.0",
        "report_id": "m23_empty_compose_acceptance",
        "report_version": "m23_empty_compose_acceptance_v1",
        "executed_on": _execution_date(arguments.executed_on).isoformat(),
        "git_commit": git_commit,
        "status": status,
        "details": details,
        "production_approved": False,
        "limitations": [
            (
                "The isolated smoke uses a bounded refusal-route task to prove durable "
                "state across API/Worker restart; it does not claim final-index quality "
                "on a fresh Elasticsearch volume."
            ),
            "Compose acceptance is local single-node evidence, not a production deployment or SLA.",
        ],
    }
    payload = (
        json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
    if arguments.write:
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        if OUTPUT_PATH.is_file() and OUTPUT_PATH.read_bytes() != payload:
            raise RuntimeError(f"Existing empty Compose report conflicts with {OUTPUT_PATH}")
        if not OUTPUT_PATH.is_file():
            OUTPUT_PATH.write_bytes(payload)
    print(payload.decode("utf-8"), end="")
    if status != "M23_EMPTY_COMPOSE_ACCEPTED":
        raise SystemExit(1)


def _compose(
    environment: dict[str, str],
    arguments: list[str],
    *,
    timeout: float,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["docker", "compose", "-p", PROJECT, *arguments],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(
            f"isolated Compose command failed: {' '.join(arguments)}\n{result.stderr}"
        )
    return result


def _wait_http(url: str, timeout_seconds: float) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            response = httpx.get(url, timeout=5)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        if time.monotonic() >= deadline:
            raise TimeoutError(f"HTTP endpoint did not become ready: {url}")
        time.sleep(2)


def _wait_for_task(
    client: httpx.Client,
    *,
    task_id: str,
    timeout_seconds: float,
) -> Mapping[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    while True:
        snapshot = _get_json(client, f"/api/v1/research/tasks/{task_id}")
        if snapshot.get("status") in TERMINAL_TASK_STATUSES:
            return snapshot
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Task did not finish after restart: {task_id}")
        time.sleep(1)


def _get_json(client: httpx.Client, path: str) -> Mapping[str, Any]:
    response = client.get(path)
    response.raise_for_status()
    return _mapping(response.json())


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast(Mapping[str, Any], value)


def _string(value: Mapping[str, Any], key: str) -> str:
    nested = value.get(key)
    if not isinstance(nested, str) or not nested:
        raise TypeError(f"Expected non-empty string field {key}")
    return nested


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M23 empty Compose acceptance failed: {label}")


def _execution_date(value: str | None) -> date:
    if value is None:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise SystemExit("--executed-on must use YYYY-MM-DD") from error


if __name__ == "__main__":
    main()
