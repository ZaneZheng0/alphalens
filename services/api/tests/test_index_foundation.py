from collections.abc import Mapping, Sequence
from pathlib import Path

from alphalens_api.indexes.router import create_index_foundation_router
from alphalens_api.indexes.service import IndexFoundationAuditService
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
            complete_chunk_id_set_hash=report.complete_chunk_id_set_hash,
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


def test_index_foundation_projects_verified_qwen_index() -> None:
    response = _client().get("/api/v1/indexes/foundation")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "FOUNDATION_INDEX_PUBLISHED"
    assert detail["model"]["candidateId"] == "qwen3-embedding-0.6b"
    assert detail["model"]["selectedForIndexing"] is True
    assert detail["source"]["sourceDocumentCount"] == 10
    assert detail["source"]["indexedChildCount"] == 2610
    assert (
        detail["runtime"]["aliasName"]
        == "alphalens_filings_foundation_current"
    )
    assert detail["runtime"]["analyzer"] == "smartcn"
    assert detail["verification"]["liveAliasTargetVerified"] is True
    assert (
        detail["capabilityBoundary"]["productRetrievalAvailable"]
        is False
    )
    assert (
        detail["capabilityBoundary"]["hybridRetrievalAvailable"]
        is False
    )


def test_index_foundation_fails_closed_when_report_is_missing(
    tmp_path: Path,
) -> None:
    response = _client(
        index_report_path=tmp_path / "missing.json"
    ).get("/api/v1/indexes/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "foundation_index_artifact_error"
    )


def test_index_foundation_fails_closed_on_live_count_drift() -> None:
    response = _client(
        backend=_FakeSearchBackend(count_delta=-1)
    ).get("/api/v1/indexes/foundation")

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "foundation_index_live_state_drift"
    )


def test_index_foundation_returns_503_when_search_is_unavailable() -> None:
    response = _client(
        backend=_FakeSearchBackend(unavailable=True)
    ).get("/api/v1/indexes/foundation")

    assert response.status_code == 503
    assert (
        response.json()["detail"]["code"]
        == "foundation_index_search_unavailable"
    )


def _client(
    *,
    backend: _FakeSearchBackend | None = None,
    index_report_path: Path | None = None,
) -> TestClient:
    root = _root()
    index_config = load_index_config(
        root
        / "configs"
        / "indexing"
        / "elasticsearch-filings-foundation-v1.json"
    )
    service = IndexFoundationAuditService(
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
        embedding_manifest_path=(
            root
            / "data"
            / "corpora"
            / "reports"
            / "qwen-embedding-corpus-foundation-v1.json"
        ),
        index_config=index_config,
        index_report_path=(
            index_report_path
            if index_report_path is not None
            else root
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
        search_backend=backend or _FakeSearchBackend(),
    )
    application = FastAPI()
    application.include_router(
        create_index_foundation_router(service),
        prefix="/api/v1",
    )
    return TestClient(application)


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
