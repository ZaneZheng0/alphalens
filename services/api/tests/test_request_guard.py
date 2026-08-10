from __future__ import annotations

from collections import deque

from alphalens_api.security.middleware import (
    InMemoryRequestGuardMiddleware,
    RequestGuardConfig,
    _reclaim_expired_entries,
)
from alphalens_api.security.sessions import SESSION_COOKIE_NAME, LocalSessionService
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient


def test_request_guard_adds_trace_security_headers_and_rate_limits() -> None:
    clock = [100.0]
    client = _client(clock=clock)

    first = client.get("/api/v1/value")
    second = client.get("/api/v1/value")
    limited = client.get("/api/v1/value")

    assert first.status_code == 200
    assert second.status_code == 200
    assert len(first.headers["x-trace-id"]) == 32
    assert first.headers["x-content-type-options"] == "nosniff"
    assert first.headers["referrer-policy"] == "no-referrer"
    assert limited.status_code == 429
    assert limited.json()["detail"]["code"] == "request_rate_limited"
    assert limited.headers["retry-after"] == "10"
    assert limited.headers["x-ratelimit-limit"] == "2"

    clock[0] = 111.0
    assert client.get("/api/v1/value").status_code == 200


def test_request_guard_rejects_oversized_body_before_route_execution() -> None:
    client = _client(clock=[100.0])

    response = client.post(
        "/api/v1/echo",
        content=b"x" * 65,
        headers={"Content-Type": "application/octet-stream"},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "request_body_too_large"


def test_request_guard_uses_separate_bounded_task_bucket() -> None:
    client = _client(clock=[100.0])

    assert client.post("/api/v1/research/tasks").status_code == 200
    limited = client.post("/api/v1/research/tasks")

    assert limited.status_code == 429
    assert limited.headers["x-ratelimit-limit"] == "1"


def test_valid_admin_cookie_receives_admin_read_limit() -> None:
    service = _service()
    issued = service.issue_admin_session("local-admin-password")
    assert issued is not None
    client = _client(clock=[100.0], service=service)
    client.cookies.set(
        SESSION_COOKIE_NAME,
        issued.cookie_value,
        path="/api/v1",
    )

    for _ in range(4):
        assert client.get("/api/v1/value").status_code == 200
    limited = client.get("/api/v1/value")

    assert limited.status_code == 429
    assert limited.headers["x-ratelimit-limit"] == "4"


def test_request_guard_reclaims_inactive_client_buckets() -> None:
    entries = {
        "expired-a": deque([1.0, 2.0]),
        "expired-b": deque([5.0]),
        "active": deque([11.0]),
    }

    removed = _reclaim_expired_entries(entries, cutoff=10.0, limit=1000)

    assert removed == 2
    assert entries == {"active": deque([11.0])}


def _client(
    *,
    clock: list[float],
    service: LocalSessionService | None = None,
) -> TestClient:
    session_service = service or _service()
    app = FastAPI()

    @app.get("/api/v1/value")
    def value() -> dict[str, bool]:
        return {"ok": True}

    @app.post("/api/v1/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"bytes": len(await request.body())}

    @app.post("/api/v1/research/tasks")
    def create_task() -> dict[str, bool]:
        return {"accepted": True}

    app.add_middleware(
        InMemoryRequestGuardMiddleware,
        service=session_service,
        config=RequestGuardConfig(
            body_max_bytes=64,
            window_seconds=10,
            guest_read_limit=2,
            admin_read_limit=4,
            guest_mutation_limit=2,
            admin_mutation_limit=4,
            guest_task_limit=1,
            admin_task_limit=3,
        ),
        clock=lambda: clock[0],
    )
    return TestClient(app)


def _service() -> LocalSessionService:
    return LocalSessionService(
        admin_password="local-admin-password",
        signing_key="s" * 64,
        ttl_seconds=3600,
        environment="test",
    )
