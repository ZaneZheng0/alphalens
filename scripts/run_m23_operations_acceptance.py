"""Run live M23 typed document-operation acceptance against local Compose."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_eval import (
    M23ArtifactStatus,
    M23OperationAction,
    M23OperationOutcome,
    M23OperationsAcceptanceReport,
    canonical_m23_operations_report_bytes,
    load_performance_report,
    load_security_report,
    load_unified_eval_report,
    require_release_execution_commit,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-document-operations-acceptance-v1.json"
)
UNIFIED_PATH = ROOT / "data" / "eval" / "runs" / "unified-eval-v1.json"
PERFORMANCE_PATH = (
    ROOT / "data" / "eval" / "runs" / "m22-performance-acceptance-v1.json"
)
SECURITY_PATH = ROOT / "data" / "eval" / "runs" / "m22-security-acceptance-v1.json"
DOCUMENT_ID = "document_apple_2025_q3_10q"
CLI_ACTIONS: tuple[M23OperationAction, ...] = (
    "REPARSE",
    "RECHUNK",
    "REEMBED",
    "REINDEX",
)
ALL_ACTIONS: tuple[M23OperationAction, ...] = (
    "VERIFY_PIPELINE",
    *CLI_ACTIONS,
    "DELETE",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Execute and record the bounded M23 operations acceptance."
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--executed-on",
        help="Execution date in YYYY-MM-DD; defaults to the current local date.",
    )
    arguments = parser.parse_args()

    git_commit = require_release_execution_commit(
        ROOT,
        allowed_dirty_paths={
            "data/eval/runs/m23-document-operations-acceptance-v1.json"
        },
    )
    _validate_m22_upstream()
    local_env = _local_env()
    admin_password = os.getenv(
        "ALPHALENS_LOCAL_ADMIN_PASSWORD",
        local_env.get("ALPHALENS_LOCAL_ADMIN_PASSWORD", ""),
    )
    _require(bool(admin_password), "configured local Admin password")
    base_url = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    timeout = httpx.Timeout(180)

    with httpx.Client(base_url=base_url, timeout=timeout) as guest:
        ready = guest.get("/api/v1/health/ready")
        ready.raise_for_status()
        denied = guest.get("/api/v1/operations/documents?limit=1")
        _require(denied.status_code == 403, "Guest operations isolation")

    with httpx.Client(base_url=base_url, timeout=timeout) as admin:
        login = admin.post(
            "/api/v1/auth/admin-session",
            json={"password": admin_password},
        )
        login.raise_for_status()
        csrf_token = _string(_mapping(login.json()), "csrfToken")

        boundary = _get_json(admin, "/api/v1/operations/documents/boundary")
        _require(
            boundary.get("status") == "DOCUMENT_OPERATIONS_BOUNDARY_READY",
            "operations boundary status",
        )
        _require(boundary.get("arbitraryExecutionEnabled") is False, "arbitrary execution")
        _require(boundary.get("runtimeNetworkAccess") is False, "runtime network")
        _require(
            boundary.get("immutableSourceDeleteAllowed") is False,
            "immutable source delete boundary",
        )

        inventory = _get_json(admin, "/api/v1/operations/documents?limit=200")
        _require(inventory.get("totalDocumentCount") == 123, "inventory count")
        _require(inventory.get("filteredDocumentCount") == 123, "inventory coverage")
        _require(
            any(
                _mapping(value).get("documentId") == DOCUMENT_ID
                for value in _sequence(inventory.get("documents"))
            ),
            "selected operation document",
        )
        detail = _get_json(admin, f"/api/v1/operations/documents/{DOCUMENT_ID}")
        ledger = _mapping(detail.get("artifactLedger"))
        _require(ledger.get("completePipelineVerified") is True, "complete pipeline")

        missing_csrf = admin.post(
            f"/api/v1/operations/documents/{DOCUMENT_ID}/actions",
            headers={"Idempotency-Key": f"m23-csrf-{git_commit[:16]}"},
            json={"action": "REPARSE"},
        )
        _require(missing_csrf.status_code == 403, "CSRF mutation boundary")

        arbitrary_field = admin.post(
            f"/api/v1/operations/documents/{DOCUMENT_ID}/actions",
            headers={
                "Idempotency-Key": f"m23-extra-field-{git_commit[:16]}",
                "X-CSRF-Token": csrf_token,
            },
            json={"action": "REPARSE", "command": "python -c arbitrary"},
        )
        _require(arbitrary_field.status_code == 422, "arbitrary request field boundary")

        outcomes = tuple(
            _run_action(
                admin,
                action=action,
                csrf_token=csrf_token,
                git_commit=git_commit,
            )
            for action in ALL_ACTIONS
        )

    report = M23OperationsAcceptanceReport(
        schema_version="1.0",
        report_id="m23_document_operations_acceptance",
        report_version="m23_document_operations_acceptance_v1",
        status="M23_DOCUMENT_OPERATIONS_ACCEPTED",
        executed_on=_execution_date(arguments.executed_on),
        git_commit=git_commit,
        corpus_fingerprint=_string(inventory, "corpusFingerprint"),
        selected_document_id=DOCUMENT_ID,
        total_document_count=123,
        boundary_status="DOCUMENT_OPERATIONS_BOUNDARY_READY",
        guest_read_status=403,
        missing_csrf_status=403,
        arbitrary_field_status=422,
        operations=outcomes,
        all_operations_accepted=True,
        arbitrary_execution_enabled=False,
        runtime_network_access=False,
        immutable_source_delete_allowed=False,
        production_approved=False,
        limitations=(
            (
                "The Admin session and operation runner are local-development controls, "
                "not enterprise IAM or a distributed scheduler."
            ),
            (
                "Re-embed and reindex verify the frozen selected-Qwen corpus identity; "
                "they do not approve a new model or index policy."
            ),
        ),
    )
    payload = canonical_m23_operations_report_bytes(report)
    if arguments.write:
        _write_or_verify(OUTPUT_PATH, payload)
    print(payload.decode("utf-8"), end="")


def _run_action(
    client: httpx.Client,
    *,
    action: M23OperationAction,
    csrf_token: str,
    git_commit: str,
) -> M23OperationOutcome:
    key = f"m23-final-{action.lower().replace('_', '-')}-{git_commit[:16]}"
    created = _post_operation(client, action=action, csrf_token=csrf_token, key=key)
    operation_id = _string(created, "operationId")
    created_cli_required = _boolean(created, "cliRequired")
    cli_payload: Mapping[str, Any] | None = None

    if action in CLI_ACTIONS:
        _require(created.get("status") == "QUEUED", f"{action} queued status")
        _require(created_cli_required, f"{action} CLI requirement")
        cli_payload = _execute_cli(operation_id)

    history = _get_json(
        client,
        f"/api/v1/operations/history?document_id={DOCUMENT_ID}&limit=100",
    )
    completed = next(
        (
            _mapping(value)
            for value in _sequence(history.get("operations"))
            if _mapping(value).get("operationId") == operation_id
        ),
        None,
    )
    _require(completed is not None, f"{action} operation history")
    assert completed is not None

    duplicate = _post_operation(client, action=action, csrf_token=csrf_token, key=key)
    idempotency_verified = duplicate.get("operationId") == operation_id
    _require(idempotency_verified, f"{action} idempotency")

    artifact_status: M23ArtifactStatus | None = None
    artifact_fingerprint: str | None = None
    if cli_payload is not None:
        artifact_status = cast(M23ArtifactStatus, _string(cli_payload, "artifact_status"))
        artifact_fingerprint = _string(cli_payload, "artifact_fingerprint")

    return M23OperationOutcome.model_validate(
        {
            "action": action,
            "operation_id": operation_id,
            "document_id": _string(completed, "documentId"),
            "status": _string(completed, "status"),
            "stage": _string(completed, "stage"),
            "execution_mode": _string(completed, "executionMode"),
            "cli_required": created_cli_required,
            "failure_code": completed.get("failureCode"),
            "artifact_status": artifact_status,
            "artifact_fingerprint": artifact_fingerprint,
            "idempotency_verified": idempotency_verified,
            "arbitrary_execution_enabled": False,
            "runtime_network_access": _boolean(completed, "runtimeNetworkAccess"),
            "destructive_source_delete_performed": _boolean(
                completed,
                "destructiveSourceDeletePerformed",
            ),
        }
    )


def _post_operation(
    client: httpx.Client,
    *,
    action: M23OperationAction,
    csrf_token: str,
    key: str,
) -> Mapping[str, Any]:
    response = client.post(
        f"/api/v1/operations/documents/{DOCUMENT_ID}/actions",
        headers={"Idempotency-Key": key, "X-CSRF-Token": csrf_token},
        json={"action": action},
    )
    response.raise_for_status()
    return _mapping(response.json())


def _execute_cli(operation_id: str) -> Mapping[str, Any]:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run_m23_document_operation.py"),
            "--operation-id",
            operation_id,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=7200,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"M23 CLI operation {operation_id} failed with exit code {result.returncode}: "
            f"{result.stderr.strip()}"
        )
    return _mapping(json.loads(result.stdout))


def _get_json(client: httpx.Client, path: str) -> Mapping[str, Any]:
    response = client.get(path)
    response.raise_for_status()
    return _mapping(response.json())


def _validate_m22_upstream() -> None:
    unified = load_unified_eval_report(UNIFIED_PATH)
    performance = load_performance_report(PERFORMANCE_PATH)
    security = load_security_report(SECURITY_PATH)
    _require(
        unified.git_commit == performance.git_commit == security.git_commit,
        "accepted M22 release identity",
    )
    _require(len(unified.cases) == 200, "accepted M22 Unified Case coverage")
    _require(performance.all_measurements_successful, "accepted M22 performance")
    _require(performance.all_recovery_probes_passed, "accepted M22 recovery")
    _require(security.all_cases_passed, "accepted M22 security")
    _require(not unified.production_approved, "M22 production non-approval")


def _local_env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _execution_date(value: str | None) -> date:
    if value is None:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise SystemExit("--executed-on must use YYYY-MM-DD") from error


def _write_or_verify(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        if path.read_bytes() != payload:
            raise RuntimeError(f"Existing immutable M23 Report conflicts with {path}")
        return
    path.write_bytes(payload)


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast(Mapping[str, Any], value)


def _sequence(value: object) -> tuple[object, ...]:
    if isinstance(value, list):
        return tuple(cast(list[object], value))
    if isinstance(value, tuple):
        return cast(tuple[object, ...], value)
    raise TypeError("Expected a JSON array")


def _string(value: Mapping[str, Any], key: str) -> str:
    nested = value.get(key)
    if not isinstance(nested, str) or not nested:
        raise TypeError(f"Expected non-empty string field {key}")
    return nested


def _boolean(value: Mapping[str, Any], key: str) -> bool:
    nested = value.get(key)
    if not isinstance(nested, bool):
        raise TypeError(f"Expected boolean field {key}")
    return nested


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M23 operations acceptance failed: {label}")


if __name__ == "__main__":
    main()
