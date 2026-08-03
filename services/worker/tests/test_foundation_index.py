# ruff: noqa: RUF001
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import numpy as np
import pytest
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSet,
    ChunkSetMetrics,
    ChunkSourceSpan,
    ParentChunk,
    UnicodeBudgetTokenizer,
    build_child_chunk_id,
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
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchRuntimeInfo,
    load_index_config,
)
from alphalens_core.temporal import CorpusDocument, TemporalBatchDocumentResult
from alphalens_eval import (
    load_embedding_selection_config,
    load_foundation_embedding_config,
)
from alphalens_worker.foundation_index.service import (
    FoundationIndexBuildError,
    FoundationIndexPaths,
    FoundationIndexService,
    _ResolvedFoundationDocument,
)
from alphalens_worker.model_eval.cache import DocumentVectorCacheResult
from alphalens_worker.model_eval.models import DocumentVectorCacheManifest


class _FakeSearchBackend:
    def __init__(self, *, drop_last: bool = False) -> None:
        self.runtime = SearchRuntimeInfo(
            engine="elasticsearch",
            version="8.19.0",
            major_version=8,
            installed_plugins=("analysis-smartcn",),
        )
        self.drop_last = drop_last
        self.index_exists = False
        self.created_index: str | None = None
        self.mapping_meta: dict[str, str | bool | int] | None = None
        self.documents: dict[str, IndexDocument] = {}
        self.alias_targets: tuple[str, ...] = ()

    def runtime_info(self) -> SearchRuntimeInfo:
        return self.runtime

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        del settings
        self.index_exists = True
        self.created_index = index_name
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
        assert index_name == self.created_index
        assert batch_size == 100
        selected = documents[:-1] if self.drop_last else documents
        self.documents.update(
            {document.chunk_id: document for document in selected}
        )

    def refresh(self, index_name: str) -> None:
        assert index_name == self.created_index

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
        return IndexInspection(
            index_name=index_name,
            index_exists=True,
            alias_targets=self.alias_targets,
            document_count=len(self.documents),
            mapping_meta=self.mapping_meta,
            found_chunk_ids=tuple(
                sorted(
                    chunk_id
                    for chunk_id in expected_chunk_ids
                    if chunk_id in self.documents
                )
            ),
        )

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        assert alias_name == "alphalens_filings_foundation_current"
        self.alias_targets = (index_name,)


class _SyntheticFoundationService(FoundationIndexService):
    def __init__(
        self,
        *,
        paths: FoundationIndexPaths,
        backend: _FakeSearchBackend,
        documents: tuple[_ResolvedFoundationDocument, ...],
    ) -> None:
        super().__init__(
            paths=paths,
            manifest_catalog=cast(object, SimpleNamespace()),
            chunk_set_store=cast(object, SimpleNamespace()),
            index_config=load_index_config(
                _root()
                / "configs"
                / "indexing"
                / "elasticsearch-filings-foundation-v1.json"
            ),
            search_backend=backend,
        )
        self._synthetic_documents = documents

    def _load_owner_identities(self):
        selection_config = load_embedding_selection_config(
            _root()
            / "configs"
            / "eval"
            / "embedding-model-selection-onnx-int8-v1.json"
        )
        foundation_config = load_foundation_embedding_config(
            _root()
            / "configs"
            / "embedding"
            / "qwen3-embedding-0.6b-foundation-v1.json"
        )
        candidate = selection_config.candidates[1]
        corpus = SimpleNamespace(
            fingerprint=foundation_config.corpus.corpus_fingerprint,
            company_count=2,
            documents=tuple(
                document.corpus_document
                for document in self._synthetic_documents
            ),
        )
        batch = SimpleNamespace(
            fingerprint="f" * 64,
            documents=tuple(
                document.batch_document
                for document in self._synthetic_documents
            ),
        )
        return foundation_config, corpus, batch, candidate, SimpleNamespace()

    def _resolve_documents(self, **kwargs):
        del kwargs
        return self._synthetic_documents


def test_foundation_index_publication_is_verified_and_idempotent(
    tmp_path: Path,
) -> None:
    backend = _FakeSearchBackend()
    service = _service(tmp_path, backend)

    first = service.publish(published_on=date(2026, 8, 3))
    second = service.publish(published_on=date(2026, 8, 3))

    assert first.physical_index_status == "CREATED"
    assert first.alias_status == "SWITCHED"
    assert first.embedding_manifest_status == "STORED"
    assert first.index_report_status == "STORED"
    assert second.physical_index_status == "ALREADY_PRESENT"
    assert second.alias_status == "ALREADY_CURRENT"
    assert second.embedding_manifest_status == "ALREADY_PRESENT"
    assert second.index_report_status == "ALREADY_PRESENT"
    assert first.index_identity == second.index_identity
    assert first.indexed_child_count == 2
    assert len(backend.documents) == 2
    assert backend.alias_targets == (first.index_name,)
    assert {
        document.company_code for document in backend.documents.values()
    } == {"AAPL", "NVDA"}
    assert all(
        len(document.dense_vector) == 1024
        for document in backend.documents.values()
    )


def test_foundation_index_never_publishes_partial_corpus(
    tmp_path: Path,
) -> None:
    backend = _FakeSearchBackend(drop_last=True)
    service = _service(tmp_path, backend)

    with pytest.raises(FoundationIndexBuildError) as raised:
        service.publish(published_on=date(2026, 8, 3))

    assert raised.value.code == "physical_index_integrity_conflict"
    assert backend.alias_targets == ()


def _service(
    tmp_path: Path,
    backend: _FakeSearchBackend,
) -> _SyntheticFoundationService:
    paths = FoundationIndexPaths(
        selection_config_path=tmp_path / "unused-selection-config.json",
        selection_report_path=tmp_path / "unused-selection-report.json",
        foundation_embedding_config_path=tmp_path / "unused-foundation.json",
        corpus_directory=tmp_path,
        corpus_file_name="unused.json",
        batch_report_path=tmp_path / "unused-batch.json",
        runtime_root=tmp_path / "runtime",
        vector_cache_root=tmp_path / "vectors",
        embedding_manifest_path=tmp_path / "embedding-manifest.json",
        index_report_path=tmp_path / "index-report.json",
    )
    return _SyntheticFoundationService(
        paths=paths,
        backend=backend,
        documents=(
            _resolved_document(
                ordinal=0,
                document_id="document_foundation_alpha",
                company_code="AAPL",
                split="development",
                published_on=date(2024, 11, 1),
                seed="1",
                tmp_path=tmp_path,
            ),
            _resolved_document(
                ordinal=1,
                document_id="document_foundation_beta",
                company_code="NVDA",
                split="held_out",
                published_on=date(2025, 5, 28),
                seed="2",
                tmp_path=tmp_path,
            ),
        ),
    )


def _resolved_document(
    *,
    ordinal: int,
    document_id: str,
    company_code: str,
    split: str,
    published_on: date,
    seed: str,
    tmp_path: Path,
) -> _ResolvedFoundationDocument:
    source_hash = seed * 64
    document_ir_hash = str(int(seed) + 2) * 64
    chunk_set_hash = str(int(seed) + 4) * 64
    chunk_set = _chunk_set(
        document_id=document_id,
        source_hash=source_hash,
        document_ir_hash=document_ir_hash,
        content=f"{company_code} selected Qwen foundation evidence.",
    )
    manifest = DocumentManifest(
        schema_version="1.0",
        manifest_id=f"foundation.{company_code.lower()}",
        verified_at=date(2026, 8, 3),
        document=DocumentManifestEntry(
            document_id=document_id,
            company_code=company_code,
            company_name=f"{company_code} Company",
            title=f"{company_code} Foundation Filing",
            document_type="10-K",
            published_date=published_on,
            source=DocumentSource(
                name="Synthetic fixture",
                url=f"https://example.com/{document_id}.pdf",
                allowed_host="example.com",
                media_type="application/pdf",
                expected_sha256=source_hash,
                expected_size_bytes=100,
                file_name=f"{document_id}.pdf",
            ),
        ),
    )
    corpus_document = CorpusDocument(
        manifest_file_name=f"{document_id}.json",
        document_id=document_id,
        company_code=company_code,
        split=cast(object, split),
        event_ids=(f"event_{company_code.lower()}_repurchase",),
    )
    batch_document = TemporalBatchDocumentResult(
        manifest_file_name=f"{document_id}.json",
        document_id=document_id,
        company_code=company_code,
        split=cast(object, split),
        published_date=published_on,
        source_artifact_status="ALREADY_PRESENT",
        parse_artifact_status="ALREADY_PRESENT",
        parse_status="PARSED",
        chunk_artifact_status="ALREADY_PRESENT",
        source_hash=source_hash,
        source_size_bytes=100,
        document_ir_hash=document_ir_hash,
        parser_fingerprint="a" * 64,
        page_count=1,
        text_block_count=1,
        parse_quality=1,
        chunk_set_hash=chunk_set_hash,
        chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
        parent_count=1,
        child_count=1,
        represented_source_character_ratio=1,
    )
    vectors = np.ones((1, 1024), dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    foundation_config = load_foundation_embedding_config(
        _root()
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    cache_manifest = DocumentVectorCacheManifest(
        schema_version="1.0",
        cache_version="embedding-selection-vector-cache-v1",
        candidate_id="qwen3-embedding-0.6b",
        candidate_config_fingerprint=(
            foundation_config.candidate_config_fingerprint
        ),
        runtime_fingerprint=foundation_config.runtime_fingerprint,
        document_id=document_id,
        chunk_set_hash=chunk_set_hash,
        chunk_config_fingerprint=chunk_set.chunk_config_fingerprint,
        vector_file_name="vectors.npy",
        vector_file_sha256=str(int(seed) + 6) * 64,
        vector_file_size_bytes=vectors.nbytes,
        chunk_ids_sha256=str(int(seed) + 7) * 64,
        vector_count=1,
        dimensions=1024,
        maximum_token_count=64,
        truncated_input_count=0,
        normalized_vectors=True,
        embedding_seconds=0.1,
    )
    return _ResolvedFoundationDocument(
        corpus_document=corpus_document,
        batch_document=batch_document,
        source_manifest=manifest,
        chunk_set=chunk_set,
        vector_cache=DocumentVectorCacheResult(
            status="ALREADY_PRESENT",
            manifest=cache_manifest,
            vectors=vectors,
            cache_directory=tmp_path / f"cache-{ordinal}",
        ),
    )


def _chunk_set(
    *,
    document_id: str,
    source_hash: str,
    document_ir_hash: str,
    content: str,
) -> ChunkSet:
    config = load_chunk_config(
        _root() / "configs" / "chunking" / "parent-child-filings-v2.json"
    )
    span = ChunkSourceSpan(
        block_id=f"block_{document_id}_p0001_b0000",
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
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    child_id = build_child_chunk_id(
        document_ir_hash=document_ir_hash,
        chunk_config_fingerprint=config.fingerprint,
        ordinal=0,
        content_hash=content_hash,
        source_identity=source_identity,
    )
    prefix = "\n".join(
        (
            "公司：Synthetic",
            "文档：Foundation Fixture",
            "发布日期：2026-08-03",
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
        contextualized_token_count=tokenizer.count(
            f"{prefix}\n{content}"
        ),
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
        document_id=document_id,
        source_hash=source_hash,
        document_ir_hash=document_ir_hash,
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


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
