from collections.abc import Mapping, Sequence
from pathlib import Path

from alphalens_api.retrieval.router import (
    create_hybrid_retrieval_router,
)
from alphalens_api.retrieval.service import HybridRetrievalAuditService
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchIndexUnavailableError,
    SearchRuntimeInfo,
    load_index_config,
)
from alphalens_eval import (
    expected_foundation_index_mapping_meta,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _FakeSearchBackend:
    def __init__(
        self,
        *,
        unavailable: bool = False,
        count_delta: int = 0,
    ) -> None:
        self.unavailable = unavailable
        self.count_delta = count_delta

    def runtime_info(self) -> SearchRuntimeInfo:
        if self.unavailable:
            raise SearchIndexUnavailableError("offline")
        return SearchRuntimeInfo(
            engine="elasticsearch",
            version="8.19.0",
            major_version=8,
            installed_plugins=("analysis-smartcn",),
        )

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        raise AssertionError((index_name, settings, mappings))

    def bulk_index(
        self,
        *,
        index_name: str,
        documents: Sequence[IndexDocument],
        batch_size: int,
    ) -> None:
        raise AssertionError((index_name, documents, batch_size))

    def refresh(self, index_name: str) -> None:
        raise AssertionError(index_name)

    def inspect(
        self,
        *,
        index_name: str,
        alias_name: str,
        expected_chunk_ids: Sequence[str],
    ) -> IndexInspection:
        assert alias_name == "alphalens_filings_foundation_current"
        assert expected_chunk_ids == ()
        root = _root()
        embedding_config = load_foundation_embedding_config(
            root
            / "configs"
            / "embedding"
            / "qwen3-embedding-0.6b-foundation-v1.json"
        )
        embedding_manifest = load_foundation_embedding_manifest(
            root
            / "data"
            / "corpora"
            / "reports"
            / "qwen-embedding-corpus-foundation-v1.json"
        )
        report = load_foundation_index_report(
            root
            / "data"
            / "corpora"
            / "reports"
            / "qwen-corpus-index-foundation-v1.json"
        )
        index_config = load_index_config(
            root
            / "configs"
            / "indexing"
            / "elasticsearch-filings-foundation-v1.json"
        )
        mapping_meta = expected_foundation_index_mapping_meta(
            report_selection=embedding_config.selection,
            corpus=embedding_config.corpus,
            embedding_config=embedding_config,
            embedding_manifest=embedding_manifest,
            index_config=index_config,
            index_identity=report.index_identity,
            complete_chunk_id_set_hash=(
                report.complete_chunk_id_set_hash
            ),
        )
        return IndexInspection(
            index_name=index_name,
            index_exists=True,
            alias_targets=(index_name,),
            document_count=(
                report.indexed_child_count + self.count_delta
            ),
            mapping_meta=mapping_meta,
            found_chunk_ids=(),
        )

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        raise AssertionError((alias_name, index_name))


def test_hybrid_foundation_projects_measured_three_lane_result() -> None:
    response = _client().get(
        "/api/v1/evaluations/retrieval/hybrid/foundation"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "HYBRID_RETRIEVAL_EVALUATED"
    assert detail["source"]["indexedChildCount"] == 2610
    assert detail["parameters"]["bm25TopK"] == 30
    assert detail["parameters"]["denseNumCandidates"] == 100
    assert detail["parameters"]["rrfRankConstant"] == 60
    strategies = {
        item["strategy"]: item for item in detail["strategies"]
    }
    assert strategies["bm25"]["heldOut"]["recallAt10"] == 0.75
    assert strategies["dense"]["heldOut"]["recallAt10"] == 0.875
    assert strategies["rrf"]["heldOut"]["mrr"] == 0.703125
    assert detail["gate"]["passed"] is True
    assert detail["decision"]["recommendedStrategy"] == "rrf"
    assert detail["capabilityBoundary"]["liveQueryApiAvailable"] is False
    assert detail["capabilityBoundary"]["answerPathEnabled"] is False


def test_retrieval_debug_replays_rankings_and_rrf_contributions() -> None:
    response = _client().get(
        "/api/v1/retrieval/debug/cases/"
        "nvda_2025_q2_repurchase_state"
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "FROZEN_RETRIEVAL_REPLAY"
    assert detail["query"]["companyCodes"] == ["NVDA"]
    assert [lane["strategy"] for lane in detail["lanes"]] == [
        "bm25",
        "dense",
        "rrf",
    ]
    rrf = detail["lanes"][2]
    assert len(rrf["results"]) == 30
    assert len(rrf["results"][0]["contributions"]) >= 1
    assert detail["capabilityBoundary"]["liveQueryExecuted"] is False
    assert detail["capabilityBoundary"]["modelLoadedInApi"] is False


def test_retrieval_debug_returns_404_for_unknown_case() -> None:
    response = _client().get(
        "/api/v1/retrieval/debug/cases/case_does_not_exist"
    )

    assert response.status_code == 404
    assert (
        response.json()["detail"]["code"]
        == "retrieval_debug_case_not_found"
    )


def test_hybrid_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    response = _client(
        report_path=tmp_path / "missing.json"
    ).get("/api/v1/evaluations/retrieval/hybrid/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "hybrid_retrieval_artifact_error"
    )


def test_hybrid_foundation_fails_closed_on_live_count_drift() -> None:
    response = _client(
        backend=_FakeSearchBackend(count_delta=-1)
    ).get("/api/v1/evaluations/retrieval/hybrid/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "hybrid_retrieval_live_state_drift"
    )


def test_hybrid_foundation_returns_503_when_search_is_unavailable() -> None:
    response = _client(
        backend=_FakeSearchBackend(unavailable=True)
    ).get("/api/v1/evaluations/retrieval/hybrid/foundation")

    assert response.status_code == 503
    assert (
        response.json()["detail"]["code"]
        == "hybrid_retrieval_search_unavailable"
    )


def _client(
    *,
    backend: _FakeSearchBackend | None = None,
    report_path: Path | None = None,
) -> TestClient:
    root = _root()
    index_config = load_index_config(
        root
        / "configs"
        / "indexing"
        / "elasticsearch-filings-foundation-v1.json"
    )
    service = HybridRetrievalAuditService(
        retrieval_config_path=(
            root
            / "configs"
            / "retrieval"
            / "hybrid-retrieval-foundation-v1.json"
        ),
        retrieval_report_path=(
            report_path
            if report_path is not None
            else root
            / "data"
            / "eval"
            / "runs"
            / "hybrid-retrieval-foundation-v1.json"
        ),
        selection_config_path=(
            root
            / "configs"
            / "eval"
            / "embedding-model-selection-onnx-int8-v1.json"
        ),
        selection_report_path=(
            root
            / "data"
            / "eval"
            / "runs"
            / "embedding-model-selection-foundation-v1.json"
        ),
        foundation_embedding_config_path=(
            root
            / "configs"
            / "embedding"
            / "qwen3-embedding-0.6b-foundation-v1.json"
        ),
        foundation_embedding_manifest_path=(
            root
            / "data"
            / "corpora"
            / "reports"
            / "qwen-embedding-corpus-foundation-v1.json"
        ),
        foundation_index_report_path=(
            root
            / "data"
            / "corpora"
            / "reports"
            / "qwen-corpus-index-foundation-v1.json"
        ),
        corpus_path=(
            root
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
        batch_report_path=(
            root
            / "data"
            / "corpora"
            / "reports"
            / "temporal-repurchase-foundation-v1.batch.json"
        ),
        dataset_path=(
            root
            / "data"
            / "eval"
            / "gold"
            / "temporal-repurchase-heldout-foundation-v1.json"
        ),
        index_config=index_config,
        search_backend=backend or _FakeSearchBackend(),
    )
    app = FastAPI()
    app.include_router(
        create_hybrid_retrieval_router(service),
        prefix="/api/v1",
    )
    return TestClient(app)


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
