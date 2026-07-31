from alphalens_api.main import create_app
from alphalens_api.research.fixture import (
    CITATION_ID,
    SUPPORTED_QUERY,
    TASK_ID,
)
from fastapi.testclient import TestClient


def create_client() -> TestClient:
    return TestClient(create_app())


def test_supported_fixture_query_returns_completed_task() -> None:
    response = create_client().post(
        "/api/v1/research/tasks",
        json={
            "query": SUPPORTED_QUERY,
            "filters": {"companyCodes": ["AAPL"]},
            "mode": "fixture",
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        "taskId": TASK_ID,
        "status": "COMPLETED",
        "snapshotUrl": f"/api/v1/research/tasks/{TASK_ID}",
        "eventsUrl": None,
    }


def test_fixture_snapshot_exposes_structured_answer_and_server_citation() -> None:
    response = create_client().get(f"/api/v1/research/tasks/{TASK_ID}")

    assert response.status_code == 200
    snapshot = response.json()
    assert snapshot["execution"] == {
        "mode": "deterministic_fixture",
        "retrievalPerformed": False,
        "modelCalled": False,
        "citationResolution": "server_fixture",
    }
    assert snapshot["answer"]["status"] == "ANSWERABLE"
    assert snapshot["answer"]["claims"] == [
        {
            "claimId": "claim_buyback_authorization",
            "text": "该新增股票回购计划的董事会授权上限为 1,100 亿美元。",
            "evidenceIds": ["E1"],
            "supportStatus": "SUPPORTED",
        }
    ]
    assert snapshot["citations"][0]["citationId"] == CITATION_ID
    assert snapshot["citations"][0]["documentId"] == snapshot["documents"][0]["documentId"]
    claim_evidence_ids = set(snapshot["answer"]["claims"][0]["evidenceIds"])
    claim_citation_evidence_ids = {
        citation["evidenceId"]
        for citation in snapshot["citations"]
        if citation["claimId"] == snapshot["answer"]["claims"][0]["claimId"]
    }
    assert claim_evidence_ids <= claim_citation_evidence_ids


def test_citation_resolution_returns_trusted_source_metadata() -> None:
    response = create_client().get(f"/api/v1/citations/{CITATION_ID}")

    assert response.status_code == 200
    detail = response.json()
    assert detail["citation"]["pageNumber"] == 21
    assert "$110 billion" in detail["citation"]["quote"]
    assert detail["document"]["sourceName"] == "Apple Investor Relations"
    assert detail["document"]["sourceUrl"].startswith("https://")
    assert detail["document"]["sourceHash"] == (
        "sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4"
    )
    assert detail["document"]["contentUrl"] == (
        "/api/v1/documents/document_apple_2024_10k/content"
    )
    assert isinstance(detail["document"]["contentAvailable"], bool)


def test_unsupported_query_reports_fixture_boundary() -> None:
    response = create_client().post(
        "/api/v1/research/tasks",
        json={
            "query": "请分析另一家公司。",
            "filters": {"companyCodes": ["MSFT"]},
            "mode": "fixture",
        },
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": {
            "code": "fixture_query_not_supported",
            "message": "当前 Fixture 只支持界面中提供的固定研究问题。",
            "supportedQuery": SUPPORTED_QUERY,
        }
    }


def test_unknown_task_and_citation_return_not_found() -> None:
    client = create_client()

    task_response = client.get("/api/v1/research/tasks/task_missing")
    citation_response = client.get("/api/v1/citations/citation_missing")

    assert task_response.status_code == 404
    assert task_response.json()["detail"]["code"] == "fixture_task_not_found"
    assert citation_response.status_code == 404
    assert citation_response.json()["detail"]["code"] == "fixture_citation_not_found"
