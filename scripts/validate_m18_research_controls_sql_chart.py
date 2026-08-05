"""Validate the complete M18 Compose research-control and SQL market slice."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_api.database import create_database_engine
from alphalens_api.market.bootstrap import bootstrap_market_database
from alphalens_core.agent import load_research_controls_config
from alphalens_core.market import load_market_sql_seed
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

_ROOT = Path(__file__).resolve().parents[1]
_EXPECTED_REVISION = "0002_research_sql_market"
_EXPECTED_SEED_FINGERPRINT = (
    "a424ba5ade85954b2576172186414a2740c07917a579f192189310f929ae8d0c"
)
_EXPECTED_CONTROLS_FINGERPRINT = (
    "e7c39bafbf328a1e78460f050f04584d85747b68cee305f6f1399c783b807b15"
)
_TERMINAL = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}


def main() -> None:
    database_url = os.getenv(
        "ALPHALENS_DATABASE_URL",
        "postgresql+psycopg://alphalens:change-me@127.0.0.1:5432/alphalens",
    )
    market_database_url = os.getenv(
        "ALPHALENS_MARKET_DATABASE_URL",
        "postgresql+psycopg://alphalens_market_reader:change-me-readonly@"
        "127.0.0.1:5432/alphalens",
    )
    reader_password = os.getenv(
        "ALPHALENS_MARKET_READER_PASSWORD",
        "change-me-readonly",
    )
    api_base = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    controls = load_research_controls_config(
        _ROOT
        / "configs"
        / "agent"
        / "research-controls-sql-market-v1.json"
    )
    seed = load_market_sql_seed(
        _ROOT
        / "data"
        / "market"
        / "market-daily-sql-foundation-v1.json"
    )
    _require(seed.fingerprint == _EXPECTED_SEED_FINGERPRINT, "seed fingerprint")
    _require(
        controls.fingerprint == _EXPECTED_CONTROLS_FINGERPRINT,
        "controls fingerprint",
    )
    _require(
        controls.market_sql.dataset_fingerprint == seed.fingerprint,
        "Config/seed identity",
    )
    _require(
        seed.event_document(
            document_id="document_apple_2025_q2_10q",
            company_code="AAPL",
        ).published_date.isoformat()
        == "2025-05-02",
        "Apple event identity",
    )

    writer_engine = create_database_engine(database_url)
    reader_engine = create_database_engine(market_database_url)
    try:
        _validate_database_revision(writer_engine)
        bootstrap = bootstrap_market_database(
            writer_engine,
            seed=seed,
            reader_password=reader_password,
            statement_timeout_milliseconds=(
                controls.market_sql.statement_timeout_milliseconds
            ),
        )
        _require(bootstrap["status"] == "ALREADY_PRESENT", "idempotent seed")
        _require(
            bootstrap["counts"]
            == {
                "instruments": 5,
                "sources": 6,
                "sessions": 77,
                "prices": 231,
                "events": 2,
            },
            "seed row counts",
        )
        reader = _validate_reader_privileges(reader_engine)

        with httpx.Client(base_url=api_base, timeout=30) as client:
            health = client.get("/api/v1/health/ready")
            health.raise_for_status()
            completed = _run_completed_twenty_day_task(client)
            rerun = _run_rerun(client, completed)
            failed, retried = _run_timeout_and_retry(
                client,
                writer_engine=writer_engine,
            )
            history = client.get(
                "/api/v1/research/tasks/history",
                params={"limit": 20},
            )
            history.raise_for_status()
            history_payload = history.json()
            history_ids = {
                item["taskId"] for item in history_payload["tasks"]
            }
            _require(
                {
                    completed["taskId"],
                    rerun["taskId"],
                    failed["taskId"],
                    retried["taskId"],
                }
                <= history_ids,
                "durable Task history",
            )

        failed_audit = _market_audit(writer_engine, failed["taskId"])
        _require(
            failed_audit["status"] == "FAILED"
            and failed_audit["error_code"] == "agent_market_sql_timeout",
            "timeout query audit",
        )
        completed_audit = _market_audit(writer_engine, completed["taskId"])
        _require(
            completed_audit["status"] == "COMPLETED"
            and completed_audit["transaction_read_only"] is True,
            "successful query audit",
        )
        result = cast(Mapping[str, Any], completed["result"])
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "revision": _EXPECTED_REVISION,
                    "seed_fingerprint": seed.fingerprint,
                    "controls_fingerprint": controls.fingerprint,
                    "reader": reader,
                    "completed_task_id": completed["taskId"],
                    "completed_trace_id": completed["traceId"],
                    "twenty_day_excess_return": result["excessReturn"],
                    "rerun_task_id": rerun["taskId"],
                    "timeout_task_id": failed["taskId"],
                    "retry_task_id": retried["taskId"],
                    "retry_reused_events": sum(
                        event["type"] == "tool.reused"
                        for event in cast(
                            list[Mapping[str, Any]],
                            retried["events"],
                        )
                    ),
                },
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
        )
    finally:
        reader_engine.dispose()
        writer_engine.dispose()


def _validate_database_revision(engine: Engine) -> None:
    with engine.connect() as connection:
        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    _require(revision == _EXPECTED_REVISION, "Alembic revision")


def _validate_reader_privileges(engine: Engine) -> dict[str, object]:
    with engine.connect() as connection:
        identity = connection.execute(
            text(
                "SELECT current_user AS current_user, "
                "current_setting('transaction_read_only') AS read_only, "
                "has_database_privilege(current_user, current_database(), "
                "'TEMP') AS can_temp, "
                "has_database_privilege(current_user, current_database(), "
                "'CREATE') AS can_create_database_object, "
                "has_schema_privilege(current_user, 'public', 'CREATE') "
                "AS can_create_schema_object, "
                "(SELECT COUNT(*) FROM market_daily_prices) AS price_count"
            )
        ).mappings().one()
    _require(
        identity["current_user"] == "alphalens_market_reader",
        "reader login identity",
    )
    _require(identity["read_only"] == "on", "default read-only transaction")
    _require(identity["can_temp"] is False, "reader TEMP privilege revoked")
    _require(
        identity["can_create_database_object"] is False,
        "reader database CREATE privilege revoked",
    )
    _require(
        identity["can_create_schema_object"] is False,
        "reader schema CREATE privilege revoked",
    )
    _require(identity["price_count"] == 231, "reader allowlisted SELECT")
    _expect_reader_denied(
        engine,
        "INSERT INTO market_sessions(calendar_code, session_date, "
        "is_trading_day) VALUES ('XNYS', '2099-01-01', TRUE)",
        {"25006", "42501"},
    )
    _expect_reader_denied(
        engine,
        "CREATE TABLE public.alphalens_reader_probe(id INTEGER)",
        {"25006", "42501"},
    )
    _expect_reader_denied(
        engine,
        "CREATE TEMPORARY TABLE alphalens_reader_temp_probe(id INTEGER)",
        {"25006", "42501"},
    )
    _expect_reader_denied(
        engine,
        "SELECT COUNT(*) FROM market_sources",
        {"42501"},
    )
    _expect_reader_denied(
        engine,
        "SELECT COUNT(*) FROM market_query_audits",
        {"42501"},
    )
    return {
        "current_user": identity["current_user"],
        "transaction_read_only": identity["read_only"],
        "can_temp": identity["can_temp"],
        "can_create_database_object": identity[
            "can_create_database_object"
        ],
        "can_create_schema_object": identity["can_create_schema_object"],
        "price_count": identity["price_count"],
    }


def _expect_reader_denied(
    engine: Engine,
    statement: str,
    accepted_sqlstates: set[str],
) -> None:
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(text(statement))
        except DBAPIError as error:
            transaction.rollback()
            sqlstate = _sqlstate(error)
            _require(
                sqlstate in accepted_sqlstates,
                f"reader denial SQLSTATE for {statement!r}: {sqlstate}",
            )
            return
        transaction.rollback()
    raise RuntimeError(f"reader unexpectedly executed: {statement}")


def _run_completed_twenty_day_task(
    client: httpx.Client,
) -> Mapping[str, Any]:
    created = _create_task(
        client,
        {
            "query": (
                "As of 2025-05-02 calculate Apple share repurchase event "
                "return versus SPY for 20 trading days."
            ),
            "filters": {
                "companyCodes": ["AAPL"],
                "dateFrom": "2025-04-01",
                "dateTo": "2025-05-31",
                "asOf": "2025-05-02",
                "eventTypes": ["share_repurchase"],
                "documentTypes": ["10-Q"],
                "benchmark": "SPY",
                "windowSessions": 20,
            },
            "mode": "user",
        },
    )
    snapshot = _wait_for_terminal(client, created["snapshotUrl"])
    _require(snapshot["status"] == "COMPLETED", "20-day Task completion")
    _require(snapshot["operation"] == "CREATE", "root Task operation")
    bundle = cast(Mapping[str, Any], snapshot["queryBundle"])
    _require(bundle["configFingerprint"] == _EXPECTED_CONTROLS_FINGERPRINT, "QueryBundle identity")
    _require(bundle["windowSessions"] == 20, "QueryBundle window")
    _require(
        cast(Mapping[str, Any], bundle["metadataFilter"])["publishedFrom"]
        == "2025-04-01",
        "normalized publish-date filter",
    )
    result = cast(Mapping[str, Any], snapshot["result"])
    _require(result["documentId"] == "document_apple_2025_q2_10q", "event document")
    _require(result["excessReturn"] == -0.0622732523, "20-day excess return")
    _require(result["endDate"] == "2025-06-02", "20-day end session")
    series = cast(list[Mapping[str, Any]], result["marketSeries"])
    _require(len(series) == 21, "chart series length")
    _require(
        series[20]["excessReturn"] == result["excessReturn"],
        "chart/result numeric parity",
    )
    query = cast(Mapping[str, Any], result["marketQuery"])
    _require(query["readerRole"] == "alphalens_market_reader", "reader audit")
    _require(query["transactionReadOnly"] is True, "read-only audit")
    validation = cast(Mapping[str, Any], snapshot["validation"])
    _require(validation["status"] == "PASS", "answer validation")
    citations = cast(list[Mapping[str, Any]], snapshot["citations"])
    _require(
        {item["locatorType"] for item in citations}
        == {"pdf_source", "calculation_record"},
        "document and calculation citations",
    )
    return snapshot


def _run_rerun(
    client: httpx.Client,
    source: Mapping[str, Any],
) -> Mapping[str, Any]:
    response = client.post(
        f"/api/v1/research/tasks/{source['taskId']}/rerun"
    )
    response.raise_for_status()
    created = response.json()
    snapshot = _wait_for_terminal(client, created["snapshotUrl"])
    _require(snapshot["status"] == "COMPLETED", "rerun completion")
    _require(snapshot["operation"] == "RERUN", "rerun operation")
    _require(snapshot["parentTaskId"] == source["taskId"], "rerun parent")
    _require(snapshot["rootTaskId"] == source["taskId"], "rerun root")
    _require(
        not any(
            event["type"] == "tool.reused"
            for event in cast(list[Mapping[str, Any]], snapshot["events"])
        ),
        "rerun does not reuse checkpoints",
    )
    return snapshot


def _run_timeout_and_retry(
    client: httpx.Client,
    *,
    writer_engine: Engine,
) -> tuple[Mapping[str, Any], Mapping[str, Any]]:
    with writer_engine.connect() as lock_connection:
        transaction = lock_connection.begin()
        lock_connection.execute(
            text(
                "LOCK TABLE market_daily_prices IN ACCESS EXCLUSIVE MODE"
            )
        )
        try:
            created = _create_task(
                client,
                {
                    "query": (
                        "As of 2024-08-28 calculate NVIDIA share repurchase "
                        "event return versus SPY for 5 trading days."
                    ),
                    "filters": {
                        "companyCodes": ["NVDA"],
                        "asOf": "2024-08-28",
                        "eventTypes": ["share_repurchase"],
                        "documentTypes": ["10-Q"],
                        "benchmark": "SPY",
                        "windowSessions": 5,
                    },
                    "mode": "user",
                },
            )
            failed = _wait_for_terminal(
                client,
                created["snapshotUrl"],
                timeout_seconds=180,
            )
        finally:
            transaction.rollback()
    _require(failed["status"] == "FAILED", "timeout Task failure")
    error = cast(Mapping[str, Any], failed["error"])
    _require(error["code"] == "agent_market_sql_timeout", "timeout error code")
    _require(error["traceId"] == failed["traceId"], "timeout Trace ID")
    calls = cast(list[Mapping[str, Any]], failed["toolCalls"])
    _require(calls[0]["status"] == "COMPLETED", "search checkpoint")
    _require(calls[1]["status"] == "COMPLETED", "artifact checkpoint")
    _require(calls[2]["status"] == "FAILED", "market timeout step")

    response = client.post(
        f"/api/v1/research/tasks/{failed['taskId']}/retry-failed-step"
    )
    response.raise_for_status()
    created_retry = response.json()
    retried = _wait_for_terminal(client, created_retry["snapshotUrl"])
    _require(retried["status"] == "COMPLETED", "failed-step retry completion")
    _require(
        retried["operation"] == "RETRY_FAILED_STEP",
        "failed-step retry operation",
    )
    _require(retried["parentTaskId"] == failed["taskId"], "retry parent")
    _require(retried["rootTaskId"] == failed["taskId"], "retry root")
    _require(
        retried["retryFromCallId"] == "call_03_query_market_data",
        "retry target",
    )
    events = cast(list[Mapping[str, Any]], retried["events"])
    _require(
        sum(event["type"] == "tool.reused" for event in events) == 2,
        "safe checkpoint reuse",
    )
    return failed, retried


def _create_task(
    client: httpx.Client,
    payload: Mapping[str, Any],
) -> Mapping[str, Any]:
    response = client.post("/api/v1/research/tasks", json=payload)
    _require(response.status_code == 201, f"Task create: {response.text}")
    return cast(Mapping[str, Any], response.json())


def _wait_for_terminal(
    client: httpx.Client,
    snapshot_url: object,
    *,
    timeout_seconds: float = 180,
) -> Mapping[str, Any]:
    _require(isinstance(snapshot_url, str), "snapshot URL")
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        response = client.get(snapshot_url)
        response.raise_for_status()
        snapshot = cast(Mapping[str, Any], response.json())
        if snapshot["status"] in _TERMINAL:
            return snapshot
        time.sleep(0.5)
    raise TimeoutError(f"Task did not finish: {snapshot_url}")


def _market_audit(engine: Engine, task_id: object) -> Mapping[str, Any]:
    _require(isinstance(task_id, str), "audit Task ID")
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT status, error_code, rows_returned, "
                "transaction_read_only FROM market_query_audits "
                "WHERE task_id = :task_id ORDER BY started_at DESC LIMIT 1"
            ),
            {"task_id": task_id},
        ).mappings().one()
    return cast(Mapping[str, Any], row)


def _sqlstate(error: DBAPIError) -> str | None:
    current: BaseException | None = error
    visited: set[int] = set()
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        state = getattr(current, "sqlstate", None) or getattr(
            current,
            "pgcode",
            None,
        )
        if isinstance(state, str):
            return state
        current = current.__cause__ or current.__context__
    return None


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M18 validation failed: {label}")


if __name__ == "__main__":
    main()
