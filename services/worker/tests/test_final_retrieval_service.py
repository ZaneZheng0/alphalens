from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import cast

import numpy as np
import pytest
from alphalens_core.chunks import build_chunk_set_object_key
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
from alphalens_worker.final_retrieval.service import (
    _merge_final_query_rankings,
    build_final_query_plan,
)


class _Encoder:
    def encode(self, texts: Sequence[str]) -> tuple[np.ndarray, tuple[int, ...]]:
        vectors = np.zeros((len(texts), 1_024), dtype=np.float32)
        vectors[:, 0] = 1
        return vectors, tuple(32 for _ in texts)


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
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    config = load_final_retrieval_config(
        Path("configs/retrieval/final-retrieval-v1.json")
    )
    case = next(
        value
        for value in dataset.cases
        if value.required_evidence
        and value.event_chain_id is None
        and value.language == "en"
    )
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
        corpus=corpus,
        embedding_config=load_foundation_embedding_config(
            Path("configs/embedding/qwen3-embedding-0.6b-foundation-v1.json")
        ),
        encoder=_Encoder(),
        search_backend=cast(SearchIndexBackend, backend),
        hit_resolver=_Resolver(hit),
    )

    result = executor.execute((case,))[0]

    assert backend.queries == [normalize_final_retrieval_query(case.question)]
    assert len(backend.filters) == 2
    assert all(value.company_codes == case.company_codes for value in backend.filters)
    assert all(value.document_ids == (evidence.document_id,) for value in backend.filters)
    assert case.as_of is not None
    assert all(value.published_to == case.as_of.isoformat() for value in backend.filters)
    assert result.query_plan == "single_document"
    assert result.fusion_profile == "single_document_lexical_primary"
    assert result.retrieval_queries == (normalize_final_retrieval_query(case.question),)
    assert result.filter_document_ids == (evidence.document_id,)
    assert result.query_count == 1
    assert result.bm25.metrics.evidence_recall_at_10 == 1
    assert result.dense.metrics.evidence_recall_at_10 == 1
    assert result.rrf.metrics.evidence_recall_at_10 == 1


def test_final_query_plan_expands_chinese_without_injecting_gold_evidence() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    case = next(
        value
        for value in dataset.cases
        if value.required_evidence
        and value.event_chain_id is None
        and value.language == "zh-CN"
        and value.category != "multimodal"
    )

    plan = build_final_query_plan(case, corpus=corpus)

    assert plan.kind == "single_document"
    assert plan.fusion_profile == "single_document_lexical_primary"
    assert len(plan.requests) == 1
    query = plan.requests[0].query
    assert "common stock share repurchase program" in query
    assert case.case_id not in query
    assert all(value.quote not in query for value in case.required_evidence)
    assert plan.requests[0].filters.document_ids == (case.required_evidence[0].document_id,)


def test_final_query_plan_uses_correction_expansion_for_correction_metadata() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    case = next(
        value
        for value in dataset.cases
        if value.required_evidence
        and value.event_chain_id is None
        and value.language == "zh-CN"
        and value.company_codes == ("TRU",)
    )

    plan = build_final_query_plan(case, corpus=corpus)

    query = plan.requests[0].query
    assert plan.fusion_profile == "correction_balanced"
    assert "financial statement correction restatement goodwill impairment" in query
    assert "common stock share repurchase program" not in query
    assert all(value.quote not in query for value in case.required_evidence)


def test_all_eligible_final_query_plans_match_required_document_scope() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    eligible = tuple(value for value in dataset.cases if value.required_evidence)

    assert len(eligible) == 159
    for case in eligible:
        plan = build_final_query_plan(case, corpus=corpus)
        expected_document_ids = {
            value.document_id for value in case.required_evidence
        }

        assert set(plan.document_ids) == expected_document_ids
        assert len(plan.requests) == (2 if case.event_chain_id is not None else 1)
        correction = any(
            "correction" in document.event_types
            for document in corpus.documents
            if document.document_id in plan.document_ids
        )
        if correction:
            assert plan.fusion_profile == "correction_balanced"
        elif case.event_chain_id is not None:
            assert plan.fusion_profile == "temporal_lexical_primary"
        else:
            assert plan.fusion_profile == "single_document_lexical_primary"
        assert all(case.case_id not in value.query for value in plan.requests)
        assert all(
            evidence.quote not in request.query
            for request in plan.requests
            for evidence in case.required_evidence
        )


def test_final_query_plan_fails_closed_for_ambiguous_exact_filing() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    case = next(
        value
        for value in dataset.cases
        if value.required_evidence and value.event_chain_id is None
    )
    document = next(
        value
        for value in corpus.documents
        if value.company_code in case.company_codes and value.filing_date == case.as_of
    )
    duplicate = document.model_copy(
        update={
            "ordinal": len(corpus.documents),
            "document_id": f"{document.document_id}_duplicate",
        }
    )
    ambiguous = corpus.model_copy(update={"documents": (*corpus.documents, duplicate)})

    with pytest.raises(FinalRetrievalRunError, match="scope is not unique"):
        build_final_query_plan(case, corpus=ambiguous)


def test_final_temporal_query_plan_uses_two_visible_endpoints() -> None:
    dataset = parse_final_gold_dataset_bytes(
        Path("data/eval/gold/alphalens-final-gold-v1.json").read_bytes()
    )
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    case = next(
        value
        for value in dataset.cases
        if value.required_evidence and value.category == "temporal_version"
    )
    chain = next(
        value for value in corpus.event_chains if value.event_chain_id == case.event_chain_id
    )
    endpoint_ids = (chain.document_ids[0], chain.document_ids[-1])
    documents = {value.document_id: value for value in corpus.documents}

    plan = build_final_query_plan(case, corpus=corpus)

    assert plan.kind == "temporal_endpoint_balanced"
    assert plan.fusion_profile in {
        "temporal_lexical_primary",
        "correction_balanced",
    }
    assert len(plan.requests) == 2
    assert plan.document_ids == endpoint_ids
    assert tuple(value.filters.document_ids[0] for value in plan.requests) == endpoint_ids
    assert tuple(
        documents[document_id].report_date.isoformat() in request.query
        for document_id, request in zip(endpoint_ids, plan.requests, strict=True)
    ) == (True, True)
    assert all(value.filters.published_to == case.as_of.isoformat() for value in plan.requests)

    before_last_filing = documents[endpoint_ids[-1]].filing_date.replace(year=2020)
    with pytest.raises(FinalRetrievalRunError, match="escaped the As-Of boundary"):
        build_final_query_plan(
            case.model_copy(update={"as_of": before_last_filing}),
            corpus=corpus,
        )


def test_balanced_temporal_query_fusion_keeps_both_endpoints_without_duplicates() -> None:
    first = tuple(
        _final_hit(rank=index, chunk_id=f"child_first_{index}", document_id="document_first")
        for index in range(1, 9)
    )
    second = tuple(
        _final_hit(rank=index, chunk_id=f"child_second_{index}", document_id="document_second")
        for index in range(1, 9)
    )

    merged = _merge_final_query_rankings(
        (first, second),
        rank_constant=60,
        top_k=10,
    )

    assert len(merged) == 10
    assert len({value.chunk_id for value in merged}) == 10
    assert {value.document_id for value in merged} == {
        "document_first",
        "document_second",
    }
    assert sum(value.document_id == "document_first" for value in merged) == 5
    assert sum(value.document_id == "document_second" for value in merged) == 5


@pytest.mark.local_artifacts
def test_final_hit_resolver_rejects_future_leak_and_accepts_exact_chunk_identity() -> None:
    corpus = parse_final_corpus_manifest_bytes(
        Path("data/corpora/alphalens-final-corpus-v1.json").read_bytes()
    )
    document = corpus.documents[0]
    raw_root = Path("data/raw")
    if document.source.source_kind == "sec_inline_xbrl_html":
        chunk_set_path = (
            raw_root
            / "final-corpus-v1"
            / "documents"
            / document.document_id
            / "chunk-set"
            / f"{document.chunk_set_sha256}.json"
        )
    else:
        chunk_set_path = raw_root / build_chunk_set_object_key(
            document.document_id,
            document.document_ir_sha256,
            document.chunk_config_fingerprint,
        )
    if not chunk_set_path.is_file():
        pytest.skip("requires the ignored local final ChunkSet under data/raw")
    child = load_final_chunk_set(raw_root=raw_root, document=document).children[0]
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
        raw_root=raw_root,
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


def _final_hit(*, rank: int, chunk_id: str, document_id: str) -> FinalRetrievalHit:
    return FinalRetrievalHit(
        rank=rank,
        score=float(100 - rank),
        chunk_id=chunk_id,
        parent_chunk_id=f"parent_{chunk_id}",
        document_id=document_id,
        company_code="AAPL",
        page_number=1,
        source_block_ids=(f"block_{chunk_id}",),
        content_excerpt=f"Evidence excerpt for {chunk_id}.",
    )
