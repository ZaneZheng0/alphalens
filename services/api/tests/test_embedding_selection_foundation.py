from pathlib import Path

from alphalens_api.evaluations.router import (
    create_embedding_selection_router,
)
from alphalens_api.evaluations.service import (
    EmbeddingSelectionFoundationService,
)
from alphalens_eval import (
    FoundationGateResult,
    canonical_embedding_selection_config_bytes,
    canonical_embedding_selection_report_bytes,
    canonical_gold_dataset_bytes,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_gold_dataset,
    select_foundation_candidate,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_embedding_selection_foundation_projects_verified_m8_result() -> None:
    response = _create_client().get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "EMBEDDING_SELECTION_RECORDED"
    assert (
        detail["artifact"]["runId"]
        == "3b817b3ed195c135b1ed54ee6f48499518dcafe5e14abdc148b4bcb35a853f23"
    )
    assert (
        detail["artifact"]["reportFingerprint"]
        == "42a1b87ea10be603511215d5babfc18a61effcdb2239a37ffb011af70e724fe6"
    )
    assert detail["source"]["documentCount"] == 10
    assert detail["source"]["childCount"] == 2610
    assert detail["source"]["developmentCaseCount"] == 8
    assert detail["source"]["heldOutCaseCount"] == 8
    assert detail["lexicalReference"]["metrics"]["recallAt10"] == 0.71875
    assert detail["lexicalReference"]["candidateGateParticipant"] is False

    candidates = {
        candidate["candidateId"]: candidate
        for candidate in detail["candidates"]
    }
    assert candidates["bge-m3"]["gateStatus"] == "FAILED"
    assert candidates["bge-m3"]["heldOut"]["recallAt10"] == 0.625
    assert candidates["bge-m3"]["heldOut"]["zeroHitCaseCount"] == 3
    assert candidates["bge-m3"]["gateFailureReasons"] == [
        "HELD_OUT_RECALL_AT_10_BELOW_MINIMUM",
        "HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM",
    ]
    assert candidates["qwen3-embedding-0.6b"]["gateStatus"] == "PASSED"
    assert (
        candidates["qwen3-embedding-0.6b"]["heldOut"]["recallAt10"]
        == 0.875
    )
    assert (
        candidates["qwen3-embedding-0.6b"][
            "heldOutChineseRecallAt10"
        ]
        == 0.5
    )
    assert (
        candidates["qwen3-embedding-0.6b"]["selectedForIndexing"]
        is True
    )
    assert detail["decision"]["status"] == "FOUNDATION_SELECTED_FOR_INDEXING"
    assert (
        detail["decision"]["selectedCandidateId"]
        == "qwen3-embedding-0.6b"
    )
    assert detail["decision"]["productionApproved"] is False
    assert detail["capabilityBoundary"]["finalTestAvailable"] is False
    assert (
        detail["capabilityBoundary"]["productRetrievalAvailable"] is False
    )
    assert detail["capabilityBoundary"]["onlineLatencyMeasured"] is False


def test_embedding_selection_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    response = _create_client(
        report_path=tmp_path / "missing-report.json"
    ).get("/api/v1/evaluations/embedding-selection/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_report_artifact_error"
    )


def test_embedding_selection_foundation_fails_closed_on_corrupt_report(
    tmp_path: Path,
) -> None:
    report_path = tmp_path / "corrupt-report.json"
    report_path.write_text("{}\n", encoding="utf-8")

    response = _create_client(report_path=report_path).get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_report_artifact_error"
    )


def test_embedding_selection_foundation_fails_closed_on_config_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    config = load_embedding_selection_config(
        root
        / "configs"
        / "eval"
        / "embedding-model-selection-onnx-int8-v1.json"
    )
    drifted_revision = "f" * 40
    first_candidate = config.candidates[0].model_copy(
        update={
            "model_revision": drifted_revision,
            "tokenizer_revision": drifted_revision,
        }
    )
    drifted_config = config.model_copy(
        update={
            "candidates": (
                first_candidate,
                config.candidates[1],
            )
        }
    )
    config_path = tmp_path / "drifted-config.json"
    config_path.write_bytes(
        canonical_embedding_selection_config_bytes(drifted_config)
    )

    response = _create_client(config_path=config_path).get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_config_report_drift"
    )


def test_embedding_selection_foundation_fails_closed_on_dataset_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    dataset = load_gold_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "temporal-repurchase-heldout-foundation-v1.json"
    )
    first_case = dataset.cases[0].model_copy(
        update={
            "annotation_rationale": (
                f"{dataset.cases[0].annotation_rationale} Drift."
            )
        }
    )
    drifted_dataset = dataset.model_copy(
        update={"cases": (first_case, *dataset.cases[1:])}
    )
    dataset_path = tmp_path / "drifted-dataset.json"
    dataset_path.write_bytes(canonical_gold_dataset_bytes(drifted_dataset))

    response = _create_client(dataset_path=dataset_path).get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_dataset_drift"
    )


def test_embedding_selection_foundation_fails_closed_on_gate_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    report = load_embedding_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "embedding-model-selection-foundation-v1.json"
    )
    drifted_gate = FoundationGateResult(
        passed=True,
        held_out_chinese_recall_at_10=(
            report.candidates[0].gate.held_out_chinese_recall_at_10
        ),
        failure_reasons=(),
    )
    first_candidate = report.candidates[0].model_copy(
        update={"gate": drifted_gate}
    )
    candidates = (first_candidate, report.candidates[1])
    drifted_report = report.model_copy(
        update={
            "candidates": candidates,
            "decision": select_foundation_candidate(candidates),
        }
    )
    report_path = tmp_path / "gate-drift-report.json"
    report_path.write_bytes(
        canonical_embedding_selection_report_bytes(drifted_report)
    )

    response = _create_client(report_path=report_path).get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_gate_drift"
    )


def test_embedding_selection_foundation_fails_closed_on_company_filter_drift(
    tmp_path: Path,
) -> None:
    root = _repository_root()
    report = load_embedding_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "embedding-model-selection-foundation-v1.json"
    )
    first_candidate = report.candidates[0]
    first_case = first_candidate.development.cases[0]
    first_result = first_case.results[0].model_copy(
        update={"company_code": "NVDA"}
    )
    drifted_case = first_case.model_copy(
        update={"results": (first_result, *first_case.results[1:])}
    )
    drifted_development = first_candidate.development.model_copy(
        update={
            "cases": (
                drifted_case,
                *first_candidate.development.cases[1:],
            )
        }
    )
    drifted_candidate = first_candidate.model_copy(
        update={"development": drifted_development}
    )
    candidates = (drifted_candidate, report.candidates[1])
    drifted_report = report.model_copy(update={"candidates": candidates})
    report_path = tmp_path / "filter-drift-report.json"
    report_path.write_bytes(
        canonical_embedding_selection_report_bytes(drifted_report)
    )

    response = _create_client(report_path=report_path).get(
        "/api/v1/evaluations/embedding-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "embedding_selection_metric_drift"
    )


def _create_client(
    *,
    config_path: Path | None = None,
    report_path: Path | None = None,
    lexical_reference_path: Path | None = None,
    dataset_path: Path | None = None,
    corpus_path: Path | None = None,
) -> TestClient:
    root = _repository_root()
    service = EmbeddingSelectionFoundationService(
        config_path=(
            config_path
            if config_path is not None
            else root
            / "configs"
            / "eval"
            / "embedding-model-selection-onnx-int8-v1.json"
        ),
        report_path=(
            report_path
            if report_path is not None
            else root
            / "data"
            / "eval"
            / "runs"
            / "embedding-model-selection-foundation-v1.json"
        ),
        lexical_reference_path=(
            lexical_reference_path
            if lexical_reference_path is not None
            else root
            / "data"
            / "eval"
            / "runs"
            / "temporal-repurchase-lexical-reference-v1.json"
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
        corpus_path=(
            corpus_path
            if corpus_path is not None
            else root
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
    )
    application = FastAPI()
    application.include_router(
        create_embedding_selection_router(service),
        prefix="/api/v1",
    )
    return TestClient(application)


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]
