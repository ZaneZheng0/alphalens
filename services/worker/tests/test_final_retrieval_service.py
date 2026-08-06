from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import cast

import numpy as np
import pytest
from alphalens_core.final_corpus import parse_final_corpus_manifest_bytes
from alphalens_core.indexing import (
    SearchHit,
    SearchIndexBackend,
    SearchQueryFilters,
    SearchResultPage,
)
from alphalens_eval import (
    FinalRetrievalHit,
    load_final_retrieval_config,
    load_foundation_embedding_config,
    parse_final_gold_dataset_bytes,
)
from alphalens_worker.final_index import load_final_chunk_set
from alphalens_worker.final_retrieval import (
    FinalCorpusHitResolver,
    FinalRetrievalCaseExecutor,
    FinalRetrievalRunError,
    normalize_final_retrieval_query,
    select_final_retrieval_cases,
)


class _Encoder:
    def encode(self, texts: Sequence[str]) -> tuple[np.ndarray, tuple[int, ...]]:
        assert len(texts) == 1
        vector = np.zeros((1, 1_024), dtype=np.float32)
        vector[0, 0] = 1
        return vector, (32,)


class _SearchBackend:
    def __init__(self) -> None:
        self.queries: list[str] = []
        self.filters: list[SearchQueryFilters] = []

    def search_bm25(self, **kwargs: object) -> SearchResultPage:
        self.queries.append(cast(str, kwargs["query"]))
        self.filters.append(cast(SearchQueryFilters, kwargs["filters"]))
        return SearchResultPage(took_milliseconds=2, timed_out=False, hits=())

    def search_dense(self, **kwargs: object) -> SearchResultPage:
        self.filters.append(cast(SearchQueryFilters, kwargs["filters"]))
        return SearchResultPage(took_milliseconds=3, timed_out=False, hits=())


class _Resolver:
    def __init__(self, result: FinalRetrievalHit) -> None:
        self._result = result

    def resolve(
        self,
        page: SearchResultPage,
        *,
        filters: SearchQueryFilters,
        score_precision_decimals: int,
    ) -> tuple[FinalRetrievalHit, ...]:
        del page, filters, score_precision_decimals
        return (self._result,)


def test_final_case_selection_uses_stable_evidence_and_keeps_holdback_sealed() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    config = load_final_retrieval_config(
        Path("configs/retrieval/final-retrieval-v1.json")
    )

    smoke = select_final_retrieval_cases(dataset, scope="smoke", config=config)
    acceptance = select_final_retrieval_cases(
        dataset,
        scope="acceptance",
        config=config,
    )
    final = select_final_retrieval_cases(dataset, scope="final", config=config)

    assert len(smoke) == 17
    assert len(acceptance) == 144
    assert len(final) == 159
    assert all(case.required_evidence for case in final)
    assert all(case.split != "final_test" for case in acceptance)
    assert {case.case_id for case in smoke}.isdisjoint(dataset.final_holdback_case_ids)


def test_final_executor_strips_dataset_suffix_and_evaluates_three_lanes() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    config = load_final_retrieval_config(
        Path("configs/retrieval/final-retrieval-v1.json")
    )
    case = next(value for value in dataset.cases if value.required_evidence)
    evidence = case.required_evidence[0]
    hit = FinalRetrievalHit(
        rank=1,
        score=1,
        chunk_id="child_fixture",
        parent_chunk_id="parent_fixture",
        document_id=evidence.document_id,
        company_code=case.company_codes[0],
        page_number=evidence.page_number,
        source_block_ids=(evidence.block_id,),
        content_excerpt=evidence.quote[:320],
    )
    backend = _SearchBackend()
    executor = FinalRetrievalCaseExecutor(
        config=config,
        embedding_config=load_foundation_embedding_config(
            Path("configs/embedding/qwen3-embedding-0.6b-foundation-v1.json")
        ),
        encoder=_Encoder(),
        search_backend=cast(SearchIndexBackend, backend),
        hit_resolver=_Resolver(hit),
    )

    result = executor.execute((case,))[0]

    assert backend.queries == [normalize_final_retrieval_query(case.question)]
    assert backend.filters[0].company_codes == case.company_codes
    assert case.as_of is not None
    assert backend.filters[0].published_to == case.as_of.isoformat()
    assert result.bm25.metrics.evidence_recall_at_10 == 1
    assert result.dense.metrics.evidence_recall_at_10 == 1
    assert result.rrf.metrics.evidence_recall_at_10 == 1


def test_final_hit_resolver_rejects_future_leak_and_accepts_exact_chunk_identity() -> None:
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    document = corpus.documents[0]
    child = load_final_chunk_set(raw_root=Path("data/raw"), document=document).children[0]
    config = load_final_retrieval_config(
        Path("configs/retrieval/final-retrieval-v1.json")
    )
    hit = SearchHit(
        score=0.9,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.filing_date.isoformat(),
        section_path=child.section_path,
        page_number=child.page_number,
        content=child.content,
        contextualized_content=f"{child.context_prefix}\n{child.content}",
        content_hash=child.content_hash,
        contextualized_content_hash=child.contextualized_content_hash,
        source_block_ids=child.source_block_ids,
        chunk_set_hash=document.chunk_set_sha256,
        embedding_config_fingerprint=config.final_embedding_config_fingerprint,
        index_config_fingerprint=config.final_index_config_fingerprint,
    )
    resolver = FinalCorpusHitResolver(
        corpus=corpus,
        raw_root=Path("data/raw"),
        embedding_config_fingerprint=config.final_embedding_config_fingerprint,
        index_config_fingerprint=config.final_index_config_fingerprint,
    )
    page = SearchResultPage(took_milliseconds=1, timed_out=False, hits=(hit,))

    resolved = resolver.resolve(
        page,
        filters=SearchQueryFilters(
            company_codes=(document.company_code,),
            published_to=document.filing_date.isoformat(),
        ),
        score_precision_decimals=8,
    )

    assert resolved[0].chunk_id == child.chunk_id
    with pytest.raises(FinalRetrievalRunError, match="escaped the As-Of filter"):
        resolver.resolve(
            page,
            filters=SearchQueryFilters(
                company_codes=(document.company_code,),
                published_to="2022-01-01",
            ),
            score_precision_decimals=8,
        )
