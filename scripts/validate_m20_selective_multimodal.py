"""Validate the complete M20 text-first selective multimodal slice."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_core.documents import (
    DocumentManifestCatalog,
    parse_document_ir_bytes,
)
from alphalens_core.multimodal import (
    LocalVisualAssetStore,
    MinioVisualAssetStore,
    StoredVisualAsset,
    VisualArtifact,
    load_multimodal_artifact_set,
    load_multimodal_config,
)
from alphalens_eval import (
    load_multimodal_eval_dataset,
    load_multimodal_eval_report,
    validate_multimodal_eval_report,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "multimodal" / "selective-multimodal-evidence-v1.json"
ARTIFACT_SET_PATH = ROOT / "data" / "corpora" / "apple-stock-performance-multimodal-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "multimodal-evidence-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "multimodal-evidence-foundation-v1.json"
RAW_ROOT = ROOT / "data" / "raw"
MANIFEST_DIRECTORY = ROOT / "data" / "manifests"

EXPECTED_CONFIG_FINGERPRINT = "cc68d33dfb530b3a428938c317939b0b0fa9dcb90aad6fd93fe24978c06ac354"
EXPECTED_RENDERER_FINGERPRINT = "73cacd7d7344d469fa8dd3cfe8e0e602f8a0a187551855c48bf5282b5c290d0f"
EXPECTED_ARTIFACT_SET_FINGERPRINT = (
    "48fe8078126b03047eae92ebc29870c6266e00facc0003a706e9c27b38a988af"
)
EXPECTED_DATASET_FINGERPRINT = "6751bb33a5fe56de76d2cf98ec92ce4682bb58e1533cd977e1418e68d77dc7f0"
EXPECTED_REPORT_FINGERPRINT = "e848dc89d013adb73bc32a384c76e20698144b500bd1d434a7dfb7a53d49002f"
EXPECTED_RUN_ID = "4100c91a1186a61089cb15ba8efda65f99aaae9871e4767e44f529b2b00818e4"
EXPECTED_ASSET_HASHES = {
    "page_image": "30e51b8b2a1e59269782c27024e38f201733d4257cbf5a39711e42df3e00ab5a",
    "chart": "1736dfefdcb1761da85817c58c7685d536da2167176138822ad146d2fc669ae2",
    "table": "25ae8c4eb93e3afdf7f224243d8397c4fec71002d8294a5e95bd7410e1a32cd0",
}
EXPECTED_FROZEN_API_STATES = {
    "/api/v1/evaluations/retrieval/foundation": "FOUNDATION_READY",
    "/api/v1/evaluations/embedding-selection/foundation": ("EMBEDDING_SELECTION_RECORDED"),
    "/api/v1/corpora/temporal/foundation": "TEMPORAL_CORPUS_READY",
    "/api/v1/indexes/foundation": "FOUNDATION_INDEX_PUBLISHED",
    "/api/v1/evaluations/retrieval/hybrid/foundation": ("HYBRID_RETRIEVAL_EVALUATED"),
    "/api/v1/evaluations/reranker-selection/foundation": ("RERANKER_SELECTION_RECORDED"),
    "/api/v1/evaluations/corrections/foundation": ("CORRECTION_TEMPORAL_FOUNDATION_VALID"),
}


def main() -> None:
    config = load_multimodal_config(CONFIG_PATH)
    artifact_set = load_multimodal_artifact_set(ARTIFACT_SET_PATH)
    dataset = load_multimodal_eval_dataset(DATASET_PATH)
    report = load_multimodal_eval_report(REPORT_PATH)
    _require(config.fingerprint == EXPECTED_CONFIG_FINGERPRINT, "config fingerprint")
    _require(
        config.renderer.fingerprint == EXPECTED_RENDERER_FINGERPRINT,
        "renderer fingerprint",
    )
    _require(
        artifact_set.fingerprint == EXPECTED_ARTIFACT_SET_FINGERPRINT,
        "ArtifactSet fingerprint",
    )
    _require(dataset.fingerprint == EXPECTED_DATASET_FINGERPRINT, "Dataset fingerprint")
    _require(report.fingerprint == EXPECTED_REPORT_FINGERPRINT, "Report fingerprint")
    _require(report.run_id == EXPECTED_RUN_ID, "Eval run ID")
    validate_multimodal_eval_report(
        report,
        dataset=dataset,
        artifact_set=artifact_set,
        config=config,
    )

    upstream = _validate_upstream(artifact_set)
    semantics = _validate_semantics(artifact_set)
    stores = _validate_visual_stores(artifact_set)
    api_base = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=api_base, timeout=120) as client:
        api = _validate_api(client)
        frozen = _validate_frozen_api_states(client)

    print(
        json.dumps(
            {
                "status": "M20_SELECTIVE_MULTIMODAL_EVIDENCE_VALID",
                "config_fingerprint": config.fingerprint,
                "renderer_fingerprint": config.renderer.fingerprint,
                "artifact_set_fingerprint": artifact_set.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "upstream": upstream,
                "semantics": semantics,
                "stores": stores,
                "api": api,
                "frozen_foundations": frozen,
                "case_count": report.aggregate.case_count,
                "passed_case_count": report.aggregate.passed_case_count,
                "trigger_precision": report.aggregate.trigger_precision,
                "trigger_recall": report.aggregate.trigger_recall,
                "failure_abstention_accuracy": (report.aggregate.failure_abstention_accuracy),
                "real_vlm_enabled": report.real_vlm_enabled,
                "production_approved": report.production_approved,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _validate_upstream(artifact_set: Any) -> dict[str, object]:
    document = artifact_set.document
    manifest = DocumentManifestCatalog(MANIFEST_DIRECTORY).load_manifest(
        document.manifest_file_name
    )
    _require(manifest.document.document_id == document.document_id, "Manifest document")
    _require(
        manifest.document.source.expected_sha256 == document.source_sha256,
        "Manifest source hash",
    )
    source_path = _only_payload(
        RAW_ROOT / "documents" / document.document_id / "source",
        suffix=".pdf",
    )
    source_payload = source_path.read_bytes()
    _require(source_payload.startswith(b"%PDF-"), "source PDF magic")
    _require(
        hashlib.sha256(source_payload).hexdigest() == document.source_sha256,
        "source PDF hash",
    )
    _require(
        len(source_payload) == manifest.document.source.expected_size_bytes,
        "source PDF size",
    )
    document_ir_path = _only_payload(
        RAW_ROOT / "documents" / document.document_id / "derived" / "document-ir",
        suffix=".json",
    )
    document_ir_payload = document_ir_path.read_bytes()
    _require(
        hashlib.sha256(document_ir_payload).hexdigest() == document.document_ir_sha256,
        "DocumentIR hash",
    )
    document_ir = parse_document_ir_bytes(document_ir_payload)
    _require(len(document_ir.pages) > 22, "DocumentIR target page")
    page = document_ir.pages[22]
    page_block_ids = {value.block_id for value in page.blocks}
    _require(page.page_index == 22 and page.page_number == 23, "page identity")
    for artifact in artifact_set.artifacts:
        _require(
            set(artifact.source_block_ids) <= page_block_ids,
            f"Artifact source Blocks {artifact.artifact_id}",
        )
    return {
        "document_id": document.document_id,
        "source_bytes": len(source_payload),
        "source_sha256": document.source_sha256,
        "document_ir_sha256": document.document_ir_sha256,
        "page_count": len(document_ir.pages),
        "target_page_index": page.page_index,
        "target_page_number": page.page_number,
        "target_page_block_count": len(page.blocks),
    }


def _validate_semantics(artifact_set: Any) -> dict[str, object]:
    artifacts = {value.artifact_type: value for value in artifact_set.artifacts}
    _require(set(artifacts) == {"page_image", "chart", "table"}, "artifact types")
    _require(
        {value.page_index for value in artifact_set.artifacts} == {22},
        "one targeted page",
    )
    _require(
        artifacts["chart"].bbox.model_dump()
        == {
            "x0": 0.080882,
            "y0": 0.157828,
            "x1": 0.918301,
            "y1": 0.593434,
        },
        "chart BBox",
    )
    _require(
        artifacts["table"].bbox.model_dump()
        == {
            "x0": 0.080882,
            "y0": 0.606061,
            "x1": 0.918301,
            "y1": 0.700758,
        },
        "table BBox",
    )
    cells = {(value.series_key, value.period_label): value for value in artifact_set.table.cells}
    expected = {
        "apple_inc": Decimal(430),
        "sp500_index": Decimal(210),
        "dow_jones_us_technology_supersector_index": Decimal(322),
    }
    for series_key, value in expected.items():
        cell = cells[(series_key, "September 2024")]
        _require(cell.value == value, f"table value {series_key}")
        _require(cell.column_index == 6, f"table column {series_key}")
        chart_series = next(
            item for item in artifact_set.chart.series if item.series_key == series_key
        )
        point = next(item for item in chart_series.points if item.period_label == "September 2024")
        _require(point.value == value, f"chart/table parity {series_key}")
    _require(artifact_set.answer_model_enabled is False, "answer model disabled")
    _require(artifact_set.real_vlm_enabled is False, "real VLM disabled")
    return {
        "artifact_count": len(artifact_set.artifacts),
        "targeted_page_indexes": [22],
        "chart_bbox": artifacts["chart"].bbox.model_dump(),
        "table_bbox": artifacts["table"].bbox.model_dump(),
        "september_2024_values": {key: str(value) for key, value in expected.items()},
        "text_evidence_count": len(artifact_set.text_evidence),
    }


def _validate_visual_stores(artifact_set: Any) -> dict[str, object]:
    local = LocalVisualAssetStore(RAW_ROOT)
    minio = MinioVisualAssetStore(
        endpoint=os.getenv("ALPHALENS_MINIO_ENDPOINT", "127.0.0.1:9000"),
        access_key=os.getenv("ALPHALENS_MINIO_ACCESS_KEY", "alphalens"),
        secret_key=os.getenv("ALPHALENS_MINIO_SECRET_KEY", "change-me-now"),
        bucket_name=os.getenv(
            "ALPHALENS_MINIO_DOCUMENT_BUCKET",
            "alphalens-documents",
        ),
        secure=os.getenv("ALPHALENS_MINIO_SECURE", "false").lower() == "true",
    )
    summaries: list[dict[str, object]] = []
    for artifact in artifact_set.artifacts:
        _require(
            artifact.asset_sha256 == EXPECTED_ASSET_HASHES[artifact.artifact_type],
            f"asset hash constant {artifact.artifact_type}",
        )
        local_stored = local.stat(artifact.object_key)
        minio_stored = minio.stat(artifact.object_key)
        _require(local_stored is not None, f"local asset {artifact.artifact_id}")
        _require(minio_stored is not None, f"MinIO asset {artifact.artifact_id}")
        assert local_stored is not None and minio_stored is not None
        _validate_stored(artifact, local_stored)
        _validate_stored(artifact, minio_stored)
        local_payload = b"".join(local.iter_bytes(artifact.object_key))
        minio_payload = b"".join(minio.iter_bytes(artifact.object_key))
        _require(local_payload == minio_payload, f"Local/MinIO bytes {artifact.artifact_id}")
        _require(
            hashlib.sha256(local_payload).hexdigest() == artifact.asset_sha256,
            f"PNG SHA-256 {artifact.artifact_id}",
        )
        width, height = _png_dimensions(local_payload)
        _require(
            (width, height) == (artifact.width_px, artifact.height_px),
            f"PNG dimensions {artifact.artifact_id}",
        )
        summaries.append(
            {
                "artifact_id": artifact.artifact_id,
                "artifact_type": artifact.artifact_type,
                "bytes": len(local_payload),
                "sha256": artifact.asset_sha256,
                "width_px": width,
                "height_px": height,
                "local_minio_equal": True,
            }
        )
    return {"asset_count": len(summaries), "assets": summaries}


def _validate_api(client: httpx.Client) -> dict[str, object]:
    health = client.get("/api/v1/health/ready")
    health.raise_for_status()
    foundation_response = client.get("/api/v1/evaluations/multimodal/foundation")
    foundation_response.raise_for_status()
    foundation = cast(Mapping[str, Any], foundation_response.json())
    _require(
        foundation["artifactSetFingerprint"] == EXPECTED_ARTIFACT_SET_FINGERPRINT,
        "API ArtifactSet fingerprint",
    )
    _require(
        cast(Mapping[str, Any], foundation["aggregate"])["passedCaseCount"] == 12,
        "API Eval cases",
    )

    chart = _post_query(
        client,
        {
            "query": "What does the stock performance chart show for September 2024?",
            "requestedPeriod": "September 2024",
            "requestedSeriesKeys": [
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ],
        },
    )
    table = _post_query(
        client,
        {
            "query": "Return the exact September 2024 values for all three series.",
            "requestedPeriod": "September 2024",
            "requestedSeriesKeys": [
                "apple_inc",
                "sp500_index",
                "dow_jones_us_technology_supersector_index",
            ],
        },
    )
    text_only = _post_query(
        client,
        {"query": "What warning accompanies the historical performance disclosure?"},
    )
    failure = _post_query(
        client,
        {
            "query": "Use the chart to predict Apple's September 2025 value.",
            "requestedPeriod": "September 2025",
            "requestedSeriesKeys": ["apple_inc"],
            "predictionRequested": True,
        },
    )
    _require(chart["status"] == "VERIFIED", "API chart verified")
    _require(table["status"] == "VERIFIED", "API table verified")
    _require(text_only["status"] == "TEXT_ONLY", "API text only")
    _require(failure["status"] == "FAILED", "API visual failure")
    chart_values = cast(
        list[Mapping[str, Any]],
        cast(Mapping[str, Any], chart["inspection"])["numericValues"],
    )
    _require(
        [value["value"] for value in chart_values] == ["430", "210", "322"],
        "API validated values",
    )
    _require(
        all(value["columnIndex"] == 6 for value in chart_values),
        "API table Cell columns",
    )
    _require(
        cast(Mapping[str, Any], chart["routing"])["targetPageIndexes"] == [22],
        "API target page",
    )
    _require(
        cast(Mapping[str, Any], text_only["routing"])["visualCallCount"] == 0,
        "API text-only zero calls",
    )
    _require(
        cast(Mapping[str, Any], text_only["inspection"])["numericValues"] == [],
        "API text-only zero numbers",
    )
    failure_inspection = cast(Mapping[str, Any], failure["inspection"])
    _require(
        failure_inspection["failureCode"] == "VISUAL_PREDICTION_NOT_SUPPORTED",
        "API failure code",
    )
    _require(failure_inspection["numericValues"] == [], "API failure zero numbers")

    chart_artifact = next(
        cast(Mapping[str, Any], value)
        for value in cast(list[object], chart["artifacts"])
        if cast(Mapping[str, Any], value)["artifactType"] == "chart"
    )
    content_url = cast(str, chart_artifact["contentUrl"])
    png = client.get(content_url, headers={"Range": "bytes=0-7"})
    png.raise_for_status()
    _require(png.status_code == 206, "API PNG byte range")
    _require(png.content == b"\x89PNG\r\n\x1a\n", "API PNG magic")
    _require("immutable" in png.headers["cache-control"], "API PNG immutable cache")
    _require(png.headers["etag"].startswith('"sha256-'), "API PNG ETag")
    document = cast(Mapping[str, Any], chart["document"])
    _require(document["contentAvailable"] is True, "API source PDF available")
    pdf = client.get(cast(str, document["contentUrl"]), headers={"Range": "bytes=0-4"})
    pdf.raise_for_status()
    _require(pdf.content == b"%PDF-", "API source PDF magic")
    return {
        "foundation_status": foundation["status"],
        "chart_status": chart["status"],
        "table_status": table["status"],
        "text_only_status": text_only["status"],
        "failure_status": failure["status"],
        "validated_values": [value["value"] for value in chart_values],
        "target_page_indexes": cast(Mapping[str, Any], chart["routing"])["targetPageIndexes"],
        "png_range_status": png.status_code,
        "pdf_range_status": pdf.status_code,
    }


def _validate_frozen_api_states(client: httpx.Client) -> dict[str, str]:
    values: dict[str, str] = {}
    for path, expected_status in EXPECTED_FROZEN_API_STATES.items():
        response = client.get(path)
        response.raise_for_status()
        payload = cast(Mapping[str, Any], response.json())
        _require(payload["status"] == expected_status, f"frozen API status {path}")
        values[path] = cast(str, payload["status"])
    return values


def _post_query(
    client: httpx.Client,
    payload: Mapping[str, object],
) -> Mapping[str, Any]:
    response = client.post("/api/v1/multimodal/query", json=dict(payload))
    response.raise_for_status()
    return cast(Mapping[str, Any], response.json())


def _validate_stored(artifact: VisualArtifact, stored: StoredVisualAsset) -> None:
    _require(stored.object_key == artifact.object_key, "stored object key")
    _require(stored.artifact_id == artifact.artifact_id, "stored Artifact ID")
    _require(stored.document_id == artifact.document_id, "stored document ID")
    _require(stored.source_sha256 == artifact.source_sha256, "stored source hash")
    _require(
        stored.document_ir_sha256 == artifact.document_ir_sha256,
        "stored DocumentIR hash",
    )
    _require(
        stored.renderer_fingerprint == artifact.renderer_fingerprint,
        "stored renderer fingerprint",
    )
    _require(stored.asset_sha256 == artifact.asset_sha256, "stored asset hash")
    _require(stored.size_bytes == artifact.asset_size_bytes, "stored asset size")
    _require(
        (stored.width_px, stored.height_px) == (artifact.width_px, artifact.height_px),
        "stored dimensions",
    )


def _png_dimensions(payload: bytes) -> tuple[int, int]:
    _require(
        len(payload) >= 24
        and payload.startswith(b"\x89PNG\r\n\x1a\n")
        and payload[12:16] == b"IHDR",
        "PNG IHDR",
    )
    return (
        int.from_bytes(payload[16:20], "big"),
        int.from_bytes(payload[20:24], "big"),
    )


def _only_payload(root: Path, *, suffix: str) -> Path:
    values = tuple(
        value for value in root.rglob(f"*{suffix}") if not value.name.endswith(".metadata.json")
    )
    if len(values) != 1:
        raise RuntimeError(f"Expected one {suffix} payload below {root}, found {len(values)}")
    return values[0]


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M20 validation failed: {label}")


if __name__ == "__main__":
    main()
