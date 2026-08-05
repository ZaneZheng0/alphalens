import re
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from alphalens_api.rerankers.schemas import (
    RerankerArtifactDetail,
    RerankerDecisionDetail,
    RerankerSelectionFoundationDetail,
)
from alphalens_api.retrieval.online_corpus import OnlineCorpusSnapshot
from alphalens_api.retrieval.online_runtime import (
    OnlineEmbeddingUnavailableError,
    QueryEmbedding,
)
from alphalens_api.retrieval.online_service import (
    ControlledOnlineRetrievalService,
)
from alphalens_api.retrieval.router import (
    create_controlled_retrieval_router,
)
from alphalens_api.retrieval.schemas import (
    HybridRetrievalArtifactDetail,
    HybridRetrievalDecisionDetail,
    HybridRetrievalFoundationDetail,
    HybridRetrievalSourceDetail,
)
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSourceSpan,
    ParentChunk,
    text_sha256,
)
from alphalens_core.documents import (
    DocumentManifestCatalog,
    NormalizedRect,
)
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchHit,
    SearchIndexUnavailableError,
    SearchQueryFilters,
    SearchResultPage,
    SearchRuntimeInfo,
)
from alphalens_core.retrieval import (
    RetrievalDocumentMetadata,
    load_controlled_retrieval_config,
)
from alphalens_core.temporal import (
    TemporalDocumentDescriptor,
    TemporalRelationEvidenceLocator,
    load_temporal_as_of_config,
    load_temporal_batch_report,
    load_temporal_corpus,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _FakeEmbedder:
    def __init__(self, *, unavailable: bool = False) -> None:
        self.calls = 0
        self.unavailable = unavailable

    @property
    def model_loaded(self) -> bool:
        return self.calls > 0 and not self.unavailable

    def embed(self, query: str) -> QueryEmbedding:
        self.calls += 1
        if self.unavailable:
            raise OnlineEmbeddingUnavailableError("missing")
        assert query
        return QueryEmbedding(
            vector=(1.0, *([0.0] * 1023)),
            token_count=12,
            candidate_id="qwen3-embedding-0.6b",
            runtime_fingerprint=(
                "cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67"
            ),
            model_loaded=True,
        )


class _FakeSearchBackend:
    def __init__(
        self,
        *,
        hit: SearchHit,
        unavailable: bool = False,
        drift: bool = False,
    ) -> None:
        self.hit = hit
        self.unavailable = unavailable
        self.drift = drift
        self.bm25_calls = 0
        self.dense_calls = 0
        self.filters: list[SearchQueryFilters] = []

    def runtime_info(self) -> SearchRuntimeInfo:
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
        self.bm25_calls += 1
        self.filters.append(filters)
        if self.unavailable:
            raise SearchIndexUnavailableError("offline")
        assert index_name == "alphalens_filings_foundation_current"
        assert query
        assert tuple(fields) == (
            "contextualized_content^2",
            "content",
        )
        assert top_k == 30
        return SearchResultPage(
            took_milliseconds=2,
            timed_out=False,
            hits=(self._result_hit(score=10.0),),
        )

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
        self.dense_calls += 1
        self.filters.append(filters)
        assert index_name == "alphalens_filings_foundation_current"
        assert len(query_vector) == 1024
        assert vector_field == "dense_vector"
        assert top_k == 30
        assert num_candidates == 100
        return SearchResultPage(
            took_milliseconds=3,
            timed_out=False,
            hits=(self._result_hit(score=0.8),),
        )

    def _result_hit(self, *, score: float) -> SearchHit:
        if not self.drift:
            return self.hit.model_copy(update={"score": score})
        return self.hit.model_copy(
            update={
                "score": score,
                "content": "drift",
                "contextualized_content": "drift",
            }
        )


class _FakeCorpusProvider:
    def __init__(self, snapshot: OnlineCorpusSnapshot) -> None:
        self.snapshot = snapshot
        self.calls = 0

    def load(self) -> OnlineCorpusSnapshot:
        self.calls += 1
        return self.snapshot


class _FakeHybridVerifier:
    def __init__(self) -> None:
        self.calls = 0

    def get_foundation(self) -> HybridRetrievalFoundationDetail:
        self.calls += 1
        return HybridRetrievalFoundationDetail.model_construct(
            artifact=HybridRetrievalArtifactDetail.model_construct(
                report_version="hybrid_retrieval_foundation_v1",
                report_fingerprint=(
                    "19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f"
                ),
                run_id=(
                    "17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2"
                ),
            ),
            source=HybridRetrievalSourceDetail.model_construct(
                index_name="alphalens_filings_v002_ca866c030b4e",
                alias_name="alphalens_filings_foundation_current",
                index_identity=(
                    "ca866c030b4ea595b1e09537f6d3ad47d8f76183123ee6ddf0d03be81d738a37"
                ),
            ),
            decision=HybridRetrievalDecisionDetail.model_construct(
                recommended_strategy="rrf",
            ),
        )


class _FakeRerankerVerifier:
    def __init__(self, *, selected: bool = False) -> None:
        self.calls = 0
        self.selected = selected

    def get_foundation(self) -> RerankerSelectionFoundationDetail:
        self.calls += 1
        return RerankerSelectionFoundationDetail.model_construct(
            artifact=RerankerArtifactDetail.model_construct(
                report_version="reranker_selection_foundation_v1",
                report_fingerprint=(
                    "b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de"
                ),
                run_id=(
                    "8584b318b4412d320597a28092106d4c10d47f701c259b98c2c67460fbabf0cd"
                ),
            ),
            decision=RerankerDecisionDetail.model_construct(
                status=(
                    "RERANKER_FOUNDATION_SELECTED"
                    if self.selected
                    else "NO_RERANKER_PASSED"
                ),
                selected_candidate_id=(
                    "bge-reranker-v2-m3" if self.selected else None
                ),
                fallback_strategy="rrf",
            ),
        )


def test_online_query_executes_three_lanes_and_compiles_parent_context() -> None:
    fixture = _fixture()
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "What repurchase authorization did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "ONLINE_RETRIEVAL_COMPLETED"
    assert detail["query"]["route"] == "text_rag"
    assert detail["temporalResolution"] is None
    assert (
        detail["temporalConfigVersion"]
        == "temporal-as-of-resolution-v1"
    )
    assert detail["filters"]["companyCodes"] == ["AAPL"]
    assert detail["filters"]["documentIds"] == [
        "document_apple_2024_10k"
    ]
    assert [lane["strategy"] for lane in detail["lanes"]] == [
        "bm25",
        "dense",
        "rrf",
    ]
    assert (
        detail["lanes"][2]["results"][0]["contributions"][0]["source"]
        == "bm25"
    )
    assert detail["contextPack"]["allowedCitationIds"] == ["E1"]
    assert (
        detail["contextPack"]["evidenceGroups"][0]["contextMode"]
        == "parent_full"
    )
    assert detail["capabilityBoundary"]["liveQueryExecuted"] is True
    assert detail["capabilityBoundary"]["rerankerExecuted"] is False
    assert detail["capabilityBoundary"]["answerGenerated"] is False
    assert fixture.embedder.calls == 1
    assert fixture.search.bm25_calls == 1
    assert fixture.search.dense_calls == 1
    assert fixture.search.filters[0] == fixture.search.filters[1]


def test_clarification_refusal_and_deferred_route_do_not_load_model() -> None:
    fixture = _fixture()
    requests = (
        (
            {"query": "What was the latest repurchase authorization?"},
            "CLARIFICATION_REQUIRED",
        ),
        (
            {
                "query": (
                    "Should I buy Apple? Give me investment advice."
                )
            },
            "REFUSED",
        ),
        (
            {"query": "Calculate NVIDIA abnormal return after its buyback."},
            "ROUTE_DEFERRED",
        ),
    )

    for payload, expected in requests:
        response = fixture.client.post(
            "/api/v1/retrieval/query",
            json=payload,
        )
        assert response.status_code == 200
        assert response.json()["status"] == expected
        assert response.json()["lanes"] == []
        assert response.json()["contextPack"] is None

    assert fixture.embedder.calls == 0
    assert fixture.search.bm25_calls == 0
    assert fixture.hybrid.calls == 0
    assert fixture.reranker.calls == 0


def test_as_of_without_an_eligible_document_clarifies_before_embedding() -> None:
    fixture = _fixture()
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "As of 2020-01-01 what did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "CLARIFICATION_REQUIRED"
    assert (
        "NO_TEMPORAL_DOCUMENT_AT_CUTOFF"
        in detail["query"]["reasonCodes"]
    )
    assert fixture.corpus.calls == 1
    assert fixture.embedder.calls == 0
    assert fixture.search.bm25_calls == 0


def test_temporal_query_resolves_as_of_path_before_live_retrieval() -> None:
    fixture = _fixture(temporal_case=True)
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": (
                "As of 2025-05-02, compare Apple share repurchase progress."
            ),
        },
    )

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "ONLINE_RETRIEVAL_COMPLETED"
    assert detail["query"]["route"] == "temporal_rag"
    temporal = detail["temporalResolution"]
    assert temporal["mode"] == "PROGRESSION_COMPARE"
    assert temporal["effectiveAsOf"] == "2025-05-02"
    assert (
        temporal["currentDocumentId"]
        == "document_apple_2025_q2_10q"
    )
    assert (
        temporal["priorDocumentId"]
        == "document_apple_2025_q1_10q"
    )
    assert temporal["retrievalDocumentIds"] == [
        "document_apple_2025_q2_10q",
        "document_apple_2025_q1_10q",
    ]
    assert len(temporal["progressionEdges"]) == 3
    assert detail["filters"]["documentIds"] == (
        temporal["retrievalDocumentIds"]
    )
    assert (
        detail["contextPack"]["temporalRelationResolutionApplied"]
        is True
    )
    assert (
        detail["capabilityBoundary"]["temporalRelationResolutionExecuted"]
        is True
    )
    assert "TEMPORAL_AS_OF_RESOLVED" in {
        step["code"] for step in detail["trace"]
    }
    assert fixture.search.filters[0] == fixture.search.filters[1]


def test_missing_qwen_runtime_returns_503() -> None:
    fixture = _fixture(embedding_unavailable=True)
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "What repurchase authorization did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 503
    assert (
        response.json()["detail"]["code"]
        == "controlled_retrieval_embedding_unavailable"
    )


def test_elasticsearch_unavailable_returns_503() -> None:
    fixture = _fixture(search_unavailable=True)
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "What repurchase authorization did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 503
    assert (
        response.json()["detail"]["code"]
        == "controlled_retrieval_search_unavailable"
    )


def test_search_hit_identity_drift_returns_500() -> None:
    fixture = _fixture(search_drift=True)
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "What repurchase authorization did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "controlled_retrieval_search_integrity_error"
    )


def test_reranker_decision_drift_fails_closed_before_model_load() -> None:
    fixture = _fixture(reranker_selected=True)
    response = fixture.client.post(
        "/api/v1/retrieval/query",
        json={
            "query": "What repurchase authorization did Apple disclose?",
            "companyCode": "AAPL",
        },
    )

    assert response.status_code == 500
    assert (
        response.json()["detail"]["code"]
        == "controlled_retrieval_upstream_identity_drift"
    )
    assert fixture.embedder.calls == 0


def test_worker_prewarm_loads_query_runtime_without_searching() -> None:
    fixture = _fixture()

    fixture.service.prewarm_query_runtime()

    assert fixture.embedder.calls == 1
    assert fixture.embedder.model_loaded is True
    assert fixture.search.bm25_calls == 0
    assert fixture.search.dense_calls == 0


class _Fixture:
    def __init__(
        self,
        *,
        client: TestClient,
        service: ControlledOnlineRetrievalService,
        embedder: _FakeEmbedder,
        search: _FakeSearchBackend,
        corpus: _FakeCorpusProvider,
        hybrid: _FakeHybridVerifier,
        reranker: _FakeRerankerVerifier,
    ) -> None:
        self.client = client
        self.service = service
        self.embedder = embedder
        self.search = search
        self.corpus = corpus
        self.hybrid = hybrid
        self.reranker = reranker


def _fixture(
    *,
    embedding_unavailable: bool = False,
    search_unavailable: bool = False,
    search_drift: bool = False,
    reranker_selected: bool = False,
    temporal_case: bool = False,
) -> _Fixture:
    config = load_controlled_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    snapshot, hit = (
        _temporal_snapshot_and_hit()
        if temporal_case
        else _snapshot_and_hit()
    )
    embedder = _FakeEmbedder(unavailable=embedding_unavailable)
    search = _FakeSearchBackend(
        hit=hit,
        unavailable=search_unavailable,
        drift=search_drift,
    )
    corpus = _FakeCorpusProvider(snapshot)
    hybrid = _FakeHybridVerifier()
    reranker = _FakeRerankerVerifier(selected=reranker_selected)
    service = ControlledOnlineRetrievalService(
        config=config,
        temporal_config=load_temporal_as_of_config(
            _root()
            / "configs"
            / "temporal"
            / "temporal-as-of-resolution-v1.json"
        ),
        corpus_provider=corpus,
        embedder=embedder,
        search_backend=search,
        hybrid_verifier=hybrid,
        reranker_verifier=reranker,
        clock=lambda: date(2026, 8, 3),
    )
    app = FastAPI()
    app.include_router(
        create_controlled_retrieval_router(service),
        prefix="/api/v1",
    )
    return _Fixture(
        client=TestClient(app),
        service=service,
        embedder=embedder,
        search=search,
        corpus=corpus,
        hybrid=hybrid,
        reranker=reranker,
    )


def _snapshot_and_hit() -> tuple[OnlineCorpusSnapshot, SearchHit]:
    child, parent, document = _context_nodes()
    snapshot = OnlineCorpusSnapshot(
        corpus=load_temporal_corpus(
            _root()
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
        batch_report=load_temporal_batch_report(
            _root()
            / "data"
            / "corpora"
            / "reports"
            / "temporal-repurchase-foundation-v1.batch.json"
        ),
        documents={document.document_id: document},
        children={child.chunk_id: child},
        parents={parent.parent_chunk_id: parent},
        chunk_set_hashes={document.document_id: "4" * 64},
        temporal_documents=_temporal_documents(),
        relation_evidence={},
    )
    hit = SearchHit(
        score=1,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.published_date.isoformat(),
        section_path=child.section_path,
        page_number=child.page_number,
        content=child.content,
        contextualized_content=f"{child.context_prefix}\n{child.content}",
        content_hash=child.content_hash,
        contextualized_content_hash=child.contextualized_content_hash,
        source_block_ids=child.source_block_ids,
        chunk_set_hash="4" * 64,
        embedding_config_fingerprint=(
            "c3e8bdaf00939e6aa68532374c4012948abe2c51aff12bb61ed102558dc9c37d"
        ),
        index_config_fingerprint=(
            "1beea3d8936231a709d62274a7d6bb48a65bfd45c7e47d33bb38352e8a9c271b"
        ),
    )
    return snapshot, hit


def _temporal_snapshot_and_hit() -> tuple[OnlineCorpusSnapshot, SearchHit]:
    child, parent, document = _context_nodes(
        document_id="document_apple_2025_q2_10q",
        title="Apple Inc. FY2025 Q2 Form 10-Q",
        document_type="10-Q",
        report_period="2025-Q2",
        published_date=date(2025, 5, 2),
        page_number=25,
        block_id="block_document_apple_2025_q2_10q_p0025_b0023",
    )
    snapshot = OnlineCorpusSnapshot(
        corpus=load_temporal_corpus(
            _root()
            / "data"
            / "corpora"
            / "temporal-repurchase-foundation-v1.json"
        ),
        batch_report=load_temporal_batch_report(
            _root()
            / "data"
            / "corpora"
            / "reports"
            / "temporal-repurchase-foundation-v1.batch.json"
        ),
        documents={document.document_id: document},
        children={child.chunk_id: child},
        parents={parent.parent_chunk_id: parent},
        chunk_set_hashes={document.document_id: "4" * 64},
        temporal_documents=_temporal_documents(),
        relation_evidence=_relation_evidence(),
    )
    hit = _search_hit(
        child=child,
        document=document,
        chunk_set_hash="4" * 64,
    )
    return snapshot, hit


def _context_nodes(
    *,
    document_id: str = "document_apple_2024_10k",
    title: str = "Apple Inc. 2024 Form 10-K",
    document_type: str = "10-K",
    report_period: str = "2024-FY",
    published_date: date = date(2024, 11, 1),
    page_number: int = 22,
    block_id: str = "block_document_apple_2024_10k_p0022_b0027",
) -> tuple[
    ChildChunk,
    ParentChunk,
    RetrievalDocumentMetadata,
]:
    parent_id = f"parent_{'a' * 32}"
    child_id = f"chunk_{'1' * 32}"
    content = "The Board authorized up to $110 billion for repurchases."
    prefix = (
        "公司: Apple Inc.\n文档: Apple Inc. 2024 Form 10-K\n"
        "发布日期: 2024-11-01\n章节: PART II / Buybacks\n内容:"
    )
    span = ChunkSourceSpan(
        block_id=block_id,
        page_index=page_number - 1,
        page_number=page_number,
        start_char=0,
        end_char=len(content),
        bbox=NormalizedRect(x0=0.1, y0=0.2, x1=0.9, y1=0.3),
    )
    child = ChildChunk(
        chunk_id=child_id,
        ordinal=0,
        parent_chunk_id=parent_id,
        section_path=("PART II", "Buybacks"),
        page_index=page_number - 1,
        page_number=page_number,
        content=content,
        content_hash=text_sha256(content),
        context_prefix=prefix,
        context_prefix_version="v1",
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=40,
        contextualized_token_count=65,
        primary_block_id=span.block_id,
        source_block_ids=(span.block_id,),
        source_spans=(span,),
        rects=(span.bbox,),
        forced_split=False,
    )
    parent = ParentChunk(
        parent_chunk_id=parent_id,
        ordinal=0,
        section_path=("PART II", "Buybacks"),
        content_type="section",
        content=content,
        content_hash=text_sha256(content),
        token_count=120,
        page_start=page_number,
        page_end=page_number,
        source_spans=(span,),
        child_chunk_ids=(child_id,),
    )
    document = RetrievalDocumentMetadata(
        document_id=document_id,
        company_code="AAPL",
        company_name="Apple Inc.",
        title=title,
        document_type=document_type,
        report_period=report_period,
        published_date=published_date,
        source_hash="3" * 64,
    )
    return child, parent, document


def _search_hit(
    *,
    child: ChildChunk,
    document: RetrievalDocumentMetadata,
    chunk_set_hash: str,
) -> SearchHit:
    return SearchHit(
        score=1,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.published_date.isoformat(),
        section_path=child.section_path,
        page_number=child.page_number,
        content=child.content,
        contextualized_content=f"{child.context_prefix}\n{child.content}",
        content_hash=child.content_hash,
        contextualized_content_hash=child.contextualized_content_hash,
        source_block_ids=child.source_block_ids,
        chunk_set_hash=chunk_set_hash,
        embedding_config_fingerprint=(
            "c3e8bdaf00939e6aa68532374c4012948abe2c51aff12bb61ed102558dc9c37d"
        ),
        index_config_fingerprint=(
            "1beea3d8936231a709d62274a7d6bb48a65bfd45c7e47d33bb38352e8a9c271b"
        ),
    )


def _temporal_documents() -> dict[str, TemporalDocumentDescriptor]:
    corpus = load_temporal_corpus(
        _root()
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    catalog = DocumentManifestCatalog(_root() / "data" / "manifests")
    return {
        corpus_document.document_id: TemporalDocumentDescriptor(
            document_id=manifest.document.document_id,
            company_code=manifest.document.company_code,
            document_type=manifest.document.document_type,
            report_period=manifest.document.report_period,
            published_date=manifest.document.published_date,
        )
        for corpus_document in corpus.documents
        for manifest in (
            catalog.load_manifest(corpus_document.manifest_file_name),
        )
    }


def _relation_evidence() -> dict[str, TemporalRelationEvidenceLocator]:
    return {
        relation.evidence_block_id: TemporalRelationEvidenceLocator(
            block_id=relation.evidence_block_id,
            page_number=_page_number(relation.evidence_block_id),
            chunk_ids=(f"chunk_relation_{index:02d}",),
        )
        for index, relation in enumerate(
            load_temporal_corpus(
                _root()
                / "data"
                / "corpora"
                / "temporal-repurchase-foundation-v1.json"
            ).relations,
            start=1,
        )
    }


def _page_number(block_id: str) -> int:
    match = re.search(r"_p(?P<page>[0-9]{4})_", block_id)
    if match is None:
        raise AssertionError(block_id)
    return int(match.group("page"))


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
