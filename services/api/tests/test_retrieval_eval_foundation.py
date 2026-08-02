from pathlib import Path

from alphalens_api.evaluations.router import create_evaluation_router
from alphalens_api.evaluations.service import RetrievalEvalFoundationService
from alphalens_core.embeddings import (
    EmbeddingCandidateRegistry,
    load_embedding_candidate_registry,
)
from alphalens_eval import (
    canonical_retrieval_eval_report_bytes,
    load_retrieval_eval_report,
)
from alphalens_eval.report import build_retrieval_run_id
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_retrieval_eval_foundation_projects_committed_audit_state() -> None:
    client = _create_client()

    response = client.get("/api/v1/evaluations/retrieval/foundation")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "FOUNDATION_READY"
    assert detail["dataset"]["caseCount"] == 20
    assert detail["dataset"]["hardNegativeCount"] == 20
    assert detail["dataset"]["stableEvidenceLabels"] is True
    assert (
        detail["dataset"]["productionCandidateSelectionEligible"] is False
    )
    assert detail["baseline"]["purpose"] == "PIPELINE_SMOKE"
    assert detail["baseline"]["metrics"]["recallAt5"] == 0.75
    assert detail["baseline"]["metrics"]["recallAt10"] == 0.8
    assert detail["baseline"]["retrievalQualityClaimable"] is False
    language_slices = {
        item["language"]: item["metrics"]
        for item in detail["languageSlices"]
    }
    assert language_slices["en"]["recallAt10"] == 1
    assert language_slices["zh-CN"]["recallAt10"] == 0
    assert (
        detail["candidateGate"]["goldDatasetStatus"]
        == "FOUNDATION_DEVELOPMENT_ONLY"
    )
    assert detail["candidateGate"]["selectionEligible"] is False
    assert (
        detail["candidateGate"]["productionCandidateEvaluationCompleted"]
        is False
    )


def test_retrieval_eval_foundation_fails_closed_on_registry_drift() -> None:
    root = _repository_root()
    registry = load_embedding_candidate_registry(
        root / "configs" / "embedding" / "candidates-v1.json"
    ).model_copy(update={"gold_dataset_fingerprint": "f" * 64})
    client = _create_client(registry=registry)

    response = client.get("/api/v1/evaluations/retrieval/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "retrieval_eval_foundation_integrity_error"
    )


def test_retrieval_eval_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    service = RetrievalEvalFoundationService(
        dataset_path=(
            root
            / "data"
            / "eval"
            / "gold"
            / "finance-hard-negative-foundation-v1.json"
        ),
        report_path=tmp_path / "missing-report.json",
        candidate_registry=load_embedding_candidate_registry(
            root / "configs" / "embedding" / "candidates-v1.json"
        ),
    )
    application = FastAPI()
    application.include_router(
        create_evaluation_router(service),
        prefix="/api/v1",
    )

    response = TestClient(application).get(
        "/api/v1/evaluations/retrieval/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "retrieval_eval_foundation_integrity_error"
    )


def test_retrieval_eval_foundation_fails_closed_on_report_dataset_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    report = load_retrieval_eval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "lexical-bm25-smoke-v1.json"
    )
    drifted_fingerprint = "f" * 64
    drifted_report = report.model_copy(
        update={
            "dataset_fingerprint": drifted_fingerprint,
            "run_id": build_retrieval_run_id(
                dataset_fingerprint=drifted_fingerprint,
                corpus_identity_value=report.corpus_identity,
                retriever_fingerprint=report.retriever.fingerprint,
                cases=report.cases,
            ),
        }
    )
    report_path = tmp_path / "drifted-report.json"
    report_path.write_bytes(
        canonical_retrieval_eval_report_bytes(drifted_report)
    )
    service = RetrievalEvalFoundationService(
        dataset_path=(
            root
            / "data"
            / "eval"
            / "gold"
            / "finance-hard-negative-foundation-v1.json"
        ),
        report_path=report_path,
        candidate_registry=load_embedding_candidate_registry(
            root / "configs" / "embedding" / "candidates-v1.json"
        ),
    )
    application = FastAPI()
    application.include_router(
        create_evaluation_router(service),
        prefix="/api/v1",
    )

    response = TestClient(application).get(
        "/api/v1/evaluations/retrieval/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "retrieval_eval_foundation_integrity_error"
    )


def test_retrieval_eval_foundation_fails_closed_on_corrupt_dataset(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    dataset_path = tmp_path / "corrupt-dataset.json"
    dataset_path.write_text("{}\n", encoding="utf-8")
    service = RetrievalEvalFoundationService(
        dataset_path=dataset_path,
        report_path=(
            root
            / "data"
            / "eval"
            / "runs"
            / "lexical-bm25-smoke-v1.json"
        ),
        candidate_registry=load_embedding_candidate_registry(
            root / "configs" / "embedding" / "candidates-v1.json"
        ),
    )
    application = FastAPI()
    application.include_router(
        create_evaluation_router(service),
        prefix="/api/v1",
    )

    response = TestClient(application).get(
        "/api/v1/evaluations/retrieval/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "retrieval_eval_foundation_integrity_error"
    )


def _create_client(
    *,
    registry: EmbeddingCandidateRegistry | None = None,
) -> TestClient:
    root = _repository_root()
    resolved_registry = (
        registry
        if registry is not None
        else load_embedding_candidate_registry(
            root / "configs" / "embedding" / "candidates-v1.json"
        )
    )
    service = RetrievalEvalFoundationService(
        dataset_path=(
            root
            / "data"
            / "eval"
            / "gold"
            / "finance-hard-negative-foundation-v1.json"
        ),
        report_path=(
            root
            / "data"
            / "eval"
            / "runs"
            / "lexical-bm25-smoke-v1.json"
        ),
        candidate_registry=resolved_registry,
    )
    application = FastAPI()
    application.include_router(
        create_evaluation_router(service),
        prefix="/api/v1",
    )
    return TestClient(application)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]
