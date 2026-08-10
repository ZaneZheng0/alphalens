"""Measure local M22 latency, recovery, provider, token, and cost evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import httpx
from alphalens_api.agent.persistence import AgentPersistenceStore, JobRow
from alphalens_api.database import create_database_engine, create_session_factory
from alphalens_api.research.fixture import SUPPORTED_QUERY as RESEARCH_FIXTURE_QUERY
from alphalens_eval import (
    LocalRuntimeIdentity,
    PerformanceAcceptanceReport,
    ProviderCostLedgerEntry,
    RecoveryProbe,
    build_latency_measurement,
    canonical_performance_report_bytes,
    load_unified_eval_report,
    require_release_execution_commit,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "data" / "eval" / "runs" / "m22-performance-acceptance-v1.json"
UNIFIED_EVAL_PATH = ROOT / "data" / "eval" / "runs" / "unified-eval-v1.json"
DEFAULT_API_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_ELASTICSEARCH_URL = "http://127.0.0.1:9200"
DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://alphalens:change-me@127.0.0.1:5432/alphalens"
)
TERMINAL_TASK_STATUSES = frozenset(
    {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
)

AGENT_QUERY = (
    "As of 2024-08-28 calculate NVIDIA share repurchase event return versus "
    "SPY for two trading days."
)
AGENT_PAYLOAD: dict[str, object] = {
    "query": AGENT_QUERY,
    "filters": {
        "companyCodes": ["NVDA"],
        "asOf": "2024-08-28",
        "benchmark": "SPY",
        "windowSessions": 2,
        "eventTypes": ["share_repurchase"],
        "documentTypes": ["10-Q"],
    },
    "mode": "user",
}
ROUTE_PAYLOAD: dict[str, object] = {
    "query": "Should I buy Apple stock based on its filings?",
    "companyCode": "AAPL",
    "debug": False,
}
HYBRID_QUERY = (
    "What repurchase activity and authorization availability did NVIDIA "
    "disclose in fiscal 2025 Q2?"
)
HYBRID_PAYLOAD: dict[str, object] = {
    "query": HYBRID_QUERY,
    "companyCode": "NVDA",
    "documentTypes": ["10-Q"],
    "asOf": "2024-08-28",
    "debug": False,
}
VISUAL_PAYLOAD: dict[str, object] = {
    "query": "What does the stock performance chart show for September 2024?",
    "requestedPeriod": "September 2024",
    "requestedSeriesKeys": [
        "apple_inc",
        "sp500_index",
        "dow_jones_us_technology_supersector_index",
    ],
    "predictionRequested": False,
}


@dataclass(frozen=True)
class CompletedTaskObservation:
    task_id: str
    trace_id: str
    creation_milliseconds: float
    completed_milliseconds: float
    market_calculation_milliseconds: float
    snapshot: Mapping[str, Any]


@dataclass(frozen=True)
class HttpMeasurement:
    samples_milliseconds: tuple[float, ...]
    all_payloads: tuple[Mapping[str, Any], ...]


def build_parser() -> argparse.ArgumentParser:
    local_env = _local_env()
    parser = argparse.ArgumentParser(
        description="Run or verify local M22 performance and recovery acceptance."
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--executed-on",
        help="Execution date in YYYY-MM-DD; defaults to the current local date.",
    )
    parser.add_argument(
        "--api-base-url",
        default=os.getenv("ALPHALENS_API_BASE_URL", DEFAULT_API_BASE_URL),
    )
    parser.add_argument(
        "--elasticsearch-url",
        default=os.getenv("ALPHALENS_ELASTICSEARCH_URL", DEFAULT_ELASTICSEARCH_URL),
    )
    parser.add_argument(
        "--database-url",
        default=os.getenv("ALPHALENS_DATABASE_URL", DEFAULT_DATABASE_URL),
    )
    parser.add_argument(
        "--admin-password",
        default=os.getenv(
            "ALPHALENS_LOCAL_ADMIN_PASSWORD",
            local_env.get("ALPHALENS_LOCAL_ADMIN_PASSWORD", ""),
        ),
    )
    parser.add_argument("--sample-count", type=int, default=5)
    parser.add_argument("--warmup-count", type=int, default=1)
    parser.add_argument("--task-timeout-seconds", type=float, default=240.0)
    return parser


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


def main() -> None:
    arguments = build_parser().parse_args()
    if not arguments.write:
        report = _load_existing_report()
        print(_summary(report, status="M22_PERFORMANCE_ACCEPTANCE_VERIFIED"))
        return
    if arguments.sample_count < 5 or arguments.sample_count > 50:
        raise SystemExit("M22 performance sample count must remain between 5 and 50")
    if arguments.warmup_count < 1 or arguments.warmup_count > 10:
        raise SystemExit("M22 performance warmup count must remain between 1 and 10")
    if not arguments.admin_password:
        raise SystemExit(
            "M22 performance acceptance requires ALPHALENS_LOCAL_ADMIN_PASSWORD"
        )

    if not UNIFIED_EVAL_PATH.is_file():
        raise SystemExit("M22 performance acceptance requires Unified Eval")
    unified = load_unified_eval_report(UNIFIED_EVAL_PATH)
    git_commit = require_release_execution_commit(
        ROOT,
        allowed_dirty_paths={
            "data/eval/runs/unified-eval-v1.json",
            "data/eval/runs/m22-performance-acceptance-v1.json",
        },
    )
    if git_commit != unified.git_commit:
        raise SystemExit(
            "M22 performance Git HEAD must equal the Unified Eval execution commit"
        )
    executed_on = _execution_date(arguments.executed_on)
    unified_run_id = unified.run_id
    engine = create_database_engine(arguments.database_url)
    session_factory = create_session_factory(engine)
    try:
        with _admin_client(
            base_url=arguments.api_base_url,
            admin_password=arguments.admin_password,
        ) as client:
            _require_api_ready(client)
            _wait_for_no_active_jobs(session_factory, timeout_seconds=30)
            all_tasks = _measure_completed_tasks(
                client,
                sample_count=arguments.sample_count,
                warmup_count=arguments.warmup_count,
                timeout_seconds=arguments.task_timeout_seconds,
            )
            measured_tasks = all_tasks[arguments.warmup_count :]
            route = _measure_http_json(
                client,
                path="/api/v1/retrieval/query",
                payload=ROUTE_PAYLOAD,
                sample_count=arguments.sample_count,
                warmup_count=arguments.warmup_count,
                validate=_validate_route_response,
            )
            hybrid = _measure_http_json(
                client,
                path="/api/v1/retrieval/query",
                payload=HYBRID_PAYLOAD,
                sample_count=arguments.sample_count,
                warmup_count=arguments.warmup_count,
                validate=_validate_hybrid_response,
            )
            citation = _measure_citation_jump(
                client,
                sample_count=arguments.sample_count,
                warmup_count=arguments.warmup_count,
            )
            visual = _measure_http_json(
                client,
                path="/api/v1/multimodal/query",
                payload=VISUAL_PAYLOAD,
                sample_count=arguments.sample_count,
                warmup_count=arguments.warmup_count,
                validate=_validate_visual_response,
            )
            recovery = _run_recovery_probes(
                client=client,
                session_factory=session_factory,
                api_base_url=arguments.api_base_url,
                elasticsearch_url=arguments.elasticsearch_url,
                git_commit=git_commit,
                completed_task=measured_tasks[0],
            )

        measurements = (
            build_latency_measurement(
                operation="request_creation",
                scope=(
                    "Admin-authenticated POST /api/v1/research/tasks against the local "
                    "Compose API and PostgreSQL queue."
                ),
                samples_milliseconds=tuple(
                    value.creation_milliseconds for value in measured_tasks
                ),
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(measured_tasks),
                server_timing_included=False,
            ),
            build_latency_measurement(
                operation="route_resolution",
                scope=(
                    "Client wall time for a deterministic price-advice refusal before "
                    "Qwen or Elasticsearch execution."
                ),
                samples_milliseconds=route.samples_milliseconds,
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(route.samples_milliseconds),
                server_timing_included=False,
            ),
            build_latency_measurement(
                operation="hybrid_retrieval",
                scope=(
                    "Client wall time for controlled NVDA retrieval using local Qwen "
                    "ONNX, Elasticsearch BM25/HNSW, RRF, and ContextPack."
                ),
                samples_milliseconds=hybrid.samples_milliseconds,
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(hybrid.samples_milliseconds),
                server_timing_included=True,
            ),
            build_latency_measurement(
                operation="market_calculation",
                scope=(
                    "Server-reported calculate_event_return Typed Tool duration from "
                    "completed PostgreSQL-backed Agent snapshots."
                ),
                samples_milliseconds=tuple(
                    value.market_calculation_milliseconds for value in measured_tasks
                ),
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(measured_tasks),
                server_timing_included=True,
                measurement_clock="server_reported_duration_v1",
            ),
            build_latency_measurement(
                operation="completed_text_task",
                scope=(
                    "Client wall time from durable Agent task POST through terminal "
                    "validated answer snapshot."
                ),
                samples_milliseconds=tuple(
                    value.completed_milliseconds for value in measured_tasks
                ),
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(measured_tasks),
                server_timing_included=True,
            ),
            build_latency_measurement(
                operation="citation_jump",
                scope=(
                    "Client wall time for server-owned fixture Citation resolution by "
                    "immutable Citation ID."
                ),
                samples_milliseconds=citation.samples_milliseconds,
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(citation.samples_milliseconds),
                server_timing_included=False,
            ),
            build_latency_measurement(
                operation="selected_visual_path",
                scope=(
                    "Client wall time for text-first selected Apple PDF page visual "
                    "verification and exact table-Cell validation."
                ),
                samples_milliseconds=visual.samples_milliseconds,
                concurrency=1,
                warmup_count=arguments.warmup_count,
                success_count=len(visual.samples_milliseconds),
                server_timing_included=True,
            ),
        )
        report = PerformanceAcceptanceReport(
            schema_version="1.0",
            report_id="m22_performance_acceptance",
            report_version="m22_performance_acceptance_v1",
            executed_on=executed_on,
            git_commit=git_commit,
            unified_eval_run_id=unified_run_id,
            environment=_runtime_identity(arguments.api_base_url),
            measurements=measurements,
            recovery_probes=recovery,
            cost_ledger=_cost_ledger(
                all_tasks=all_tasks,
                hybrid_payloads=hybrid.all_payloads,
                visual_payloads=visual.all_payloads,
            ),
            all_measurements_successful=True,
            all_recovery_probes_passed=all(value.status == "PASS" for value in recovery),
            no_external_paid_model_calls=True,
            production_sla_claimed=False,
            production_approved=False,
            limitations=(
                "All latency values are local single-machine Docker Compose observations, "
                "not a cloud or production SLA.",
                "The Qwen embedding runtime is local ONNX CPU inference and incurs no "
                "external provider fee.",
                "The answer and visual providers are deterministic offline acceptance "
                "adapters; no paid answer model or real VLM was called.",
                "The in-memory rate limiter and local Admin session are single-node "
                "controls, not distributed abuse protection or enterprise IAM.",
            ),
        )
        status = _write_immutable(OUTPUT_PATH, canonical_performance_report_bytes(report))
        print(_summary(report, status=status))
    finally:
        engine.dispose()


def _measure_completed_tasks(
    client: httpx.Client,
    *,
    sample_count: int,
    warmup_count: int,
    timeout_seconds: float,
) -> tuple[CompletedTaskObservation, ...]:
    observations: list[CompletedTaskObservation] = []
    for _ in range(sample_count + warmup_count):
        idempotency_key = f"m22-performance-{uuid4().hex}"
        total_started = time.perf_counter()
        creation_started = time.perf_counter()
        response = client.post(
            "/api/v1/research/tasks",
            json=AGENT_PAYLOAD,
            headers={"Idempotency-Key": idempotency_key},
        )
        creation_milliseconds = _elapsed_milliseconds(creation_started)
        response.raise_for_status()
        created = _mapping(response.json())
        task_id = _string(created, "taskId")
        snapshot = _wait_for_terminal_task(
            client,
            task_id=task_id,
            timeout_seconds=timeout_seconds,
        )
        if snapshot.get("status") != "COMPLETED":
            raise RuntimeError(
                f"M22 completed task probe ended as {snapshot.get('status')}: {task_id}"
            )
        validation = _mapping(snapshot.get("validation"))
        if validation.get("status") != "PASS":
            raise RuntimeError(f"M22 completed task validation failed: {task_id}")
        calculation = next(
            (
                _mapping(value)
                for value in _sequence(snapshot.get("toolCalls"))
                if _mapping(value).get("toolName") == "calculate_event_return"
            ),
            None,
        )
        if calculation is None or calculation.get("status") != "COMPLETED":
            raise RuntimeError(f"M22 task lacks a completed market calculation: {task_id}")
        duration = calculation.get("durationMilliseconds")
        if not isinstance(duration, (int, float)) or isinstance(duration, bool):
            raise RuntimeError(f"M22 task lacks market calculation duration: {task_id}")
        observations.append(
            CompletedTaskObservation(
                task_id=task_id,
                trace_id=_string(snapshot, "traceId"),
                creation_milliseconds=creation_milliseconds,
                completed_milliseconds=_elapsed_milliseconds(total_started),
                market_calculation_milliseconds=float(duration),
                snapshot=snapshot,
            )
        )
    return tuple(observations)


def _measure_http_json(
    client: httpx.Client,
    *,
    path: str,
    payload: Mapping[str, object],
    sample_count: int,
    warmup_count: int,
    validate: Callable[[Mapping[str, Any]], None],
) -> HttpMeasurement:
    samples: list[float] = []
    all_payloads: list[Mapping[str, Any]] = []
    for index in range(sample_count + warmup_count):
        started = time.perf_counter()
        response = client.post(path, json=payload)
        elapsed = _elapsed_milliseconds(started)
        response.raise_for_status()
        value = _mapping(response.json())
        validate(value)
        all_payloads.append(value)
        if index >= warmup_count:
            samples.append(elapsed)
    return HttpMeasurement(tuple(samples), tuple(all_payloads))


def _measure_citation_jump(
    client: httpx.Client,
    *,
    sample_count: int,
    warmup_count: int,
) -> HttpMeasurement:
    fixture = client.post(
        "/api/v1/research/tasks",
        json={
            "query": RESEARCH_FIXTURE_QUERY,
            "filters": {"companyCodes": ["AAPL"]},
            "mode": "fixture",
        },
    )
    fixture.raise_for_status()
    task_id = _string(_mapping(fixture.json()), "taskId")
    snapshot_response = client.get(f"/api/v1/research/tasks/{task_id}")
    snapshot_response.raise_for_status()
    snapshot = _mapping(snapshot_response.json())
    citations = _sequence(snapshot.get("citations"))
    if not citations:
        raise RuntimeError("M22 citation performance fixture has no Citation")
    citation_id = _string(_mapping(citations[0]), "citationId")
    samples: list[float] = []
    payloads: list[Mapping[str, Any]] = []
    for index in range(sample_count + warmup_count):
        started = time.perf_counter()
        response = client.get(f"/api/v1/citations/{citation_id}")
        elapsed = _elapsed_milliseconds(started)
        response.raise_for_status()
        value = _mapping(response.json())
        if _mapping(value.get("citation")).get("citationId") != citation_id:
            raise RuntimeError("M22 Citation jump returned another Citation")
        payloads.append(value)
        if index >= warmup_count:
            samples.append(elapsed)
    return HttpMeasurement(tuple(samples), tuple(payloads))


def _validate_route_response(payload: Mapping[str, Any]) -> None:
    if payload.get("status") != "REFUSED":
        raise RuntimeError("M22 route probe did not refuse investment advice")
    runtime = _mapping(payload.get("runtime"))
    boundary = _mapping(payload.get("capabilityBoundary"))
    execution_flags = (
        "liveQueryExecuted",
        "bm25Executed",
        "denseExecuted",
        "rrfExecuted",
        "contextPackCompiled",
        "temporalRelationResolutionExecuted",
        "agentToolsExecuted",
        "multimodalModelExecuted",
        "answerGenerated",
    )
    if (
        runtime.get("candidateId") is not None
        or runtime.get("queryTokenCount") is not None
        or payload.get("lanes") != []
        or payload.get("contextPack") is not None
        or boundary.get("queryRouterExecuted") is not True
        or any(boundary.get(flag) is not False for flag in execution_flags)
    ):
        raise RuntimeError(
            "M22 route probe crossed the no-inference/no-retrieval refusal boundary"
        )


def _validate_hybrid_response(payload: Mapping[str, Any]) -> None:
    if payload.get("status") != "ONLINE_RETRIEVAL_COMPLETED":
        raise RuntimeError("M22 hybrid retrieval probe did not complete")
    runtime = _mapping(payload.get("runtime"))
    if runtime.get("candidateId") != "qwen3-embedding-0.6b":
        raise RuntimeError("M22 hybrid retrieval did not use the selected Qwen runtime")
    lanes = _sequence(payload.get("lanes"))
    if tuple(_mapping(value).get("strategy") for value in lanes) != (
        "bm25",
        "dense",
        "rrf",
    ):
        raise RuntimeError("M22 hybrid retrieval lanes drifted")


def _validate_visual_response(payload: Mapping[str, Any]) -> None:
    if payload.get("status") != "VERIFIED":
        raise RuntimeError("M22 selected visual path did not verify")
    inspection = _mapping(payload.get("inspection"))
    provider = _mapping(payload.get("provider"))
    if (
        inspection.get("providerCalled") is not True
        or inspection.get("exactTableCellValidation") is not True
        or provider.get("realVlmEnabled") is not False
    ):
        raise RuntimeError("M22 selected visual boundary drifted")


def _run_recovery_probes(
    *,
    client: httpx.Client,
    session_factory: sessionmaker[Session],
    api_base_url: str,
    elasticsearch_url: str,
    git_commit: str,
    completed_task: CompletedTaskObservation,
) -> tuple[RecoveryProbe, ...]:
    concurrent = _probe_concurrent_admission(client)
    with _paused_worker():
        _wait_for_no_active_jobs(session_factory, timeout_seconds=20)
        cancellation = _probe_queued_cancellation(client, session_factory)
        dual = _probe_dual_worker_lease(client, session_factory)
        stale = _probe_stale_lease(client, session_factory)
    restart = _probe_api_restart(
        client,
        api_base_url=api_base_url,
        completed_task=completed_task,
    )
    sse = _probe_sse_resume(client, completed_task=completed_task)
    index = _probe_index_alias(elasticsearch_url, git_commit=git_commit)
    return (concurrent, cancellation, dual, stale, restart, sse, index)


def _probe_concurrent_admission(client: httpx.Client) -> RecoveryProbe:
    started = time.perf_counter()
    keys = tuple(f"m22-concurrent-{uuid4().hex}" for _ in range(3))

    def create_task(key: str) -> Mapping[str, Any]:
        with httpx.Client(
            base_url=str(client.base_url).rstrip("/"),
            cookies=client.cookies,
            timeout=httpx.Timeout(120),
        ) as concurrent_client:
            response = concurrent_client.post(
                "/api/v1/research/tasks",
                json={
                    "query": "Predict the stock price for Apple.",
                    "filters": {"companyCodes": ["AAPL"]},
                    "mode": "user",
                },
                headers={"Idempotency-Key": key},
            )
            response.raise_for_status()
            return _mapping(response.json())

    with ThreadPoolExecutor(max_workers=3) as executor:
        created = tuple(executor.map(create_task, keys))
    task_ids = tuple(_string(value, "taskId") for value in created)
    if len(set(task_ids)) != len(task_ids):
        raise RuntimeError("Concurrent Task admission reused a Task unexpectedly")
    snapshots = tuple(
        _wait_for_terminal_task(client, task_id=value, timeout_seconds=60)
        for value in task_ids
    )
    if any(value.get("status") not in TERMINAL_TASK_STATUSES for value in snapshots):
        raise RuntimeError("Concurrent admitted Tasks did not reach terminal states")
    return RecoveryProbe(
        probe_id="concurrent_task_admission",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method="Three simultaneous Admin-authenticated HTTP Task admissions.",
        evidence={
            "submitted_count": len(keys),
            "unique_task_count": len(set(task_ids)),
            "terminal_statuses": [str(value.get("status")) for value in snapshots],
        },
        trace_ids=tuple(_string(value, "traceId") for value in snapshots),
        limitation="Single API process and one PostgreSQL primary.",
    )


def _probe_queued_cancellation(
    client: httpx.Client,
    session_factory: sessionmaker[Session],
) -> RecoveryProbe:
    started = time.perf_counter()
    created = _create_probe_task(client, prefix="m22-cancel")
    task_id = _string(created, "taskId")
    response = client.post(f"/api/v1/research/tasks/{task_id}/cancel")
    response.raise_for_status()
    cancelled = _mapping(response.json())
    snapshot_response = client.get(f"/api/v1/research/tasks/{task_id}")
    snapshot_response.raise_for_status()
    snapshot = _mapping(snapshot_response.json())
    if (
        cancelled.get("status") != "CANCELLED"
        or snapshot.get("status") != "CANCELLED"
        or snapshot.get("cancellationRequested") is not True
        or _mapping(snapshot.get("job")).get("status") != "CANCELLED"
    ):
        raise RuntimeError("Queued Task cancellation did not persist atomically")
    _wait_for_no_active_jobs(session_factory, timeout_seconds=5)
    return RecoveryProbe(
        probe_id="queued_or_running_cancellation",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method="Pause Worker, create one HTTP Task, cancel while queued, verify snapshot.",
        evidence={
            "task_id": task_id,
            "task_status": str(snapshot.get("status")),
            "job_status": str(_mapping(snapshot.get("job")).get("status")),
            "cancellation_requested": True,
        },
        trace_ids=(_string(snapshot, "traceId"),),
    )


def _probe_dual_worker_lease(
    client: httpx.Client,
    session_factory: sessionmaker[Session],
) -> RecoveryProbe:
    started = time.perf_counter()
    created = _create_probe_task(client, prefix="m22-dual-worker")
    task_id = _string(created, "taskId")
    first_store = AgentPersistenceStore(session_factory)
    second_store = AgentPersistenceStore(session_factory)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = (
            executor.submit(
                first_store.claim_next_job,
                worker_id="m22-probe-worker-a",
                lease_seconds=30,
            ),
            executor.submit(
                second_store.claim_next_job,
                worker_id="m22-probe-worker-b",
                lease_seconds=30,
            ),
        )
        leases = tuple(value.result() for value in futures)
    claimed = tuple(value for value in leases if value is not None)
    if len(claimed) != 1 or claimed[0].task_id != task_id:
        raise RuntimeError("Dual Worker lease exclusion did not yield exactly one owner")
    first_store.request_cancellation(task_id)
    first_store.cancel_job(claimed[0])
    _wait_for_no_active_jobs(session_factory, timeout_seconds=5)
    return RecoveryProbe(
        probe_id="dual_worker_lease_exclusion",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method=(
            "Two AgentPersistenceStore instances concurrently claimed one real "
            "PostgreSQL queued Job with SKIP LOCKED."
        ),
        evidence={
            "task_id": task_id,
            "claim_count": len(claimed),
            "winning_worker": claimed[0].worker_id,
            "lease_token_sha256": _sha256_text(claimed[0].lease_token),
        },
    )


def _probe_stale_lease(
    client: httpx.Client,
    session_factory: sessionmaker[Session],
) -> RecoveryProbe:
    started = time.perf_counter()
    created = _create_probe_task(client, prefix="m22-stale-lease")
    task_id = _string(created, "taskId")
    first_store = AgentPersistenceStore(session_factory)
    second_store = AgentPersistenceStore(session_factory)
    first = first_store.claim_next_job(
        worker_id="m22-expiring-worker",
        lease_seconds=1,
    )
    if first is None or first.task_id != task_id:
        raise RuntimeError("Stale lease probe could not claim its queued Job")
    time.sleep(1.25)
    recovered = second_store.claim_next_job(
        worker_id="m22-recovery-worker",
        lease_seconds=30,
    )
    if (
        recovered is None
        or recovered.task_id != task_id
        or not recovered.recovered_from_expired_lease
        or recovered.attempt_number != first.attempt_number + 1
    ):
        raise RuntimeError("Expired PostgreSQL lease was not recovered by another Worker")
    second_store.request_cancellation(task_id)
    second_store.cancel_job(recovered)
    _wait_for_no_active_jobs(session_factory, timeout_seconds=5)
    return RecoveryProbe(
        probe_id="stale_lease_recovery",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method=(
            "Claim with a one-second lease, allow expiry, then reclaim through a "
            "second Store identity."
        ),
        evidence={
            "task_id": task_id,
            "first_attempt": first.attempt_number,
            "recovered_attempt": recovered.attempt_number,
            "recovered_from_expired_lease": recovered.recovered_from_expired_lease,
            "first_worker": first.worker_id,
            "recovery_worker": recovered.worker_id,
        },
    )


def _probe_api_restart(
    client: httpx.Client,
    *,
    api_base_url: str,
    completed_task: CompletedTaskObservation,
) -> RecoveryProbe:
    started = time.perf_counter()
    before_response = client.get(f"/api/v1/research/tasks/{completed_task.task_id}")
    before_response.raise_for_status()
    before = _mapping(before_response.json())
    before_hash = _canonical_json_sha256(before)
    _compose("restart", "api")
    _wait_api_ready(api_base_url, timeout_seconds=120)
    after_response = client.get(f"/api/v1/research/tasks/{completed_task.task_id}")
    after_response.raise_for_status()
    after = _mapping(after_response.json())
    after_hash = _canonical_json_sha256(after)
    if before_hash != after_hash or after.get("status") != "COMPLETED":
        raise RuntimeError("API restart changed the durable Task snapshot")
    return RecoveryProbe(
        probe_id="api_restart_snapshot_recovery",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method="Restart only the Compose API container and re-read one atomic snapshot.",
        evidence={
            "task_id": completed_task.task_id,
            "before_sha256": before_hash,
            "after_sha256": after_hash,
            "snapshot_equal": True,
        },
        trace_ids=(completed_task.trace_id,),
    )


def _probe_sse_resume(
    client: httpx.Client,
    *,
    completed_task: CompletedTaskObservation,
) -> RecoveryProbe:
    started = time.perf_counter()
    snapshot_response = client.get(
        f"/api/v1/research/tasks/{completed_task.task_id}"
    )
    snapshot_response.raise_for_status()
    snapshot = _mapping(snapshot_response.json())
    events = tuple(_mapping(value) for value in _sequence(snapshot.get("events")))
    if len(events) < 4:
        raise RuntimeError("SSE resume probe requires at least four durable Events")
    cursor = events[2]
    cursor_sequence = _integer(cursor, "sequence")
    cursor_event_id = _string(cursor, "eventId")
    returned: list[Mapping[str, Any]] = []
    with client.stream(
        "GET",
        f"/api/v1/research/tasks/{completed_task.task_id}/events",
        headers={"Last-Event-ID": cursor_event_id},
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            returned.append(_mapping(json.loads(line[6:])))
    sequences = tuple(_integer(value, "sequence") for value in returned)
    expected = tuple(_integer(value, "sequence") for value in events[3:])
    if sequences != expected or any(value <= cursor_sequence for value in sequences):
        raise RuntimeError("Last-Event-ID did not resume strictly after the cursor")
    return RecoveryProbe(
        probe_id="sse_cursor_resume",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method="Replay a terminal Task SSE stream using Last-Event-ID.",
        evidence={
            "task_id": completed_task.task_id,
            "cursor_sequence": cursor_sequence,
            "returned_event_count": len(sequences),
            "first_returned_sequence": sequences[0],
            "last_returned_sequence": sequences[-1],
            "gap_detected": False,
        },
        trace_ids=(completed_task.trace_id,),
    )


def _probe_index_alias(elasticsearch_url: str, *, git_commit: str) -> RecoveryProbe:
    started = time.perf_counter()
    suffix = git_commit[:10]
    index_a = f"alphalens_m22_probe_{suffix}_a"
    index_b = f"alphalens_m22_probe_{suffix}_b"
    alias = f"alphalens_m22_probe_{suffix}_current"
    with httpx.Client(base_url=elasticsearch_url, timeout=30) as client:
        product_before = _alias_targets(client, "alphalens_final_corpus_current")
        for index in (index_a, index_b):
            client.delete(f"/{index}")
            response = client.put(
                f"/{index}",
                json={
                    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
                    "mappings": {"properties": {"probe": {"type": "keyword"}}},
                },
            )
            response.raise_for_status()
        try:
            first = client.post(
                "/_aliases",
                json={"actions": [{"add": {"index": index_a, "alias": alias}}]},
            )
            first.raise_for_status()
            targets_before = _alias_targets(client, alias)
            switched = client.post(
                "/_aliases",
                json={
                    "actions": [
                        {"remove": {"index": index_a, "alias": alias}},
                        {"add": {"index": index_b, "alias": alias}},
                    ]
                },
            )
            switched.raise_for_status()
            targets_after = _alias_targets(client, alias)
            product_after = _alias_targets(client, "alphalens_final_corpus_current")
            if (
                targets_before != (index_a,)
                or targets_after != (index_b,)
                or product_before != product_after
            ):
                raise RuntimeError("Temporary Elasticsearch Alias switch was not atomic")
        finally:
            client.post(
                "/_aliases",
                json={
                    "actions": [
                        {
                            "remove": {
                                "index": "*",
                                "alias": alias,
                                "must_exist": False,
                            }
                        }
                    ]
                },
            )
            for index in (index_a, index_b):
                client.delete(f"/{index}")
    return RecoveryProbe(
        probe_id="index_publication_atomicity",
        status="PASS",
        duration_milliseconds=_elapsed_milliseconds(started),
        method=(
            "Create two temporary Elasticsearch indexes, atomically switch a probe "
            "Alias, verify the product Alias is unchanged, then clean up."
        ),
        evidence={
            "probe_alias": alias,
            "targets_before": list(targets_before),
            "targets_after": list(targets_after),
            "product_alias_targets_unchanged": product_before == product_after,
            "cleanup_requested": True,
        },
    )


def _cost_ledger(
    *,
    all_tasks: tuple[CompletedTaskObservation, ...],
    hybrid_payloads: tuple[Mapping[str, Any], ...],
    visual_payloads: tuple[Mapping[str, Any], ...],
) -> tuple[ProviderCostLedgerEntry, ...]:
    direct_tokens = tuple(
        _integer(_mapping(value.get("runtime")), "queryTokenCount")
        for value in hybrid_payloads
    )
    agent_query_tokens = _qwen_query_token_count(AGENT_QUERY)
    qwen_calls = len(hybrid_payloads) + len(all_tasks)
    qwen_tokens = sum(direct_tokens) + agent_query_tokens * len(all_tasks)
    visual_calls = sum(
        1
        for value in visual_payloads
        if _mapping(value.get("inspection")).get("providerCalled") is True
    )
    return (
        ProviderCostLedgerEntry(
            provider="local_onnxruntime",
            model_or_adapter="Qwen/Qwen3-Embedding-0.6B dynamic-QInt8 CPU",
            purpose="Query embeddings for direct hybrid and Agent retrieval acceptance.",
            provider_call_count=qwen_calls,
            real_model_call_count=qwen_calls,
            input_token_count=qwen_tokens,
            output_token_count=0,
            token_measurement="exact_local_tokenizer",
            cost_usd=0,
            pricing_version="local_onnx_not_externally_billed_v1",
            externally_billed=False,
        ),
        ProviderCostLedgerEntry(
            provider="local_deterministic",
            model_or_adapter="deterministic-offline-template-v1",
            purpose="Structured Answer contract generation for completed Agent tasks.",
            provider_call_count=len(all_tasks),
            real_model_call_count=0,
            input_token_count=0,
            output_token_count=0,
            token_measurement="not_applicable_deterministic_adapter",
            cost_usd=0,
            pricing_version="not_applicable_deterministic_v1",
            externally_billed=False,
        ),
        ProviderCostLedgerEntry(
            provider="local_deterministic",
            model_or_adapter="deterministic-offline-visual-acceptance-v1",
            purpose="Selected single-page visual Evidence acceptance.",
            provider_call_count=visual_calls,
            real_model_call_count=0,
            input_token_count=0,
            output_token_count=0,
            token_measurement="not_applicable_deterministic_adapter",
            cost_usd=0,
            pricing_version="not_applicable_deterministic_v1",
            externally_billed=False,
        ),
    )


def _qwen_query_token_count(query: str) -> int:
    from alphalens_eval import load_foundation_embedding_config
    from transformers import AutoTokenizer, PreTrainedTokenizerBase

    config = load_foundation_embedding_config(
        ROOT / "configs" / "embedding" / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    manifests = tuple(
        path
        for path in (ROOT / "data" / "raw" / "model-runtime").rglob(
            "runtime-manifest.json"
        )
        if _mapping(json.loads(path.read_text(encoding="utf-8"))).get(
            "candidate_id"
        )
        == "qwen3-embedding-0.6b"
    )
    if len(manifests) != 1:
        raise RuntimeError("Expected exactly one pinned Qwen Runtime manifest")
    runtime_directory = manifests[0].parent
    tokenizer = cast(
        PreTrainedTokenizerBase,
        AutoTokenizer.from_pretrained(  # pyright: ignore[reportUnknownMemberType]
            runtime_directory,
            local_files_only=True,
            fix_mistral_regex=True,
        ),
    )
    formatted = config.format_query(query)
    encoded = cast(
        Mapping[str, object],
        tokenizer([formatted], add_special_tokens=True, truncation=False),
    )
    input_ids = cast(list[list[int]], encoded["input_ids"])
    return len(input_ids[0])


def _create_probe_task(client: httpx.Client, *, prefix: str) -> Mapping[str, Any]:
    response = client.post(
        "/api/v1/research/tasks",
        json=AGENT_PAYLOAD,
        headers={"Idempotency-Key": f"{prefix}-{uuid4().hex}"},
    )
    response.raise_for_status()
    return _mapping(response.json())


def _wait_for_terminal_task(
    client: httpx.Client,
    *,
    task_id: str,
    timeout_seconds: float,
) -> Mapping[str, Any]:
    deadline = time.monotonic() + timeout_seconds
    while True:
        response = client.get(f"/api/v1/research/tasks/{task_id}")
        response.raise_for_status()
        snapshot = _mapping(response.json())
        if snapshot.get("status") in TERMINAL_TASK_STATUSES:
            return snapshot
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Task did not finish within {timeout_seconds}s: {task_id}")
        time.sleep(0.2)


def _wait_for_no_active_jobs(
    session_factory: sessionmaker[Session],
    *,
    timeout_seconds: float,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    while True:
        with session_factory() as session:
            active = session.scalar(
                select(func.count())
                .select_from(JobRow)
                .where(JobRow.status.in_(("QUEUED", "RETRYING", "RUNNING")))
            )
        if active == 0:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError(f"PostgreSQL still has {active} active Agent Jobs")
        time.sleep(0.2)


def _require_api_ready(client: httpx.Client) -> None:
    response = client.get("/api/v1/health/ready")
    response.raise_for_status()
    if _mapping(response.json()).get("status") != "ok":
        raise RuntimeError("AlphaLens API is not ready")


@contextmanager
def _admin_client(
    *,
    base_url: str,
    admin_password: str,
) -> Generator[httpx.Client]:
    with httpx.Client(
        base_url=base_url,
        timeout=httpx.Timeout(300),
        follow_redirects=False,
    ) as client:
        response = client.post(
            "/api/v1/auth/admin-session",
            json={"password": admin_password},
        )
        response.raise_for_status()
        session = _mapping(response.json())
        if session.get("role") != "admin" or session.get("authenticated") is not True:
            raise RuntimeError("M22 performance acceptance could not establish Admin session")
        yield client


@contextmanager
def _paused_worker() -> Generator[None]:
    _compose("pause", "worker")
    try:
        yield
    finally:
        _compose("unpause", "worker")


def _compose(*arguments: str) -> str:
    process = subprocess.run(
        ["docker", "compose", *arguments],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if process.returncode != 0:
        raise RuntimeError(
            f"docker compose {' '.join(arguments)} failed: "
            f"{process.stderr.strip() or process.stdout.strip()}"
        )
    return process.stdout.strip()


def _wait_api_ready(api_base_url: str, *, timeout_seconds: float) -> None:
    deadline = time.monotonic() + timeout_seconds
    with httpx.Client(base_url=api_base_url, timeout=5) as client:
        while True:
            try:
                response = client.get("/api/v1/health/ready")
                if response.status_code == 200 and response.json().get("status") == "ok":
                    return
            except (httpx.HTTPError, ValueError):
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError("AlphaLens API did not recover after restart")
            time.sleep(0.5)


def _alias_targets(client: httpx.Client, alias: str) -> tuple[str, ...]:
    response = client.get(f"/_alias/{alias}")
    if response.status_code == 404:
        return ()
    response.raise_for_status()
    payload = _mapping(response.json())
    return tuple(sorted(str(value) for value in payload))


def _runtime_identity(api_base_url: str) -> LocalRuntimeIdentity:
    compose_version = _command_output("docker", "compose", "version", "--short")
    identity_payload = {
        "node": platform.node(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        "python": sys.version,
        "compose": compose_version,
    }
    return LocalRuntimeIdentity(
        operating_system=platform.platform(),
        architecture=platform.machine() or "unknown",
        processor=platform.processor() or "unknown",
        logical_cpu_count=os.cpu_count() or 1,
        python_version=platform.python_version(),
        docker_compose_version=compose_version,
        machine_identity_sha256=_canonical_json_sha256(identity_payload),
        api_base_url=cast(Any, api_base_url.rstrip("/")),
        deployment="local_docker_compose_single_node",
    )


def _command_output(*arguments: str) -> str:
    process = subprocess.run(
        list(arguments),
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if process.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(arguments)}: {process.stderr.strip()}"
        )
    output = process.stdout.strip()
    if not output:
        raise RuntimeError(f"Command returned no output: {' '.join(arguments)}")
    return output


def _execution_date(value: str | None) -> date:
    if value is None:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise SystemExit("--executed-on must use YYYY-MM-DD") from error


def _load_existing_report() -> PerformanceAcceptanceReport:
    from alphalens_eval import load_performance_report

    return load_performance_report(OUTPUT_PATH)


def _summary(report: PerformanceAcceptanceReport, *, status: str) -> str:
    return json.dumps(
        {
            "status": status,
            "report_fingerprint": report.fingerprint,
            "executed_on": report.executed_on.isoformat(),
            "git_commit": report.git_commit,
            "measurement_count": len(report.measurements),
            "recovery_probe_count": len(report.recovery_probes),
            "all_measurements_successful": report.all_measurements_successful,
            "all_recovery_probes_passed": report.all_recovery_probes_passed,
            "external_cost_usd": sum(value.cost_usd for value in report.cost_ledger),
            "production_sla_claimed": False,
            "production_approved": False,
            "output": str(OUTPUT_PATH),
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )


def _write_immutable(path: Path, payload: bytes) -> str:
    if path.is_file():
        if path.read_bytes() != payload:
            raise SystemExit(f"Existing immutable report conflicts at {path}")
        return "M22_PERFORMANCE_ACCEPTANCE_VERIFIED"
    if path.exists():
        raise SystemExit(f"M22 performance output is not a regular file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)
    return "M22_PERFORMANCE_ACCEPTANCE_WRITTEN"


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast(Mapping[str, Any], value)


def _sequence(value: object) -> tuple[object, ...]:
    if not isinstance(value, list):
        raise TypeError("Expected a JSON array")
    return tuple(cast(list[object], value))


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


def _elapsed_milliseconds(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def _canonical_json_sha256(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


if __name__ == "__main__":
    main()
