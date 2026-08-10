from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import cast

import numpy as np
import pytest
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchQueryFilters,
    SearchResultPage,
    SearchRuntimeInfo,
    load_index_config,
)
from alphalens_worker.final_index import (
    FinalIndexBuildError,
    FinalIndexPaths,
    FinalIndexService,
)
from alphalens_worker.final_index.service import (
    build_final_embedding_window_plan,
    encode_final_embedding_window_plan,
)
from alphalens_worker.model_eval import ModelRuntimeIntegrityError


class _UnusedSearchBackend:
    def runtime_info(self) -> SearchRuntimeInfo:
        raise AssertionError("search backend should not be reached")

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
        raise AssertionError((index_name, alias_name, expected_chunk_ids))

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        raise AssertionError((alias_name, index_name))

    def search_bm25(
        self,
        *,
        index_name: str,
        query: str,
        filters: SearchQueryFilters,
        fields: Sequence[str],
        top_k: int,
    ) -> SearchResultPage:
        raise AssertionError((index_name, query, filters, fields, top_k))

    def search_dense(
        self,
        *,
        index_name: str,
        query_vector: Sequence[float],
        filters: SearchQueryFilters,
        vector_field: str,
        top_k: int,
        num_candidates: int,
    ) -> SearchResultPage:
        raise AssertionError(
            (
                index_name,
                query_vector,
                filters,
                vector_field,
                top_k,
                num_candidates,
            )
        )


class _FakeEmbeddingRuntime:
    def encode(self, texts: Sequence[str]) -> tuple[np.ndarray, tuple[int, ...]]:
        vectors = np.zeros((len(texts), 4), dtype=np.float32)
        for index in range(len(texts)):
            vectors[index] = np.asarray((index + 1, 1, 0, 0), dtype=np.float32)
            vectors[index] /= np.linalg.norm(vectors[index])
        return vectors, tuple(len(value) for value in texts)


def test_final_index_service_rejects_foundation_alias_reuse(tmp_path: Path) -> None:
    root = _root()
    foundation_index_config = load_index_config(
        root / "configs" / "indexing" / "elasticsearch-filings-foundation-v1.json"
    )

    with pytest.raises(FinalIndexBuildError) as captured:
        FinalIndexService(
            paths=_paths(root, tmp_path / "missing.json", tmp_path),
            index_config=foundation_index_config,
            search_backend=_UnusedSearchBackend(),
        )

    assert captured.value.code == "final_index_config_identity_conflict"


def test_final_index_service_fails_closed_when_final_corpus_is_missing(
    tmp_path: Path,
) -> None:
    root = _root()
    service = FinalIndexService(
        paths=_paths(root, tmp_path / "missing-final-corpus.json", tmp_path),
        index_config=load_index_config(
            root / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"
        ),
        search_backend=_UnusedSearchBackend(),
    )

    with pytest.raises(FinalIndexBuildError) as captured:
        service.publish(published_on=date(2026, 8, 5), write=False)

    assert captured.value.code == "final_index_corpus_identity_error"


def test_final_embedding_window_plan_preserves_complete_overflow_content() -> None:
    prefix = "ctx"
    content = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda"
    plan = build_final_embedding_window_plan(
        ((prefix, content),),
        token_counter=lambda values: tuple(len(value) for value in values),
        maximum_sequence_length=32,
        overlap_tokens=6,
        maximum_windows_per_input=4,
    )

    assert plan.source_token_counts[0] > 32
    assert 1 < plan.windows_per_input[0] <= 4
    assert max(plan.window_token_counts) <= 32
    windows = tuple(value.removeprefix(f"{prefix}\n") for value in plan.window_texts)
    cursor = 0
    covered_until = 0
    for window in windows:
        start = content.find(window, cursor)
        assert start != -1
        assert start <= covered_until
        covered_until = max(covered_until, start + len(window))
        cursor = start
    assert covered_until == len(content)

    vectors, maximum_counts = encode_final_embedding_window_plan(
        _FakeEmbeddingRuntime(),
        plan,
    )
    assert vectors.shape == (1, 4)
    values = cast(list[float], vectors[0].tolist())
    assert abs(sum(value * value for value in values) ** 0.5 - 1.0) < 1e-6
    assert maximum_counts == (max(plan.window_token_counts),)


def test_final_embedding_window_plan_fails_when_bound_is_not_enough() -> None:
    with pytest.raises(
        ModelRuntimeIntegrityError,
        match="more than the configured window bound",
    ):
        build_final_embedding_window_plan(
            (("ctx", "x" * 200),),
            token_counter=lambda values: tuple(len(value) for value in values),
            maximum_sequence_length=24,
            overlap_tokens=4,
            maximum_windows_per_input=2,
        )


def _paths(root: Path, corpus_path: Path, tmp_path: Path) -> FinalIndexPaths:
    return FinalIndexPaths(
        selection_config_path=(
            root / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
        ),
        selection_report_path=(
            root / "data" / "eval" / "runs" / "embedding-model-selection-foundation-v1.json"
        ),
        foundation_embedding_config_path=(
            root / "configs" / "embedding" / "qwen3-embedding-0.6b-foundation-v1.json"
        ),
        final_embedding_config_path=(
            root / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
        ),
        final_corpus_path=corpus_path,
        raw_root=root / "data" / "raw",
        runtime_root=root / "data" / "raw" / "model-runtime",
        foundation_vector_cache_root=root / "data" / "raw" / "model-vectors",
        vector_cache_root=tmp_path / "vectors",
        embedding_manifest_path=tmp_path / "embedding.json",
        index_report_path=tmp_path / "index.json",
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
