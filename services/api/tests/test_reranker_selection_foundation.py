from pathlib import Path

import alphalens_api.rerankers.service as reranker_service_module
from alphalens_api.rerankers.router import (
    create_reranker_selection_router,
)
from alphalens_api.rerankers.service import (
    RerankerSelectionAuditService,
)
from alphalens_api.retrieval.schemas import (
    HybridRetrievalFoundationDetail,
    HybridRetrievalSourceDetail,
)
from alphalens_api.retrieval.service import HybridRetrievalAuditError
from alphalens_eval import load_reranker_selection_report
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pytest import MonkeyPatch


class _HybridVerifier:
    def __init__(self, *, unavailable: bool = False) -> None:
        self._unavailable = unavailable

    def get_foundation(self) -> HybridRetrievalFoundationDetail:
        if self._unavailable:
            raise HybridRetrievalAuditError(
                code="hybrid_retrieval_search_unavailable",
                public_message="Elasticsearch offline",
                status_code=503,
            )
        return HybridRetrievalFoundationDetail.model_construct(
            source=HybridRetrievalSourceDetail.model_construct(
                index_name="alphalens_filings_v002_ca866c030b4e",
                alias_name="alphalens_filings_foundation_current",
            )
        )


def test_reranker_foundation_projects_strict_no_selection() -> None:
    response = _client().get(
        "/api/v1/evaluations/reranker-selection/foundation"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "RERANKER_SELECTION_RECORDED"
    assert (
        detail["artifact"]["reportFingerprint"]
        == "b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de"
    )
    assert detail["source"]["caseCount"] == 16
    assert detail["source"]["candidatePoolStrategy"] == "rrf"
    assert detail["source"]["candidatePoolSize"] == 30
    assert detail["baselineRrf"]["ndcgAt10"] == 0.695469
    assert detail["decision"]["status"] == "NO_RERANKER_PASSED"
    assert detail["decision"]["selectedCandidateId"] is None
    assert detail["decision"]["fallbackStrategy"] == "rrf"
    candidates = {
        candidate["candidateId"]: candidate
        for candidate in detail["candidates"]
    }
    assert candidates["bge-reranker-v2-m3"]["heldOut"]["mrr"] == 0.645833
    assert (
        candidates["bge-reranker-v2-m3"]["ndcgAt10DeltaFromRrf"]
        == -0.000177
    )
    assert candidates["bge-reranker-v2-m3"]["gatePassed"] is False
    assert (
        candidates["qwen3-reranker-0.6b"]["heldOut"]["ndcgAt10"]
        == 0.492358
    )
    assert (
        candidates["qwen3-reranker-0.6b"]["observation"][
            "pairsPerSecond"
        ]
        < candidates["bge-reranker-v2-m3"]["observation"][
            "pairsPerSecond"
        ]
    )
    assert detail["capabilityBoundary"]["rerankerSelected"] is False
    assert detail["capabilityBoundary"]["rrfRemainsRecommended"] is True
    assert detail["capabilityBoundary"]["liveQueryApiAvailable"] is False
    assert detail["capabilityBoundary"]["modelLoadedInApi"] is False


def test_reranker_debug_replays_three_lanes_and_rank_movement() -> None:
    response = _client().get(
        "/api/v1/reranker/debug/cases/"
        "nvda_2025_q2_repurchase_state"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "FROZEN_RERANKER_REPLAY"
    assert detail["query"]["companyCodes"] == ["NVDA"]
    assert [lane["strategy"] for lane in detail["lanes"]] == [
        "rrf",
        "bge-reranker-v2-m3",
        "qwen3-reranker-0.6b",
    ]
    assert all(len(lane["results"]) == 30 for lane in detail["lanes"])
    baseline, bge, qwen = detail["lanes"]
    assert baseline["gatePassed"] is None
    assert baseline["results"][0]["rankMovement"] == 0
    assert bge["gatePassed"] is False
    assert bge["results"][0]["rrfRank"] == 3
    assert bge["results"][0]["rankMovement"] == 2
    assert qwen["gatePassed"] is False
    assert qwen["results"][0]["rrfRank"] == 2
    assert qwen["results"][0]["rankMovement"] == 1
    assert detail["capabilityBoundary"]["liveQueryExecuted"] is False
    assert detail["capabilityBoundary"]["modelLoadedInApi"] is False


def test_reranker_debug_returns_404_for_unknown_case() -> None:
    response = _client().get(
        "/api/v1/reranker/debug/cases/case_does_not_exist"
    )

    assert response.status_code == 404
    assert (
        response.json()["detail"]["code"]
        == "reranker_debug_case_not_found"
    )


def test_reranker_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    response = _client(
        report_path=tmp_path / "missing.json"
    ).get("/api/v1/evaluations/reranker-selection/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "reranker_selection_artifact_error"
    )


def test_reranker_foundation_fails_closed_when_report_is_corrupt(
    tmp_path: Path,
) -> None:
    report_path = tmp_path / "corrupt.json"
    report_path.write_text("{}\n", encoding="utf-8")

    response = _client(report_path=report_path).get(
        "/api/v1/evaluations/reranker-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "reranker_selection_artifact_error"
    )


def test_reranker_foundation_detects_rrf_provenance_drift(
    monkeypatch: MonkeyPatch,
) -> None:
    root = _root()
    report = load_reranker_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "reranker-selection-foundation-v1.json"
    )
    candidate = report.candidates[0]
    case = candidate.development.cases[0]
    trace = case.traces[0]
    drifted_trace = trace.model_copy(
        update={"rrf_score": trace.rrf_score + 1}
    )
    drifted_case = case.model_copy(
        update={"traces": (drifted_trace, *case.traces[1:])}
    )
    drifted_development = candidate.development.model_copy(
        update={
            "cases": (
                drifted_case,
                *candidate.development.cases[1:],
            )
        }
    )
    drifted_candidate = candidate.model_copy(
        update={"development": drifted_development}
    )
    drifted_report = report.model_copy(
        update={
            "candidates": (
                drifted_candidate,
                report.candidates[1],
            )
        }
    )
    monkeypatch.setattr(
        reranker_service_module,
        "load_reranker_selection_report",
        lambda _: drifted_report,
    )

    response = _client().get(
        "/api/v1/evaluations/reranker-selection/foundation"
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "reranker_selection_rrf_drift"
    )


def test_reranker_foundation_preserves_upstream_unavailable_status() -> None:
    response = _client(
        hybrid_verifier=_HybridVerifier(unavailable=True)
    ).get("/api/v1/evaluations/reranker-selection/foundation")

    assert response.status_code == 503
    assert (
        response.json()["detail"]["code"]
        == "reranker_selection_upstream_error"
    )


def _client(
    *,
    report_path: Path | None = None,
    hybrid_verifier: _HybridVerifier | None = None,
) -> TestClient:
    root = _root()
    service = RerankerSelectionAuditService(
        config_path=(
            root
            / "configs"
            / "eval"
            / "reranker-selection-onnx-int8-v1.json"
        ),
        report_path=(
            report_path
            if report_path is not None
            else root
            / "data"
            / "eval"
            / "runs"
            / "reranker-selection-foundation-v1.json"
        ),
        hybrid_config_path=(
            root
            / "configs"
            / "retrieval"
            / "hybrid-retrieval-foundation-v1.json"
        ),
        hybrid_report_path=(
            root
            / "data"
            / "eval"
            / "runs"
            / "hybrid-retrieval-foundation-v1.json"
        ),
        dataset_path=(
            root
            / "data"
            / "eval"
            / "gold"
            / "temporal-repurchase-heldout-foundation-v1.json"
        ),
        hybrid_verifier=hybrid_verifier or _HybridVerifier(),
    )
    app = FastAPI()
    app.include_router(
        create_reranker_selection_router(service),
        prefix="/api/v1",
    )
    return TestClient(app)


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
