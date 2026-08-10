# ruff: noqa: RUF001
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alphalens_api.main import create_app
from alphalens_api.settings import Settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
GOODWILL = "financials.goodwill_impairment.three_months_ended_2023_09_30"
REVENUE = "financials.revenue.three_months_ended_2023_09_30"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = Settings(
        environment="test",
        object_store_backend="local",
        local_object_store_root=ROOT / "data" / "raw",
    )
    with TestClient(create_app(settings=settings)) as value:
        yield value


def test_correction_foundation_exposes_reproduced_eval(client: TestClient) -> None:
    response = client.get("/api/v1/evaluations/corrections/foundation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "CORRECTION_TEMPORAL_FOUNDATION_VALID"
    assert payload["documentCount"] == 3
    assert payload["relationCount"] == 2
    assert payload["correctedFieldCount"] == 4
    assert payload["unchangedFieldCount"] == 1
    assert payload["aggregate"]["caseCount"] == 12
    assert payload["aggregate"]["passedCaseCount"] == 12
    assert payload["aggregate"]["futureLeakageRate"] == 0
    assert payload["aggregate"]["noSilentMergeAccuracy"] == 1
    assert payload["answerModelEnabled"] is False
    assert payload["productionApproved"] is False


def test_missing_as_of_returns_clarification_without_resolution(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={"query": "TransUnion Q3 2023 goodwill impairment correction"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "NEEDS_CLARIFICATION"
    assert payload["resolution"] is None
    assert payload["routing"]["asOfSource"] == "MISSING"
    assert payload["routing"]["fieldPath"] == GOODWILL
    assert payload["capabilityBoundary"]["answerModelEnabled"] is False


def test_original_only_as_of_excludes_future_correction_values(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "As of 2023-12-31, what goodwill impairment did TransUnion report?",
            "asOf": "2023-12-31",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    resolution = payload["resolution"]
    comparison = resolution["comparison"]
    assert payload["status"] == "RESOLVED"
    assert comparison["oldValue"] == "495.0"
    assert comparison["correctedValue"] is None
    assert comparison["adoptedValue"] == "495.0"
    assert comparison["valueSource"] == "ORIGINAL"
    assert resolution["availableDocumentIds"] == [
        "document_transunion_2023_q3_10q_original"
    ]
    assert {
        evidence["documentId"] for evidence in resolution["evidence"]
    } == {"document_transunion_2023_q3_10q_original"}
    correction = next(
        value for value in resolution["documents"] if value["role"] == "CORRECTION"
    )
    assert correction["availability"] == "NOT_YET_AVAILABLE"
    assert correction["versionStatus"] == "UNKNOWN"


def test_corrected_as_of_returns_old_new_adopted_and_server_locators(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "截至 2024-02-01，TransUnion Q3 2023 商誉减值的有效值是多少？",
            "asOf": "2024-02-01",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    resolution = payload["resolution"]
    comparison = resolution["comparison"]
    states = {value["role"]: value for value in resolution["documents"]}
    evidence = {value["evidenceId"]: value for value in resolution["evidence"]}
    assert comparison["oldValue"] == "495.0"
    assert comparison["correctedValue"] == "414.0"
    assert comparison["adoptedValue"] == "414.0"
    assert comparison["adjustment"] == "-81.0"
    assert comparison["valueSource"] == "CORRECTION"
    assert states["ORIGINAL"]["versionStatus"] == "PARTIALLY_CORRECTED"
    assert states["CORRECTION"]["versionStatus"] == "CORRECTION"
    assert resolution["fieldLevelCorrectionApplied"] is True
    assert resolution["documentLevelSupersessionApplied"] is False
    assert resolution["noSilentMerge"] is True
    old = evidence["evidence_tru_original_income_table"]
    corrected = evidence["evidence_tru_correction_income_table"]
    assert old["pageNumber"] == 5
    assert corrected["pageNumber"] == 12
    assert old["blockId"].endswith("p0005_b0003")
    assert corrected["blockId"].endswith("p0012_b0001")
    assert old["contentUrl"].startswith("/api/v1/documents/")
    assert corrected["bbox"]


def test_unchanged_revenue_remains_citable_from_original(client: TestClient) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "更正发布后，TransUnion Q3 2023 revenue 是否仍可引用原始 10-Q？",
            "asOf": "2024-02-01",
            "fieldPath": REVENUE,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    resolution = payload["resolution"]
    comparison = resolution["comparison"]
    assert comparison["oldValue"] == "968.7"
    assert comparison["correctedValue"] is None
    assert comparison["adoptedValue"] == "968.7"
    assert comparison["valueSource"] == "ORIGINAL"
    assert comparison["oldEvidenceId"] == "evidence_tru_original_revenue"
    assert resolution["preservedUnchangedFields"][0]["fieldPath"] == REVENUE


def test_later_supplement_confirms_without_replacing_adopted_value(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "截至 2024-10-25，后续 Filing 确认的 Q3 2023 商誉减值是多少？",
            "asOf": "2024-10-25",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    resolution = payload["resolution"]
    assert resolution["comparison"]["adoptedValue"] == "414.0"
    assert resolution["comparison"]["confirmationEvidenceIds"] == [
        "evidence_tru_supplement_comparative_table"
    ]
    assert resolution["availableDocumentIds"][-1] == (
        "document_transunion_2024_q3_10q_supplement"
    )
    assert any(
        value["relationType"] == "SUPPLEMENTS" and value["applied"]
        for value in resolution["relations"]
    )


def test_before_original_returns_no_document_and_no_evidence(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "截至 2023-10-23，TransUnion Q3 2023 商誉减值是多少？",
            "asOf": "2023-10-23",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "NO_DOCUMENT"
    assert payload["resolution"]["availableDocumentIds"] == []
    assert payload["resolution"]["evidence"] == []
    assert payload["resolution"]["comparison"]["adoptedValue"] is None


def test_unsupported_or_ambiguous_scope_fails_closed(client: TestClient) -> None:
    unsupported = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "What goodwill impairment did Apple report in Q3 2023?",
            "asOf": "2024-02-01",
            "companyCode": "AAPL",
        },
    )
    ambiguous = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": (
                "Compare TransUnion Q3 2023 goodwill impairment and revenue after "
                "the amendment."
            ),
            "asOf": "2024-02-01",
        },
    )

    assert unsupported.status_code == 422
    assert unsupported.json()["detail"]["code"] == "correction_company_unsupported"
    assert ambiguous.status_code == 422
    assert ambiguous.json()["detail"]["code"] == "correction_field_ambiguous"
