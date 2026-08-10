from alphalens_api.main import create_app
from fastapi.testclient import TestClient


def test_liveness_endpoint() -> None:
    client = TestClient(create_app(readiness_probe=lambda: True))

    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "api",
        "environment": "development",
    }


def test_readiness_endpoint() -> None:
    client = TestClient(create_app(readiness_probe=lambda: True))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_fails_closed_when_a_dependency_is_unavailable() -> None:
    client = TestClient(create_app(readiness_probe=lambda: False))

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "service": "api",
        "environment": "development",
    }
