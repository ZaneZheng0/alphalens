"""Single-node request size, rate-limit, Trace, and response security boundary."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp

from alphalens_api.security.sessions import SESSION_COOKIE_NAME, LocalSessionService


@dataclass(frozen=True)
class RequestGuardConfig:
    body_max_bytes: int
    window_seconds: int
    guest_read_limit: int
    admin_read_limit: int
    guest_mutation_limit: int
    admin_mutation_limit: int
    guest_task_limit: int
    admin_task_limit: int

    def __post_init__(self) -> None:
        values = (
            self.body_max_bytes,
            self.window_seconds,
            self.guest_read_limit,
            self.admin_read_limit,
            self.guest_mutation_limit,
            self.admin_mutation_limit,
            self.guest_task_limit,
            self.admin_task_limit,
        )
        if any(value < 1 for value in values):
            raise ValueError("Request guard limits must be positive.")


class InMemoryRequestGuardMiddleware(BaseHTTPMiddleware):
    """Bound one local API process without claiming distributed protection."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        service: LocalSessionService,
        config: RequestGuardConfig,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(app)
        self._service = service
        self._config = config
        self._clock = clock
        self._entries: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        trace_id = uuid4().hex
        request.state.trace_id = trace_id
        if request.url.path.endswith("/health/live") or request.url.path.endswith(
            "/health/ready"
        ):
            return _secure(await call_next(request), trace_id=trace_id)

        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                declared_size = int(content_length)
            except ValueError:
                return _error(
                    status_code=400,
                    code="content_length_invalid",
                    message="请求 Content-Length 无效。",
                    trace_id=trace_id,
                )
            if declared_size < 0 or declared_size > self._config.body_max_bytes:
                return _error(
                    status_code=413,
                    code="request_body_too_large",
                    message="请求体超过本地安全边界。",
                    trace_id=trace_id,
                )
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            body = await request.body()
            if len(body) > self._config.body_max_bytes:
                return _error(
                    status_code=413,
                    code="request_body_too_large",
                    message="请求体超过本地安全边界。",
                    trace_id=trace_id,
                )

        session = self._service.resolve(request.cookies.get(SESSION_COOKIE_NAME))
        bucket = _bucket(request)
        limit = _limit(self._config, role=session.role, bucket=bucket)
        client = request.client.host if request.client is not None else "unknown"
        key = f"{client}:{session.role}:{bucket}"
        retry_after = self._admit(key=key, limit=limit)
        if retry_after is not None:
            response = _error(
                status_code=429,
                code="request_rate_limited",
                message="请求超过本地速率边界, 请稍后重试。",
                trace_id=trace_id,
            )
            response.headers["Retry-After"] = str(retry_after)
            response.headers["X-RateLimit-Limit"] = str(limit)
            response.headers["X-RateLimit-Remaining"] = "0"
            return response

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        return _secure(response, trace_id=trace_id)

    def _admit(self, *, key: str, limit: int) -> int | None:
        now = self._clock()
        cutoff = now - self._config.window_seconds
        with self._lock:
            if len(self._entries) >= 10000:
                _reclaim_expired_entries(self._entries, cutoff=cutoff, limit=1000)
            values = self._entries[key]
            while values and values[0] <= cutoff:
                values.popleft()
            if len(values) >= limit:
                return max(1, math.ceil(values[0] + self._config.window_seconds - now))
            values.append(now)
            if len(self._entries) > 10000:
                _reclaim_expired_entries(self._entries, cutoff=cutoff, limit=1000)
            return None


def _bucket(request: Request) -> Literal["read", "mutation", "task"]:
    if request.method == "POST" and request.url.path.endswith("/research/tasks"):
        return "task"
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return "read"
    return "mutation"


def _reclaim_expired_entries(
    entries: dict[str, deque[float]],
    *,
    cutoff: float,
    limit: int,
) -> int:
    """Remove inactive client buckets without changing active rate limits."""

    stale_keys = [
        key
        for key, values in entries.items()
        if not values or values[-1] <= cutoff
    ][:limit]
    for key in stale_keys:
        entries.pop(key, None)
    return len(stale_keys)


def _limit(
    config: RequestGuardConfig,
    *,
    role: Literal["guest", "admin"],
    bucket: Literal["read", "mutation", "task"],
) -> int:
    if bucket == "task":
        return config.admin_task_limit if role == "admin" else config.guest_task_limit
    if bucket == "mutation":
        return config.admin_mutation_limit if role == "admin" else config.guest_mutation_limit
    return config.admin_read_limit if role == "admin" else config.guest_read_limit


def _error(
    *,
    status_code: int,
    code: str,
    message: str,
    trace_id: str,
) -> Response:
    response = JSONResponse(
        status_code=status_code,
        content={
            "detail": {
                "code": code,
                "message": message,
                "traceId": trace_id,
            }
        },
    )
    return _secure(response, trace_id=trace_id)


def _secure(response: Response, *, trace_id: str) -> Response:
    response.headers["X-Trace-ID"] = trace_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response
