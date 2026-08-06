"""Stateless signed local sessions with double-submit CSRF binding."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SESSION_COOKIE_NAME = "alphalens_session"
CSRF_COOKIE_NAME = "alphalens_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


class SessionConfigurationError(RuntimeError):
    """Raised when production session configuration is unsafe."""


class _SessionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal["local-session-v1"]
    role: Literal["admin"]
    issued_at: int = Field(ge=0)
    expires_at: int = Field(ge=0)
    nonce: str = Field(min_length=32, max_length=160)
    csrf_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class IssuedSession:
    cookie_value: str
    csrf_token: str
    expires_at: datetime
    max_age_seconds: int


@dataclass(frozen=True)
class ResolvedSession:
    role: Literal["guest", "admin"]
    expires_at: datetime | None
    csrf_sha256: str | None

    @property
    def authenticated(self) -> bool:
        return self.role == "admin"


class LocalSessionService:
    """Issue and verify bounded local Admin sessions without server-side secrets."""

    def __init__(
        self,
        *,
        admin_password: str,
        signing_key: str,
        ttl_seconds: int,
        environment: Literal["development", "test", "production"],
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if ttl_seconds < 300 or ttl_seconds > 86400:
            raise SessionConfigurationError("Session TTL must remain between 5 minutes and 1 day.")
        if environment == "production" and (not admin_password or len(signing_key) < 32):
            raise SessionConfigurationError(
                "Production requires an Admin password and at least 32 signing-key characters."
            )
        self._admin_password = admin_password
        self._signing_key = (
            signing_key.encode("utf-8") if signing_key else secrets.token_bytes(32)
        )
        self._ttl_seconds = ttl_seconds
        self._now = now or (lambda: datetime.now(UTC))

    @property
    def admin_enabled(self) -> bool:
        return bool(self._admin_password)

    def issue_admin_session(self, password: str) -> IssuedSession | None:
        if not self._admin_password or not hmac.compare_digest(password, self._admin_password):
            return None
        now = self._normalized_now()
        expires_at = now + timedelta(seconds=self._ttl_seconds)
        csrf_token = secrets.token_urlsafe(32)
        payload = _SessionPayload(
            version="local-session-v1",
            role="admin",
            issued_at=int(now.timestamp()),
            expires_at=int(expires_at.timestamp()),
            nonce=secrets.token_urlsafe(32),
            csrf_sha256=hashlib.sha256(csrf_token.encode("utf-8")).hexdigest(),
        )
        encoded = _base64url_encode(_canonical_json_bytes(payload.model_dump(mode="json")))
        signature = _base64url_encode(self._sign(encoded.encode("ascii")))
        return IssuedSession(
            cookie_value=f"{encoded}.{signature}",
            csrf_token=csrf_token,
            expires_at=expires_at,
            max_age_seconds=self._ttl_seconds,
        )

    def resolve(self, cookie_value: str | None) -> ResolvedSession:
        if not cookie_value:
            return _guest()
        parts = cookie_value.split(".")
        if len(parts) != 2:
            return _guest()
        encoded, signature = parts
        try:
            provided_signature = _base64url_decode(signature)
            payload_bytes = _base64url_decode(encoded)
        except ValueError:
            return _guest()
        expected_signature = self._sign(encoded.encode("ascii"))
        if not hmac.compare_digest(provided_signature, expected_signature):
            return _guest()
        try:
            payload = _SessionPayload.model_validate(json.loads(payload_bytes))
        except (json.JSONDecodeError, ValueError, TypeError):
            return _guest()
        now = int(self._normalized_now().timestamp())
        if payload.issued_at > now + 30 or payload.expires_at <= now:
            return _guest()
        return ResolvedSession(
            role="admin",
            expires_at=datetime.fromtimestamp(payload.expires_at, tz=UTC),
            csrf_sha256=payload.csrf_sha256,
        )

    def csrf_valid(
        self,
        session: ResolvedSession,
        *,
        cookie_token: str | None,
        header_token: str | None,
    ) -> bool:
        if (
            not session.authenticated
            or session.csrf_sha256 is None
            or not cookie_token
            or not header_token
            or not hmac.compare_digest(cookie_token, header_token)
        ):
            return False
        return hmac.compare_digest(
            hashlib.sha256(header_token.encode("utf-8")).hexdigest(),
            session.csrf_sha256,
        )

    def _sign(self, payload: bytes) -> bytes:
        return hmac.new(self._signing_key, payload, hashlib.sha256).digest()

    def _normalized_now(self) -> datetime:
        value = self._now()
        if value.tzinfo is None:
            raise SessionConfigurationError("Session clock must be timezone-aware.")
        return value.astimezone(UTC)


def _guest() -> ResolvedSession:
    return ResolvedSession(role="guest", expires_at=None, csrf_sha256=None)


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _base64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _base64url_decode(value: str) -> bytes:
    if not value or any(character.isspace() for character in value):
        raise ValueError("invalid base64url value")
    padding = "=" * (-len(value) % 4)
    try:
        return base64.b64decode(
            value + padding,
            altchars=b"-_",
            validate=True,
        )
    except (ValueError, TypeError) as error:
        raise ValueError("invalid base64url value") from error
