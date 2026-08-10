# ruff: noqa: RUF001
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from alphalens_api.documents.indexing import DocumentIndexService
from alphalens_api.documents.router import create_document_router
from alphalens_api.documents.schemas import (
    ChunkingIdentityDetail,
    DocumentChunkDetail,
    DocumentDetail,
)
from alphalens_api.documents.service import DocumentNotFoundError
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    LocalChunkSetStore,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_chunk_set_object_key,
    build_parent_chunk_id,
    canonical_chunk_set_bytes,
    chunk_set_sha256,
    load_chunk_config,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import NormalizedRect
from alphalens_core.embeddings import (
    EmbeddingRecord,
    EmbeddingSet,
    EmbeddingSetMetrics,
    LocalEmbeddingSetStore,
    build_embedding_set_object_key,
    canonical_embedding_set_bytes,
    embedding_set_sha256,
    load_embedding_candidate_registry,
    load_embedding_config,
)
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchRuntimeInfo,
    build_index_identity,
    expected_index_mapping_meta,
    load_index_config,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

DOCUMENT_ID = "document_index_api_fixture"
SOURCE_SHA256 = "a" * 64
DOCUMENT_IR_SHA256 = "b" * 64


class _StubDocumentService:
    def get_document(self, document_id: str) -> DocumentDetail:
        if document_id != DOCUMENT_ID:
            raise DocumentNotFoundError(document_id)
        return DocumentDetail(
            manifest_id="index.api.fixture",
            manifest_verified_at=date(2026, 8, 2),
            document_id=DOCUMENT_ID,
            company_code="TEST",
            company_name="Test Company",
            title="Index API Fixture",
            document_type="10-K",
            event_type=None,
            published_date=date(2026, 1, 1),
            report_period=None,
            event_date=None,
            source_name="Local Fixture",
            source_url="https://example.com/index-api.pdf",
            source_hash=f"sha256:{SOURCE_SHA256}",
            ingestion_status="VALIDATED",
            content_available=True,
            content_type="application/pdf",
            content_length=128,
            ingested_at=None,
            content_url=f"/api/v1/documents/{DOCUMENT_ID}/content",
            file_name="index-api.pdf",
        )


class _StubChunkService:
    def __init__(self, detail: DocumentChunkDetail) -> None:
        self._detail = detail

    def get_document_chunks(self, document_id: str) -> DocumentChunkDetail:
        if document_id != DOCUMENT_ID:
            raise DocumentNotFoundError(document_id)
        return self._detail


class _UnusedParseService:
    def get_document_parse(self, document_id: str) -> None:
        raise AssertionError(f"parse route was not expected for {document_id}")


class _FakeSearchBackend:
    def __init__(
        self,
        *,
        mapping_meta: dict[str, str | bool | int],
        chunk_ids: tuple[str, ...],
        corrupt_mapping: bool = False,
    ) -> None:
        self._mapping_meta = dict(mapping_meta)
        if corrupt_mapping:
            self._mapping_meta["chunk_set_hash"] = "f" * 64
        self._chunk_ids = chunk_ids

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
        del alias_name
        assert tuple(expected_chunk_ids) == self._chunk_ids
        return IndexInspection(
            index_name=index_name,
            index_exists=True,
            alias_targets=(index_name,),
            document_count=len(self._chunk_ids),
            mapping_meta=self._mapping_meta,
            found_chunk_ids=self._chunk_ids,
        )

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        raise AssertionError((alias_name, index_name))


def test_index_api_reports_chunk_ready_before_embedding_exists(
    tmp_path: Path,
) -> None:
    client = _create_client(tmp_path, store_embedding=False)

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/index")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "NOT_STARTED"
    assert detail["chunkAvailable"] is True
    assert detail["embeddingAvailable"] is False
    assert detail["candidateGate"]["selectionStatus"] == "PENDING_HARD_NEGATIVE_EVAL"
    assert detail["candidateGate"]["goldDatasetAvailable"] is True
    assert (
        detail["candidateGate"]["goldDatasetStatus"]
        == "FOUNDATION_DEVELOPMENT_ONLY"
    )
    assert detail["candidateGate"]["selectionEligible"] is False
    assert (
        detail["candidateGate"]["productionCandidateEvaluationCompleted"]
        is False
    )
    assert detail["embedding"]["productionModel"] is False
    assert detail["retrievalPerformed"] is False


def test_index_api_projects_verified_embedding_index_and_alias(
    tmp_path: Path,
) -> None:
    client = _create_client(tmp_path, store_embedding=True)

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/index")

    assert response.status_code == 200
    detail = response.json()
    assert detail["status"] == "INDEXED"
    assert detail["embeddingAvailable"] is True
    assert detail["engineAvailable"] is True
    assert detail["indexAvailable"] is True
    assert detail["embedding"]["dimensions"] == 1024
    assert detail["indexing"]["textAnalyzer"] == "smartcn"
    assert detail["indexedDocumentCount"] == 1
    assert detail["pluginVerified"] is True
    assert detail["completeChunkIdSetVerified"] is True
    assert detail["aliasTargetVerified"] is True
    assert detail["semanticQualityEvaluated"] is False
    assert detail["retrievalQualityEvaluated"] is False


def test_index_api_returns_structured_error_for_mapping_identity_drift(
    tmp_path: Path,
) -> None:
    client = _create_client(
        tmp_path,
        store_embedding=True,
        corrupt_mapping=True,
    )

    response = client.get(f"/api/v1/documents/{DOCUMENT_ID}/index")

    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "document_index_integrity_error"


def test_index_api_rejects_unknown_document(tmp_path: Path) -> None:
    client = _create_client(tmp_path, store_embedding=False)

    response = client.get("/api/v1/documents/document_missing/index")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "document_not_found"


def _create_client(
    tmp_path: Path,
    *,
    store_embedding: bool,
    corrupt_mapping: bool = False,
) -> TestClient:
    repository_root = Path(__file__).resolve().parents[3]
    chunk_config = load_chunk_config(
        repository_root / "configs" / "chunking" / "parent-child-v1.json"
    )
    embedding_config = load_embedding_config(
        repository_root
        / "configs"
        / "embedding"
        / "deterministic-fixture-v1.json"
    )
    index_config = load_index_config(
        repository_root / "configs" / "indexing" / "elasticsearch-v1.json"
    )
    chunk_set = _chunk_set()
    chunk_payload = canonical_chunk_set_bytes(chunk_set)
    chunk_hash = chunk_set_sha256(chunk_payload)
    object_root = tmp_path / "objects"
    chunk_store = LocalChunkSetStore(object_root)
    chunk_store.put_bytes(
        object_key=build_chunk_set_object_key(
            DOCUMENT_ID,
            DOCUMENT_IR_SHA256,
            chunk_config.fingerprint,
        ),
        payload=chunk_payload,
        document_id=DOCUMENT_ID,
        document_ir_sha256=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=chunk_config.fingerprint,
    )
    chunk_detail = DocumentChunkDetail(
        document_id=DOCUMENT_ID,
        source_hash=f"sha256:{SOURCE_SHA256}",
        source_available=True,
        parse_available=True,
        artifact_available=True,
        status="CHUNKED",
        chunking=ChunkingIdentityDetail(
            config_version=chunk_config.config_version,
            fingerprint=chunk_config.fingerprint,
            strategy=chunk_config.strategy,
            tokenizer_name=chunk_config.tokenizer.name,
            tokenizer_version=chunk_config.tokenizer.version,
            exact_model_tokens=False,
            context_prefix_version=chunk_config.contextual_prefix.version,
        ),
        document_ir_hash=f"sha256:{DOCUMENT_IR_SHA256}",
        chunk_set_hash=f"sha256:{chunk_hash}",
        source_text_block_count=1,
        included_text_block_count=1,
        excluded_boilerplate_block_count=0,
        parent_count=1,
        child_count=1,
        maximum_child_units=chunk_set.metrics.maximum_child_units,
        maximum_contextualized_child_units=(
            chunk_set.metrics.maximum_contextualized_child_units
        ),
        forced_overlap_child_count=0,
        represented_source_character_ratio=1,
    )
    embedding_store = LocalEmbeddingSetStore(object_root)
    embedding_hash = "d" * 64
    if store_embedding:
        embedding_set = _embedding_set(
            chunk_set,
            chunk_set_hash=chunk_hash,
        )
        embedding_payload = canonical_embedding_set_bytes(embedding_set)
        embedding_hash = embedding_set_sha256(embedding_payload)
        embedding_store.put_bytes(
            object_key=build_embedding_set_object_key(
                DOCUMENT_ID,
                chunk_hash,
                embedding_config.fingerprint,
            ),
            payload=embedding_payload,
            document_id=DOCUMENT_ID,
            chunk_set_sha256=chunk_hash,
            embedding_config_fingerprint=embedding_config.fingerprint,
        )

    chunk_ids = tuple(child.chunk_id for child in chunk_set.children)
    index_identity = build_index_identity(
        chunk_set_hash=chunk_hash,
        embedding_set_hash=embedding_hash,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=index_config.fingerprint,
    )
    mapping_meta = expected_index_mapping_meta(
        index_identity=index_identity,
        chunk_set_hash=chunk_hash,
        embedding_set_hash=embedding_hash,
        embedding_config_version=embedding_config.config_version,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config=index_config,
        chunk_ids=chunk_ids,
    )
    backend = _FakeSearchBackend(
        mapping_meta=mapping_meta,
        chunk_ids=chunk_ids,
        corrupt_mapping=corrupt_mapping,
    )
    document_service = _StubDocumentService()
    chunk_service = _StubChunkService(chunk_detail)
    index_service = DocumentIndexService(
        document_service=document_service,  # type: ignore[arg-type]
        document_chunk_service=chunk_service,  # type: ignore[arg-type]
        chunk_set_store=chunk_store,
        embedding_set_store=embedding_store,
        chunk_config=chunk_config,
        embedding_candidate_registry=load_embedding_candidate_registry(
            repository_root / "configs" / "embedding" / "candidates-v1.json"
        ),
        embedding_config=embedding_config,
        index_config=index_config,
        search_backend=backend,
    )
    application = FastAPI()
    application.include_router(
        create_document_router(
            document_service,  # type: ignore[arg-type]
            _UnusedParseService(),  # type: ignore[arg-type]
            chunk_service,  # type: ignore[arg-type]
            index_service,
        ),
        prefix="/api/v1",
    )
    return TestClient(application)


def _chunk_set() -> ChunkSet:
    repository_root = Path(__file__).resolve().parents[3]
    config = load_chunk_config(
        repository_root / "configs" / "chunking" / "parent-child-v1.json"
    )
    content = "AlphaLens compact index API fixture."
    span = ChunkSourceSpan(
        block_id=f"block_{DOCUMENT_ID}_p0001_b0000",
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(content),
        bbox=NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2),
        overlap_from_previous=False,
    )
    source_identity = source_spans_identity((span,))
    content_hash = text_sha256(content)
    parent_id = build_parent_chunk_id(
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    child_id = build_child_chunk_id(
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    prefix = "\n".join(
        (
            "公司：Test Company",
            "文档：Index API Fixture",
            "发布日期：2026-01-01",
            "章节：Fixture",
            "内容：",
        )
    )
    tokenizer = UnicodeBudgetTokenizer(config.tokenizer)
    child = ChildChunk(
        chunk_id=child_id,
        ordinal=0,
        parent_chunk_id=parent_id,
        section_path=("Fixture",),
        page_index=0,
        page_number=1,
        content_type="paragraph",
        content=content,
        content_hash=content_hash,
        context_prefix=prefix,
        context_prefix_version=config.contextual_prefix.version,
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=tokenizer.count(content),
        contextualized_token_count=tokenizer.count(f"{prefix}\n{content}"),
        token_count_exact=False,
        primary_block_id=span.block_id,
        source_block_ids=(span.block_id,),
        source_spans=(span,),
        rects=(span.bbox,),
        forced_split=False,
    )
    parent = ParentChunk(
        parent_chunk_id=parent_id,
        ordinal=0,
        section_path=("Fixture",),
        content_type="section",
        content=content,
        content_hash=content_hash,
        token_count=tokenizer.count(content),
        token_count_exact=False,
        page_start=1,
        page_end=1,
        source_spans=(span,),
        child_chunk_ids=(child_id,),
    )
    non_whitespace = sum(not character.isspace() for character in content)
    return ChunkSet(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_SHA256,
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_config_version=config.config_version,
        chunk_config_fingerprint=config.fingerprint,
        strategy=config.strategy,
        tokenizer_name=config.tokenizer.name,
        tokenizer_version=config.tokenizer.version,
        exact_model_tokens=False,
        context_prefix_version=config.contextual_prefix.version,
        excluded_boilerplate_block_ids=(),
        parents=(parent,),
        children=(child,),
        metrics=ChunkSetMetrics(
            source_text_block_count=1,
            included_text_block_count=1,
            excluded_boilerplate_block_count=0,
            ignored_image_block_count=0,
            parent_count=1,
            child_count=1,
            recursive_split_count=0,
            forced_overlap_child_count=0,
            undersized_child_count=1,
            minimum_parent_units=tokenizer.count(content),
            average_parent_units=tokenizer.count(content),
            maximum_parent_units=tokenizer.count(content),
            minimum_child_units=tokenizer.count(content),
            average_child_units=tokenizer.count(content),
            maximum_child_units=tokenizer.count(content),
            maximum_contextualized_child_units=tokenizer.count(
                f"{prefix}\n{content}"
            ),
            source_non_whitespace_characters=non_whitespace,
            represented_non_whitespace_characters=non_whitespace,
            represented_source_character_ratio=1,
            exact_model_tokens=False,
        ),
    )


def _embedding_set(
    chunk_set: ChunkSet,
    *,
    chunk_set_hash: str,
) -> EmbeddingSet:
    repository_root = Path(__file__).resolve().parents[3]
    config = load_embedding_config(
        repository_root
        / "configs"
        / "embedding"
        / "deterministic-fixture-v1.json"
    )
    child = chunk_set.children[0]
    vector = (1.0,) + (0.0,) * 1023
    return EmbeddingSet(
        schema_version="1.0",
        document_id=chunk_set.document_id,
        source_hash=chunk_set.source_hash,
        document_ir_hash=chunk_set.document_ir_hash,
        chunk_set_hash=chunk_set_hash,
        chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
        embedding_config_version=config.config_version,
        embedding_config_fingerprint=config.fingerprint,
        provider=config.provider,
        model_id=config.model_id,
        model_revision=config.model_revision,
        dimensions=config.dimensions,
        distance_metric=config.distance_metric,
        normalized=True,
        input_field=config.input_field,
        production_model=False,
        semantic_quality_evaluated=False,
        retrieval_performed=False,
        embeddings=(
            EmbeddingRecord(
                ordinal=child.ordinal,
                chunk_id=child.chunk_id,
                parent_chunk_id=child.parent_chunk_id,
                content_hash=child.content_hash,
                contextualized_content_hash=child.contextualized_content_hash,
                vector=vector,
            ),
        ),
        metrics=EmbeddingSetMetrics(
            child_count=1,
            vector_count=1,
            dimensions=1024,
            zero_vector_count=0,
            duplicate_vector_count=0,
            minimum_l2_norm=1,
            maximum_l2_norm=1,
            normalized_vectors=True,
            semantic_quality_evaluated=False,
        ),
    )
