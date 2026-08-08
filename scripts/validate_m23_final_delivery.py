"""Validate M23 operations, delivery artifacts, and live product boundaries."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_core.final_corpus import parse_final_corpus_manifest_bytes
from alphalens_eval import (
    load_m23_operations_report,
    load_performance_report,
    load_security_report,
    load_unified_eval_report,
)

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
UNIFIED_PATH = ROOT / "data" / "eval" / "runs" / "unified-eval-v1.json"
PERFORMANCE_PATH = (
    ROOT / "data" / "eval" / "runs" / "m22-performance-acceptance-v1.json"
)
SECURITY_PATH = ROOT / "data" / "eval" / "runs" / "m22-security-acceptance-v1.json"
OPERATIONS_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-document-operations-acceptance-v1.json"
)
EMPTY_COMPOSE_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-empty-compose-acceptance-v1.json"
)
BROWSER_PATH = ROOT / "data" / "eval" / "runs" / "m23-browser-acceptance-v1.json"
OPENAPI_PATH = ROOT / "packages" / "typescript" / "api-client" / "openapi.json"
SCHEMA_PATH = ROOT / "packages" / "typescript" / "api-client" / "src" / "schema.d.ts"

REQUIRED_DELIVERY_FILES = (
    ROOT / "docs" / "architecture" / "AlphaLens-system-architecture.md",
    ROOT / "docs" / "delivery" / "SETUP-AND-TROUBLESHOOTING.md",
    ROOT / "docs" / "delivery" / "DEMO-SCRIPT-AND-VIDEO-PLAN.md",
    ROOT / "docs" / "delivery" / "VERIFIED-PROJECT-HIGHLIGHTS.md",
    ROOT / "docs" / "delivery" / "TECHNICAL-DESIGN-QA.md",
    ROOT / "docs" / "delivery" / "CAPABILITY-AND-NON-CLAIM-LEDGER.md",
    ROOT / "docs" / "delivery" / "FINAL-ACCEPTANCE-MATRIX.md",
    ROOT / "docs" / "eval" / "M23-final-delivery.md",
    ROOT / "docs" / "eval" / "M22-final-retrieval.md",
    ROOT / "docs" / "eval" / "M22-unified-acceptance.md",
    ROOT / "docs" / "adr" / "ADR-0023-unified-eval-and-local-security-gate.md",
    ROOT / "docs" / "adr" / "ADR-0024-typed-document-operations-and-explicit-cli.md",
    ROOT / "docs" / "adr" / "ADR-0027-separate-retrieval-and-release-execution-identities.md",
    ROOT / "docs" / "adr" / "ADR-0028-m23-release-and-browser-acceptance-identity.md",
    ROOT / "docs" / "STATUS.md",
    ROOT / "README.md",
)


def main() -> None:
    corpus = parse_final_corpus_manifest_bytes(CORPUS_PATH.read_bytes())
    unified = load_unified_eval_report(UNIFIED_PATH)
    performance = load_performance_report(PERFORMANCE_PATH)
    security = load_security_report(SECURITY_PATH)
    operations = load_m23_operations_report(OPERATIONS_PATH)

    _require(len(corpus.documents) == 123, "final corpus document count")
    _require(operations.corpus_fingerprint == corpus.fingerprint, "corpus identity")
    _require(len(unified.cases) == 200, "Unified Case count")
    _require(unified.final_holdback_executed, "sealed final holdback execution")
    _require(unified.thresholds_frozen_before_final, "pre-final threshold freeze")
    _require(
        unified.git_commit == performance.git_commit == security.git_commit,
        "M22 engineering Git identity",
    )
    _require(operations.git_commit != "", "M23 release Git identity")
    _require(not unified.production_approved, "Unified production non-approval")
    _require(not performance.production_approved, "performance non-approval")
    _require(not security.production_approved, "security non-approval")
    _require(not operations.production_approved, "operations non-approval")

    delivery_files = _validate_delivery_files()
    empty_compose = _validate_empty_compose_report(
        expected_git_commit=operations.git_commit
    )
    browser = _validate_browser_report(expected_git_commit=operations.git_commit)
    openapi = _validate_openapi_stability()
    live_api = _validate_live_api(operations)
    compose = _validate_compose_config()

    print(
        json.dumps(
            {
                "status": "M23_FINAL_DELIVERY_VALID",
                "m22_release_git_commit": unified.git_commit,
                "m23_release_git_commit": operations.git_commit,
                "corpus_fingerprint": corpus.fingerprint,
                "unified_run_id": unified.run_id,
                "operations_report_fingerprint": operations.fingerprint,
                "document_count": len(corpus.documents),
                "case_count": len(unified.cases),
                "operation_count": len(operations.operations),
                "delivery_files": delivery_files,
                "empty_compose": empty_compose,
                "browser": browser,
                "openapi": openapi,
                "live_api": live_api,
                "compose": compose,
                "real_answer_model_executed": False,
                "real_vlm_executed": False,
                "production_sla_claimed": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _validate_delivery_files() -> dict[str, str]:
    values: dict[str, str] = {}
    for path in REQUIRED_DELIVERY_FILES:
        _require(path.is_file() and path.stat().st_size >= 256, f"delivery file {path}")
        values[path.relative_to(ROOT).as_posix()] = _sha256(path.read_bytes())
    return values


def _validate_empty_compose_report(
    *,
    expected_git_commit: str,
) -> Mapping[str, Any]:
    payload = EMPTY_COMPOSE_PATH.read_bytes()
    value = _mapping(json.loads(payload))
    canonical = (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")
    _require(payload == canonical, "empty Compose canonical bytes")
    _require(value.get("status") == "M23_EMPTY_COMPOSE_ACCEPTED", "empty Compose")
    _require(
        value.get("git_commit") == expected_git_commit,
        "empty Compose Git identity",
    )
    _require(value.get("production_approved") is False, "empty Compose non-approval")
    details = _mapping(value.get("details"))
    _require(
        details.get("project") == "alphalens-final-empty-acceptance",
        "isolated Compose project",
    )
    _require(details.get("migration") == "EXITED_0", "isolated migration")
    _require(
        details.get("task_status_after_restart")
        in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"},
        "isolated restart terminal task",
    )
    return {
        "report_sha256": _sha256(payload),
        "project": details.get("project"),
        "migration": details.get("migration"),
        "task_status_after_restart": details.get("task_status_after_restart"),
    }


def _validate_browser_report(*, expected_git_commit: str) -> Mapping[str, Any]:
    payload = BROWSER_PATH.read_bytes()
    value = _mapping(json.loads(payload))
    canonical = (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")
    _require(payload == canonical, "browser acceptance canonical bytes")
    _require(value.get("status") == "M23_BROWSER_ACCEPTED", "browser acceptance")
    _require(value.get("git_commit") == expected_git_commit, "browser Git identity")
    _require(value.get("all_routes_passed") is True, "browser aggregate status")
    _require(value.get("production_approved") is False, "browser non-approval")
    observations = tuple(
        _mapping(item) for item in _sequence(value.get("observations"))
    )
    _require(len(observations) >= 14, "browser observation count")
    routes = tuple(_string(item, "route") for item in observations)
    for required in (
        "/research",
        "/corrections",
        "/multimodal",
        "/foundation",
        "/eval",
        "/operations",
    ):
        _require(any(route.startswith(required) for route in routes), f"browser {required}")
    _require(any(route.startswith("/tasks/") for route in routes), "browser Task route")
    widths = tuple(_integer(item, "viewport_width") for item in observations)
    _require(any(width >= 1200 for width in widths), "desktop browser viewport")
    _require(390 in widths, "390px browser viewport")
    for required in (
        "/research",
        "/tasks/",
        "/corrections",
        "/multimodal",
        "/foundation",
        "/eval",
        "/operations",
    ):
        matching_widths = {
            _integer(item, "viewport_width")
            for item in observations
            if (
                _string(item, "route").startswith(required)
                if required == "/tasks/"
                else _string(item, "route") == required
            )
        }
        _require(390 in matching_widths, f"browser mobile {required}")
        _require(
            any(width >= 1200 for width in matching_widths),
            f"browser desktop {required}",
        )
    _require(
        all(item.get("horizontal_overflow") is False for item in observations),
        "browser horizontal overflow",
    )
    _require(
        all(_integer(item, "console_error_count") == 0 for item in observations),
        "browser console errors",
    )
    _require(
        all(item.get("api_connected") is True for item in observations),
        "browser API connectivity",
    )
    return {
        "report_sha256": _sha256(payload),
        "observation_count": len(observations),
        "desktop_observed": any(width >= 1200 for width in widths),
        "mobile_390_observed": 390 in widths,
        "console_error_count": sum(
            _integer(item, "console_error_count") for item in observations
        ),
    }


def _validate_openapi_stability() -> dict[str, str]:
    original_openapi = OPENAPI_PATH.read_bytes()
    original_schema = SCHEMA_PATH.read_bytes()
    first = _regenerate_contracts()
    second = _regenerate_contracts()
    _require(first == second, "OpenAPI double-generation stability")
    _require(first[0] == original_openapi, "committed OpenAPI freshness")
    _require(first[1] == original_schema, "committed TypeScript schema freshness")
    return {
        "openapi_sha256": _sha256(first[0]),
        "typescript_schema_sha256": _sha256(first[1]),
        "double_generation": "BYTE_STABLE",
    }


def _regenerate_contracts() -> tuple[bytes, bytes]:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "export_openapi.py")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    pnpm = shutil.which("pnpm")
    _require(pnpm is not None, "pnpm executable")
    assert pnpm is not None
    subprocess.run(
        [pnpm, "generate:api-client"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    return OPENAPI_PATH.read_bytes(), SCHEMA_PATH.read_bytes()


def _validate_live_api(operations_report: object) -> dict[str, object]:
    from alphalens_eval import M23OperationsAcceptanceReport

    operations = cast(M23OperationsAcceptanceReport, operations_report)
    local_env = _local_env()
    admin_password = os.getenv(
        "ALPHALENS_LOCAL_ADMIN_PASSWORD",
        local_env.get("ALPHALENS_LOCAL_ADMIN_PASSWORD", ""),
    )
    _require(bool(admin_password), "configured local Admin password")
    base_url = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=base_url, timeout=180) as guest:
        ready = guest.get("/api/v1/health/ready")
        ready.raise_for_status()
        denied = guest.get("/api/v1/operations/documents?limit=1")
        _require(denied.status_code == 403, "live Guest operations isolation")

    with httpx.Client(base_url=base_url, timeout=180) as admin:
        login = admin.post(
            "/api/v1/auth/admin-session",
            json={"password": admin_password},
        )
        login.raise_for_status()
        boundary = _get_json(admin, "/api/v1/operations/documents/boundary")
        inventory = _get_json(admin, "/api/v1/operations/documents?limit=200")
        detail = _get_json(
            admin,
            f"/api/v1/operations/documents/{operations.selected_document_id}",
        )
        history = _get_json(
            admin,
            (
                "/api/v1/operations/history?document_id="
                f"{operations.selected_document_id}&limit=100"
            ),
        )

    _require(
        boundary.get("status") == "DOCUMENT_OPERATIONS_BOUNDARY_READY",
        "live operations boundary",
    )
    _require(inventory.get("totalDocumentCount") == 123, "live inventory count")
    ledger = _mapping(detail.get("artifactLedger"))
    _require(ledger.get("completePipelineVerified") is True, "live artifact ledger")
    history_by_id = {
        _string(_mapping(value), "operationId"): _mapping(value)
        for value in _sequence(history.get("operations"))
    }
    for expected in operations.operations:
        actual = history_by_id.get(expected.operation_id)
        _require(actual is not None, f"live operation {expected.operation_id}")
        assert actual is not None
        _require(actual.get("status") == expected.status, f"status {expected.action}")
        _require(actual.get("action") == expected.action, f"action {expected.action}")
        _require(
            actual.get("failureCode") == expected.failure_code,
            f"failure code {expected.action}",
        )
    return {
        "ready_status": "READY",
        "guest_status": denied.status_code,
        "boundary_status": boundary.get("status"),
        "document_count": inventory.get("totalDocumentCount"),
        "selected_document": operations.selected_document_id,
        "complete_pipeline_verified": ledger.get("completePipelineVerified"),
        "accepted_operation_count": len(operations.operations),
    }


def _validate_compose_config() -> str:
    result = subprocess.run(
        ["docker", "compose", "config", "--quiet"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    _require(result.returncode == 0, "Docker Compose configuration")
    return "VALID"


def _get_json(client: httpx.Client, path: str) -> Mapping[str, Any]:
    response = client.get(path)
    response.raise_for_status()
    return _mapping(response.json())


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


def _integer(value: Mapping[str, Any], key: str) -> int:
    nested = value.get(key)
    if not isinstance(nested, int) or isinstance(nested, bool):
        raise TypeError(f"Expected integer field {key}")
    return nested


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M23 final-delivery validation failed: {label}")


if __name__ == "__main__":
    main()
