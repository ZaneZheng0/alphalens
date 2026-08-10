from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from alphalens_worker.document_operations import (
    FinalDocumentOperationError,
    FinalDocumentOperationExecutor,
)

ROOT = Path(__file__).resolve().parents[3]
DOCUMENT_ID = "document_apple_2025_q3_10q"


@pytest.mark.local_artifacts
def test_reparse_and_rechunk_match_frozen_artifacts() -> None:
    if not (ROOT / "data" / "raw" / "documents" / DOCUMENT_ID).is_dir():
        pytest.skip("requires the ignored local frozen-document cache under data/raw")

    executor = FinalDocumentOperationExecutor(repository_root=ROOT)

    reparse = executor.execute(document_id=DOCUMENT_ID, action="REPARSE")
    rechunk = executor.execute(document_id=DOCUMENT_ID, action="RECHUNK")

    assert reparse.status == "COMPLETED"
    assert reparse.stage == "parsing"
    assert reparse.artifact_status == "VERIFIED"
    assert reparse.artifact_fingerprint == (
        "460f303ac01f7c7dbe84c4f32cf6dae320d93dc0d6444f0bb39b31463d391e2e"
    )
    assert rechunk.status == "COMPLETED"
    assert rechunk.stage == "chunking"
    assert rechunk.artifact_status == "VERIFIED"
    assert rechunk.artifact_fingerprint == (
        "71eb7ac6b044801b4c544393821c0684b63e80304b9ef5088688bf0f8dcc1cdf"
    )
    assert reparse.runtime_network_access is False
    assert rechunk.destructive_source_delete_performed is False


def test_reembed_and_reindex_dispatch_only_to_fixed_services(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executor = FinalDocumentOperationExecutor(repository_root=ROOT)
    calls: list[tuple[str, date, bool]] = []

    class FakeFinalIndexService:
        def ensure_embeddings(self, *, published_on: date, write: bool) -> object:
            calls.append(("ensure_embeddings", published_on, write))
            return SimpleNamespace(embedding_manifest_fingerprint="a" * 64)

        def publish(self, *, published_on: date, write: bool) -> object:
            calls.append(("publish", published_on, write))
            return SimpleNamespace(index_report_fingerprint="b" * 64)

    service = FakeFinalIndexService()
    monkeypatch.setattr(executor, "_final_index_service", lambda: service)

    reembed = executor.execute(document_id=DOCUMENT_ID, action="REEMBED")
    reindex = executor.execute(document_id=DOCUMENT_ID, action="REINDEX")

    assert reembed.artifact_fingerprint == "a" * 64
    assert reembed.stage == "embedding"
    assert reindex.artifact_fingerprint == "b" * 64
    assert reindex.stage == "indexed"
    assert calls == [
        ("ensure_embeddings", date(2026, 8, 5), True),
        ("publish", date(2026, 8, 5), True),
    ]


def test_executor_rejects_non_executable_actions() -> None:
    executor = FinalDocumentOperationExecutor(repository_root=ROOT)

    with pytest.raises(
        FinalDocumentOperationError,
        match="Only fixed reparse, rechunk, re-embed, and reindex actions",
    ):
        executor.execute(document_id=DOCUMENT_ID, action="DELETE")
