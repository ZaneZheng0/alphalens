from alphalens_api.main import create_app
from fastapi.testclient import TestClient


def test_liveness_endpoint() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "api",
        "environment": "development",
    }


def test_readiness_endpoint() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
