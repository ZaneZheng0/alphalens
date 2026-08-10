# ruff: noqa: RUF001
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    ParentChunk,
    StoredChunkSet,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
    build_chunk_set_object_key,
    build_parent_chunk_id,
    load_chunk_config,
    source_spans_identity,
    text_sha256,
)
from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestEntry,
    DocumentSource,
    NormalizedRect,
)
from alphalens_core.embeddings import (
    LocalEmbeddingSetStore,
    load_embedding_config,
    parse_embedding_set_bytes,
)
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchRuntimeInfo,
    load_index_config,
)
from alphalens_worker.context import ResolvedChunkSet
from alphalens_worker.embedding import DocumentEmbeddingService
from alphalens_worker.indexing import DocumentIndexingService, IndexBuildError

DOCUMENT_ID = "document_embedding_worker_fixture"
SOURCE_SHA256 = "a" * 64
DOCUMENT_IR_SHA256 = "b" * 64
CHUNK_SET_SHA256 = "c" * 64


class _StubResolver:
    def __init__(self, resolved: ResolvedChunkSet) -> None:
        self._resolved = resolved

    def resolve(self, manifest_file_name: str) -> ResolvedChunkSet:
        assert manifest_file_name == "fixture.json"
        return self._resolved


class _FakeSearchBackend:
    def __init__(
        self,
        *,
        plugins: tuple[str, ...] = ("analysis-smartcn",),
        drop_bulk_documents: bool = False,
    ) -> None:
        self.runtime = SearchRuntimeInfo(
            engine="elasticsearch",
            version="8.19.0",
            major_version=8,
            installed_plugins=plugins,
        )
        self.drop_bulk_documents = drop_bulk_documents
        self.index_exists = False
        self.mapping_meta: dict[str, str | bool | int] | None = None
        self.documents: dict[str, IndexDocument] = {}
        self.alias_targets: tuple[str, ...] = ()
        self.created_index_name: str | None = None
        self.created_settings: Mapping[str, object] | None = None
        self.created_mappings: Mapping[str, object] | None = None

    def runtime_info(self) -> SearchRuntimeInfo:
        return self.runtime

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        assert not self.index_exists
        self.index_exists = True
        self.created_index_name = index_name
        self.created_settings = settings
        self.created_mappings = mappings
        raw_meta = mappings["_meta"]
        assert isinstance(raw_meta, dict)
        self.mapping_meta = raw_meta

    def bulk_index(
        self,
        *,
        index_name: str,
        documents: Sequence[IndexDocument],
        batch_size: int,
    ) -> None:
        assert index_name == self.created_index_name
        assert batch_size == 100
        selected = documents[:-1] if self.drop_bulk_documents else documents
        self.documents.update({document.chunk_id: document for document in selected})

    def refresh(self, index_name: str) -> None:
        assert index_name == self.created_index_name

    def inspect(
        self,
        *,
        index_name: str,
        alias_name: str,
        expected_chunk_ids: Sequence[str],
    ) -> IndexInspection:
        del alias_name
        if not self.index_exists:
            return IndexInspection(
                index_name=index_name,
                index_exists=False,
                alias_targets=self.alias_targets,
            )
        found = tuple(
            sorted(
                chunk_id
                for chunk_id in expected_chunk_ids
                if chunk_id in self.documents
            )
        )
        return IndexInspection(
            index_name=index_name,
            index_exists=True,
            alias_targets=self.alias_targets,
            document_count=len(self.documents),
            mapping_meta=self.mapping_meta,
            found_chunk_ids=found,
        )

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        del alias_name
        self.alias_targets = (index_name,)


def test_embedding_service_is_deterministic_idempotent_and_non_semantic(
    tmp_path: Path,
) -> None:
    resolved = _resolved_chunk_set()
    store = LocalEmbeddingSetStore(tmp_path / "objects")
    service = DocumentEmbeddingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=store,
        embedding_config=_embedding_config(),
    )

    first = service.embed("fixture.json")
    second = service.embed("fixture.json")
    embedding_set = parse_embedding_set_bytes(store.read_bytes(first.object_key))

    assert first.artifact_status == "STORED"
    assert second.artifact_status == "ALREADY_PRESENT"
    assert first.embedding_set_hash == second.embedding_set_hash
    assert first.vector_count == 1
    assert first.dimensions == 1024
    assert first.production_model is False
    assert first.semantic_quality_evaluated is False
    assert first.retrieval_performed is False
    assert embedding_set.embeddings[0].chunk_id == resolved.chunk_set.children[0].chunk_id
    assert len(embedding_set.embeddings[0].vector) == 1024
    assert embedding_set.metrics.zero_vector_count == 0
    assert embedding_set.metrics.duplicate_vector_count == 0
    assert embedding_set.metrics.minimum_l2_norm == pytest.approx(1, abs=2e-6)


def test_indexing_service_creates_verifies_and_reuses_immutable_index(
    tmp_path: Path,
) -> None:
    resolved = _resolved_chunk_set()
    embedding_store = LocalEmbeddingSetStore(tmp_path / "objects")
    embedding_service = DocumentEmbeddingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
    )
    embedding_service.embed("fixture.json")
    backend = _FakeSearchBackend()
    service = DocumentIndexingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
        index_config=_index_config(),
        search_backend=backend,
    )

    first = service.index("fixture.json")
    second = service.index("fixture.json")

    assert first.physical_index_status == "CREATED"
    assert first.alias_status == "SWITCHED"
    assert second.physical_index_status == "ALREADY_PRESENT"
    assert second.alias_status == "ALREADY_CURRENT"
    assert first.index_name == second.index_name
    assert first.indexed_document_count == 1
    assert first.plugin_verified is True
    assert first.complete_chunk_id_set_verified is True
    assert first.retrieval_performed is False
    assert first.retrieval_quality_evaluated is False
    assert backend.alias_targets == (first.index_name,)
    assert tuple(backend.documents) == (resolved.chunk_set.children[0].chunk_id,)
    indexed = next(iter(backend.documents.values()))
    assert indexed.contextualized_content.endswith(f"\n{indexed.content}")
    assert len(indexed.dense_vector) == 1024
    assert backend.created_mappings is not None
    properties = backend.created_mappings["properties"]
    assert isinstance(properties, dict)
    assert properties["content"]["analyzer"] == "smartcn"
    assert properties["dense_vector"]["dims"] == 1024


def test_indexing_service_fails_closed_when_smartcn_is_missing(
    tmp_path: Path,
) -> None:
    resolved = _resolved_chunk_set()
    embedding_store = LocalEmbeddingSetStore(tmp_path / "objects")
    DocumentEmbeddingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
    ).embed("fixture.json")
    service = DocumentIndexingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
        index_config=_index_config(),
        search_backend=_FakeSearchBackend(plugins=()),
    )

    with pytest.raises(IndexBuildError) as raised:
        service.index("fixture.json")

    assert raised.value.code == "elasticsearch_plugin_missing"


def test_indexing_service_never_publishes_partial_bulk_result(
    tmp_path: Path,
) -> None:
    resolved = _resolved_chunk_set()
    embedding_store = LocalEmbeddingSetStore(tmp_path / "objects")
    DocumentEmbeddingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
    ).embed("fixture.json")
    backend = _FakeSearchBackend(drop_bulk_documents=True)
    service = DocumentIndexingService(
        chunk_resolver=_StubResolver(resolved),  # type: ignore[arg-type]
        embedding_set_store=embedding_store,
        embedding_config=_embedding_config(),
        index_config=_index_config(),
        search_backend=backend,
    )

    with pytest.raises(IndexBuildError) as raised:
        service.index("fixture.json")

    assert raised.value.code == "index_document_count_conflict"
    assert backend.alias_targets == ()


def _resolved_chunk_set() -> ResolvedChunkSet:
    chunk_set = _chunk_set()
    config = _chunk_config()
    object_key = build_chunk_set_object_key(
        DOCUMENT_ID,
        DOCUMENT_IR_SHA256,
        config.fingerprint,
    )
    manifest = DocumentManifest(
        schema_version="1.0",
        manifest_id="embedding.worker.fixture",
        verified_at=date(2026, 8, 2),
        document=DocumentManifestEntry(
            document_id=DOCUMENT_ID,
            company_code="TEST",
            company_name="Test Company",
            title="Embedding Worker Fixture",
            document_type="10-K",
            published_date=date(2026, 1, 1),
            source=DocumentSource(
                name="Local Fixture",
                url="https://example.com/embedding-worker.pdf",
                allowed_host="example.com",
                media_type="application/pdf",
                expected_sha256=SOURCE_SHA256,
                expected_size_bytes=128,
                file_name="embedding-worker.pdf",
            ),
        ),
    )
    return ResolvedChunkSet(
        manifest=manifest,
        chunk_set=chunk_set,
        stored_chunk_set=StoredChunkSet(
            object_key=object_key,
            document_id=DOCUMENT_ID,
            document_ir_sha256=DOCUMENT_IR_SHA256,
            chunk_config_fingerprint=config.fingerprint,
            chunk_set_sha256=CHUNK_SET_SHA256,
            size_bytes=128,
            content_type="application/json",
            stored_at=datetime.now(UTC),
        ),
    )


def _chunk_set() -> ChunkSet:
    config = _chunk_config()
    content = "AlphaLens deterministic embedding and index fixture."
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
            "文档：Embedding Worker Fixture",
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


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _chunk_config():
    return load_chunk_config(
        _repository_root() / "configs" / "chunking" / "parent-child-v1.json"
    )


def _embedding_config():
    return load_embedding_config(
        _repository_root()
        / "configs"
        / "embedding"
        / "deterministic-fixture-v1.json"
    )


def _index_config():
    return load_index_config(
        _repository_root() / "configs" / "indexing" / "elasticsearch-v1.json"
    )
