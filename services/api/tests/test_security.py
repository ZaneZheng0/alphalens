from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from alphalens_api.main import create_app
from alphalens_api.security.router import create_security_router
from alphalens_api.security.sessions import (
    CSRF_HEADER_NAME,
    LocalSessionService,
    SessionConfigurationError,
)
from alphalens_api.settings import Settings
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_local_session_rejects_unsafe_production_configuration() -> None:
    with pytest.raises(SessionConfigurationError, match="Production requires"):
        LocalSessionService(
            admin_password="",
            signing_key="short",
            ttl_seconds=3600,
            environment="production",
        )


def test_signed_session_fails_closed_on_tamper_and_expiry() -> None:
    now = datetime(2026, 8, 5, 12, 0, tzinfo=UTC)
    current = [now]
    service = LocalSessionService(
        admin_password="local-admin-password",
        signing_key="s" * 64,
        ttl_seconds=600,
        environment="test",
        now=lambda: current[0],
    )

    issued = service.issue_admin_session("local-admin-password")
    assert issued is not None
    assert service.resolve(issued.cookie_value).authenticated is True
    assert service.resolve(f"{issued.cookie_value}tampered").authenticated is False

    current[0] = now + timedelta(seconds=601)
    assert service.resolve(issued.cookie_value).authenticated is False


def test_admin_login_and_logout_require_double_submit_csrf() -> None:
    service = LocalSessionService(
        admin_password="local-admin-password",
        signing_key="s" * 64,
        ttl_seconds=3600,
        environment="test",
        now=lambda: datetime(2026, 8, 5, 12, 0, tzinfo=UTC),
    )
    client = _client(service)

    guest = client.get("/api/v1/auth/session")
    assert guest.status_code == 200
    assert guest.json()["role"] == "guest"

    invalid = client.post(
        "/api/v1/auth/admin-session",
        json={"password": "wrong"},
    )
    assert invalid.status_code == 401
    assert invalid.json()["detail"]["code"] == "local_admin_credentials_invalid"

    login = client.post(
        "/api/v1/auth/admin-session",
        json={"password": "local-admin-password"},
    )
    assert login.status_code == 200
    payload = login.json()
    assert payload["role"] == "admin"
    assert payload["authenticated"] is True
    csrf_token = payload["csrfToken"]
    assert isinstance(csrf_token, str)
    assert "HttpOnly" in login.headers.get_list("set-cookie")[0]
    assert all("SameSite=strict" in value for value in login.headers.get_list("set-cookie"))

    current = client.get("/api/v1/auth/session")
    assert current.json()["role"] == "admin"
    assert current.json()["csrfToken"] is None

    missing_csrf = client.delete("/api/v1/auth/session")
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["detail"]["code"] == "csrf_validation_failed"

    logout = client.delete(
        "/api/v1/auth/session",
        headers={CSRF_HEADER_NAME: csrf_token},
    )
    assert logout.status_code == 200
    assert logout.json()["role"] == "guest"


def test_admin_login_is_explicitly_disabled_without_a_password() -> None:
    service = LocalSessionService(
        admin_password="",
        signing_key="",
        ttl_seconds=3600,
        environment="development",
    )

    response = _client(service).post(
        "/api/v1/auth/admin-session",
        json={"password": "anything"},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "local_admin_disabled"


def test_main_app_requires_admin_for_debug_and_eval_routes() -> None:
    settings = Settings.model_validate(
        {
            "environment": "test",
            "local_admin_password": "local-admin-password",
            "session_signing_key": "s" * 64,
        }
    )
    with TestClient(create_app(settings=settings)) as client:
        guest = client.get("/api/v1/evaluations/retrieval/foundation")
        assert guest.status_code == 403
        assert guest.json()["detail"]["code"] == "admin_session_required"

        login = client.post(
            "/api/v1/auth/admin-session",
            json={"password": "local-admin-password"},
        )
        assert login.status_code == 200

        admin = client.get("/api/v1/evaluations/retrieval/foundation")
        assert admin.status_code == 200
        assert admin.json()["status"] == "FOUNDATION_READY"


def _client(service: LocalSessionService) -> TestClient:
    application = FastAPI()
    application.include_router(
        create_security_router(
            service,
            secure_cookies=False,
            cookie_path="/api/v1",
        ),
        prefix="/api/v1",
    )
    return TestClient(application)
