from pathlib import Path

from alphalens_api.corpora.router import create_corpus_router
from alphalens_api.corpora.service import TemporalCorpusFoundationService
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.temporal import (
    canonical_temporal_batch_report_bytes,
    load_temporal_batch_report,
)
from alphalens_eval import canonical_gold_dataset_bytes, load_gold_dataset
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_temporal_corpus_foundation_projects_verified_timelines() -> None:
    response = _create_client().get(
        "/api/v1/corpora/temporal/foundation"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "TEMPORAL_CORPUS_READY"
    assert detail["corpus"]["companyCount"] == 2
    assert detail["corpus"]["documentCount"] == 10
    assert detail["corpus"]["eventCount"] == 2
    assert detail["corpus"]["relationCount"] == 8
    assert detail["corpus"]["developmentDocumentCount"] == 6
    assert detail["corpus"]["heldOutDocumentCount"] == 4
    assert detail["pipeline"]["sourceArtifactsVerified"] is True
    assert detail["pipeline"]["documentIrArtifactsVerified"] is True
    assert detail["pipeline"]["chunkSetArtifactsVerified"] is True
    assert detail["pipeline"]["relationEvidenceBlocksVerified"] is True
    assert detail["dataset"]["sourceDocumentCount"] == 10
    assert detail["dataset"]["caseCount"] == 16
    assert detail["dataset"]["evidenceCount"] == 21
    assert detail["dataset"]["hardNegativeCount"] == 16
    assert detail["dataset"]["developmentCaseCount"] == 8
    assert detail["dataset"]["heldOutCaseCount"] == 8
    timelines = {
        timeline["companyCode"]: timeline
        for timeline in detail["timelines"]
    }
    assert len(timelines["AAPL"]["documents"]) == 6
    assert len(timelines["AAPL"]["relations"]) == 5
    assert timelines["AAPL"]["split"] == "development"
    assert len(timelines["NVDA"]["documents"]) == 4
    assert len(timelines["NVDA"]["relations"]) == 3
    assert timelines["NVDA"]["split"] == "held_out"
    assert (
        detail["capabilityBoundary"]["modelSelectionStatus"]
        == "MODEL_SELECTION_NOT_RUN"
    )
    assert (
        detail["capabilityBoundary"]["adversarialSplitStatus"]
        == "ADVERSARIAL_SPLIT_DEFERRED"
    )
    assert detail["capabilityBoundary"]["temporalRagAvailable"] is False
    assert (
        detail["capabilityBoundary"]["productRetrievalAvailable"] is False
    )


def test_temporal_corpus_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    response = _create_client(
        batch_report_path=tmp_path / "missing-report.json"
    ).get("/api/v1/corpora/temporal/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "temporal_corpus_foundation_integrity_error"
    )


def test_temporal_corpus_foundation_fails_closed_on_dataset_source_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    report = load_temporal_batch_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "temporal-repurchase-foundation-v1.batch.json"
    )
    first = report.documents[0].model_copy(
        update={"chunk_set_hash": "f" * 64}
    )
    drifted = report.model_copy(
        update={"documents": (first, *report.documents[1:])}
    )
    report_path = tmp_path / "drifted-report.json"
    report_path.write_bytes(canonical_temporal_batch_report_bytes(drifted))

    response = _create_client(batch_report_path=report_path).get(
        "/api/v1/corpora/temporal/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "temporal_corpus_foundation_integrity_error"
    )


def test_temporal_corpus_foundation_fails_closed_on_coordinated_source_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    report = load_temporal_batch_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "temporal-repurchase-foundation-v1.batch.json"
    )
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )
    drifted_hash = "f" * 64
    first_report_document = report.documents[0].model_copy(
        update={"source_hash": drifted_hash}
    )
    drifted_report = report.model_copy(
        update={
            "documents": (
                first_report_document,
                *report.documents[1:],
            )
        }
    )
    first_dataset_source = dataset.source_documents[0].model_copy(
        update={"source_hash": drifted_hash}
    )
    drifted_dataset = dataset.model_copy(
        update={
            "source_documents": (
                first_dataset_source,
                *dataset.source_documents[1:],
            )
        }
    )
    report_path = tmp_path / "drifted-report.json"
    dataset_path = tmp_path / "drifted-dataset.json"
    report_path.write_bytes(
        canonical_temporal_batch_report_bytes(drifted_report)
    )
    dataset_path.write_bytes(canonical_gold_dataset_bytes(drifted_dataset))

    response = _create_client(
        batch_report_path=report_path,
        dataset_path=dataset_path,
    ).get("/api/v1/corpora/temporal/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "temporal_corpus_foundation_integrity_error"
    )


def _create_client(
    *,
    batch_report_path: Path | None = None,
    dataset_path: Path | None = None,
) -> TestClient:
    root = _repository_root()
    service = TemporalCorpusFoundationService(
        corpus_path=(
            root
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
        batch_report_path=(
            batch_report_path
            if batch_report_path is not None
            else root
            / "data"
            / "corpora"
            / "reports"
            / "temporal-repurchase-foundation-v1.batch.json"
        ),
        dataset_path=(
            dataset_path
            if dataset_path is not None
            else root
            / "data"
            / "eval"
            / "gold"
            / "temporal-repurchase-heldout-foundation-v1.json"
        ),
        manifest_catalog=DocumentManifestCatalog(
            root / "data" / "manifests"
        ),
    )
    application = FastAPI()
    application.include_router(
        create_corpus_router(service),
        prefix="/api/v1",
    )
    return TestClient(application)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]
