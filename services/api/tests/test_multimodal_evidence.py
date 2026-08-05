"""API acceptance tests for selective multimodal Evidence."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from alphalens_api.documents.service import DocumentService
from alphalens_api.multimodal.router import create_multimodal_router
from alphalens_api.multimodal.service import SelectiveMultimodalService
from alphalens_core.documents import (
    DocumentManifestCatalog,
    LocalDocumentObjectStore,
)
from alphalens_core.multimodal import (
    StoredVisualAsset,
    VisualAssetWriteResult,
    load_multimodal_artifact_set,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_SET_PATH = ROOT / "data" / "corpora" / "apple-stock-performance-multimodal-v1.json"
CONFIG_PATH = ROOT / "configs" / "multimodal" / "selective-multimodal-evidence-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "multimodal-evidence-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "multimodal-evidence-foundation-v1.json"
CHART_ID = "artifact_document_apple_2024_10k_p0023_chart_00"


class _FakeVisualAssetStore:
    def __init__(self, *, missing_artifact_id: str | None = None) -> None:
        artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
        self._assets: dict[str, StoredVisualAsset] = {}
        self._payloads: dict[str, bytes] = {}
        for artifact in artifact_set.artifacts:
            if artifact.artifact_id == missing_artifact_id:
                continue
            self._assets[artifact.object_key] = StoredVisualAsset(
                object_key=artifact.object_key,
                artifact_id=artifact.artifact_id,
                document_id=artifact.document_id,
                source_sha256=artifact.source_sha256,
                document_ir_sha256=artifact.document_ir_sha256,
                renderer_fingerprint=artifact.renderer_fingerprint,
                asset_sha256=artifact.asset_sha256,
                size_bytes=artifact.asset_size_bytes,
                width_px=artifact.width_px,
                height_px=artifact.height_px,
                content_type="image/png",
                stored_at=datetime(2026, 8, 5, tzinfo=UTC),
            )
            self._payloads[artifact.object_key] = b"\x89PNG\r\n\x1a\n" + bytes(
                max(0, artifact.asset_size_bytes - 8)
            )

    def ensure_ready(self) -> None:
        return None

    def stat(self, object_key: str) -> StoredVisualAsset | None:
        return self._assets.get(object_key)

    def put_bytes(
        self,
        *,
        object_key: str,
        payload: bytes,
        artifact_id: str,
        document_id: str,
        source_sha256: str,
        document_ir_sha256: str,
        renderer_fingerprint: str,
        width_px: int,
        height_px: int,
    ) -> VisualAssetWriteResult:
        raise AssertionError(
            (
                object_key,
                payload,
                artifact_id,
                document_id,
                source_sha256,
                document_ir_sha256,
                renderer_fingerprint,
                width_px,
                height_px,
            )
        )

    def iter_bytes(
        self,
        object_key: str,
        *,
        offset: int = 0,
        length: int | None = None,
        chunk_size: int = 1024 * 1024,
    ) -> Iterator[bytes]:
        payload = self._payloads[object_key]
        end = len(payload) if length is None else offset + length
        for cursor in range(offset, end, chunk_size):
            yield payload[cursor : min(cursor + chunk_size, end)]


def test_chart_query_returns_validated_three_series_values(tmp_path: Path) -> None:
    response = _client(tmp_path).post(
        "/api/v1/multimodal/query",
        json={
            "query": "What does the stock performance chart show for September 2024?",
            "requestedPeriod": "September 2024",
            "requestedSeriesKeys": [
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "VERIFIED"
    assert payload["routing"]["triggered"] is True
    assert payload["routing"]["targetPageIndexes"] == [22]
    assert payload["routing"]["visualCallCount"] == 1
    assert payload["inspection"]["providerCalled"] is True
    assert payload["inspection"]["modelCalled"] is False
    assert [value["value"] for value in payload["inspection"]["numericValues"]] == [
        "430",
        "210",
        "322",
    ]
    assert all(
        value["sourceTableArtifactId"] == "artifact_document_apple_2024_10k_p0023_table_00"
        for value in payload["inspection"]["numericValues"]
    )
    chart = next(value for value in payload["artifacts"] if value["artifactType"] == "chart")
    assert chart["pageNumber"] == 23
    assert chart["bbox"] == {
        "x0": 0.080882,
        "y0": 0.157828,
        "x1": 0.918301,
        "y1": 0.593434,
    }
    assert payload["capabilityBoundary"]["realVlmEnabled"] is False


def test_text_only_query_skips_visual_provider(tmp_path: Path) -> None:
    response = _client(tmp_path).post(
        "/api/v1/multimodal/query",
        json={"query": "What warning accompanies the historical performance disclosure?"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "TEXT_ONLY"
    assert payload["routing"]["mode"] == "TEXT_ONLY"
    assert payload["routing"]["visualCallCount"] == 0
    assert payload["inspection"]["status"] == "NOT_CALLED"
    assert payload["inspection"]["numericValues"] == []
    assert payload["textEvidence"]


def test_prediction_failure_preserves_text_and_zero_numbers(tmp_path: Path) -> None:
    response = _client(tmp_path).post(
        "/api/v1/multimodal/query",
        json={
            "query": "Use the chart to predict Apple's September 2025 value.",
            "requestedPeriod": "September 2025",
            "requestedSeriesKeys": ["apple_inc"],
            "predictionRequested": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "FAILED"
    assert payload["inspection"]["failureCode"] == ("VISUAL_PREDICTION_NOT_SUPPORTED")
    assert payload["inspection"]["numericValues"] == []
    assert payload["textEvidence"]
    assert payload["document"]["contentUrl"].endswith("/documents/document_apple_2024_10k/content")


def test_missing_chart_asset_fails_without_calling_provider(tmp_path: Path) -> None:
    response = _client(tmp_path, missing_artifact_id=CHART_ID).post(
        "/api/v1/multimodal/query",
        json={
            "query": "Show the stock performance chart values.",
            "requestedPeriod": "September 2024",
            "requestedSeriesKeys": ["apple_inc"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "FAILED"
    assert payload["routing"]["visualCallCount"] == 0
    assert payload["inspection"]["providerCalled"] is False
    assert payload["inspection"]["failureCode"] == "VISUAL_ARTIFACT_UNAVAILABLE"
    assert payload["inspection"]["numericValues"] == []


def test_artifact_content_supports_immutable_single_range(tmp_path: Path) -> None:
    client = _client(tmp_path)
    response = client.get(
        f"/api/v1/multimodal/artifacts/{CHART_ID}/content",
        headers={"Range": "bytes=0-7"},
    )

    assert response.status_code == 206
    assert response.content == b"\x89PNG\r\n\x1a\n"
    assert response.headers["content-type"] == "image/png"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["cache-control"].endswith("immutable")
    assert response.headers["content-range"].startswith("bytes 0-7/")
    assert response.headers["etag"].startswith('"sha256-')


def test_multimodal_foundation_exposes_reproduced_eval(tmp_path: Path) -> None:
    response = _client(tmp_path).get("/api/v1/evaluations/multimodal/foundation")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "MULTIMODAL_EVIDENCE_FOUNDATION_VALID"
    assert payload["artifactCount"] == 3
    assert payload["targetPageIndexes"] == [22]
    assert payload["aggregate"]["caseCount"] == 12
    assert payload["aggregate"]["passedCaseCount"] == 12
    assert payload["aggregate"]["triggerPrecision"] == 1
    assert payload["aggregate"]["failureAbstentionAccuracy"] == 1
    assert payload["realVlmEnabled"] is False
    assert payload["productionApproved"] is False


def _client(
    tmp_path: Path,
    *,
    missing_artifact_id: str | None = None,
) -> TestClient:
    document_service = DocumentService(
        catalog=DocumentManifestCatalog(ROOT / "data" / "manifests"),
        object_store=LocalDocumentObjectStore(tmp_path / "documents"),
        api_prefix="/api/v1",
    )
    service = SelectiveMultimodalService(
        artifact_set_path=ARTIFACT_SET_PATH,
        config_path=CONFIG_PATH,
        eval_dataset_path=DATASET_PATH,
        eval_report_path=REPORT_PATH,
        visual_asset_store=_FakeVisualAssetStore(missing_artifact_id=missing_artifact_id),
        document_service=document_service,
        api_prefix="/api/v1",
    )
    application = FastAPI()
    application.include_router(create_multimodal_router(service), prefix="/api/v1")
    return TestClient(application)
