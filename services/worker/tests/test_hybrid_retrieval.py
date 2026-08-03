# ruff: noqa: RUF001
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from alphalens_core.chunks import (
    ChildChunk,
    ChunkSourceSpan,
    load_chunk_config,
    text_sha256,
)
from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestEntry,
    DocumentSource,
    NormalizedRect,
)
from alphalens_core.indexing import (
    SearchHit,
    SearchQueryFilters,
    SearchResultPage,
    load_index_config,
)
from alphalens_eval import load_hybrid_retrieval_config
from alphalens_worker.retrieval_eval.service import (
    HybridRetrievalPaths,
    HybridRetrievalRunError,
    HybridRetrievalService,
    _DocumentSearchIdentity,
    _FrozenInputs,
)


def test_hybrid_hit_enrichment_uses_canonical_child_spans() -> None:
    config = load_hybrid_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    child = _child()
    manifest = _manifest()
    document = _DocumentSearchIdentity(
        manifest=manifest,
        chunk_set=cast(object, SimpleNamespace()),
        chunk_set_hash="b" * 64,
    )
    inputs = cast(
        _FrozenInputs,
        SimpleNamespace(
            children={child.chunk_id: child},
            documents={manifest.document.document_id: document},
        ),
    )
    service = _service()
    hit = _hit(child, manifest)
    page = SearchResultPage(
        took_milliseconds=4,
        timed_out=False,
        hits=(hit,),
    )

    results = service._rank_hits(
        page,
        filters=SearchQueryFilters(company_codes=("AAPL",)),
        inputs=inputs,
        config=config,
        score_precision_decimals=12,
    )

    assert results[0].chunk_id == child.chunk_id
    assert results[0].source_spans[0].block_id == child.primary_block_id
    assert results[0].content_excerpt.endswith(child.content)

    drifted_hit = hit.model_copy(update={"chunk_set_hash": "c" * 64})
    drifted_page = SearchResultPage(
        took_milliseconds=4,
        timed_out=False,
        hits=(drifted_hit,),
    )
    with pytest.raises(
        HybridRetrievalRunError,
        match="Search hit identity drifted",
    ):
        service._rank_hits(
            drifted_page,
            filters=SearchQueryFilters(company_codes=("AAPL",)),
            inputs=inputs,
            config=config,
            score_precision_decimals=12,
        )


def test_hybrid_hit_rejects_company_filter_crossing() -> None:
    config = load_hybrid_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    child = _child()
    manifest = _manifest()
    inputs = cast(
        _FrozenInputs,
        SimpleNamespace(
            children={child.chunk_id: child},
            documents={
                manifest.document.document_id: _DocumentSearchIdentity(
                    manifest=manifest,
                    chunk_set=cast(object, SimpleNamespace()),
                    chunk_set_hash="b" * 64,
                )
            },
        ),
    )

    with pytest.raises(
        HybridRetrievalRunError,
        match="company filter",
    ):
        _service()._rank_hits(
            SearchResultPage(
                took_milliseconds=1,
                timed_out=False,
                hits=(_hit(child, manifest),),
            ),
            filters=SearchQueryFilters(company_codes=("NVDA",)),
            inputs=inputs,
            config=config,
            score_precision_decimals=12,
        )


def _service() -> HybridRetrievalService:
    return HybridRetrievalService(
        paths=HybridRetrievalPaths(
            repository_root=_root(),
            retrieval_config_path=Path("unused"),
            retrieval_report_path=Path("unused"),
            selection_config_path=Path("unused"),
            selection_report_path=Path("unused"),
            foundation_embedding_config_path=Path("unused"),
            foundation_embedding_manifest_path=Path("unused"),
            foundation_index_report_path=Path("unused"),
            corpus_directory=Path("unused"),
            corpus_file_name="unused.json",
            batch_report_path=Path("unused"),
            dataset_path=Path("unused"),
            runtime_root=Path("unused"),
        ),
        manifest_catalog=cast(object, SimpleNamespace()),
        document_ir_store=cast(object, SimpleNamespace()),
        chunk_set_store=cast(object, SimpleNamespace()),
        index_config=load_index_config(
            _root()
            / "configs"
            / "indexing"
            / "elasticsearch-filings-foundation-v1.json"
        ),
        search_backend=cast(object, SimpleNamespace()),
    )


def _child() -> ChildChunk:
    config = load_chunk_config(
        _root()
        / "configs"
        / "chunking"
        / "parent-child-filings-v2.json"
    )
    content = "Apple authorized a new share repurchase amount."
    prefix = "\n".join(
        (
            "公司：Apple Inc.",
            "文档：Apple Test Filing",
            "发布日期：2024-11-01",
            "章节：Share repurchase",
            "内容：",
        )
    )
    span = ChunkSourceSpan(
        block_id="block_document_apple_test_p0001_b0001",
        page_index=0,
        page_number=1,
        start_char=0,
        end_char=len(content),
        bbox=NormalizedRect(x0=0.1, y0=0.1, x1=0.9, y1=0.2),
        overlap_from_previous=False,
    )
    return ChildChunk(
        chunk_id=f"chunk_{'1' * 32}",
        ordinal=0,
        parent_chunk_id=f"parent_{'2' * 32}",
        section_path=("Share repurchase",),
        page_index=0,
        page_number=1,
        content_type="paragraph",
        content=content,
        content_hash=text_sha256(content),
        context_prefix=prefix,
        context_prefix_version=config.contextual_prefix.version,
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=20,
        contextualized_token_count=50,
        token_count_exact=False,
        primary_block_id=span.block_id,
        source_block_ids=(span.block_id,),
        source_spans=(span,),
        rects=(span.bbox,),
        forced_split=False,
    )


def _manifest() -> DocumentManifest:
    return DocumentManifest(
        schema_version="1.0",
        manifest_id="hybrid.apple.test",
        verified_at=date(2026, 8, 3),
        document=DocumentManifestEntry(
            document_id="document_apple_test",
            company_code="AAPL",
            company_name="Apple Inc.",
            title="Apple Test Filing",
            document_type="10-K",
            published_date=date(2024, 11, 1),
            source=DocumentSource(
                name="Synthetic",
                url="https://example.com/apple.pdf",
                allowed_host="example.com",
                media_type="application/pdf",
                expected_sha256="a" * 64,
                expected_size_bytes=100,
                file_name="apple.pdf",
            ),
        ),
    )


def _hit(
    child: ChildChunk,
    manifest: DocumentManifest,
) -> SearchHit:
    config = load_hybrid_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    return SearchHit(
        score=12.3456789012345,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=manifest.document.document_id,
        company_code=manifest.document.company_code,
        document_type=manifest.document.document_type,
        published_date=manifest.document.published_date.isoformat(),
        section_path=child.section_path,
        page_number=child.page_number,
        content=child.content,
        contextualized_content=(
            f"{child.context_prefix}\n{child.content}"
        ),
        content_hash=child.content_hash,
        contextualized_content_hash=(
            child.contextualized_content_hash
        ),
        source_block_ids=child.source_block_ids,
        chunk_set_hash="b" * 64,
        embedding_config_fingerprint=(
            config.embedding.config_fingerprint
        ),
        index_config_fingerprint=(
            config.index.index_config_fingerprint
        ),
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
