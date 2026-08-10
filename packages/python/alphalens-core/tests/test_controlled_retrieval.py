from datetime import date
from pathlib import Path

from alphalens_core.chunks import (
    ChildChunk,
    ChunkSourceSpan,
    ParentChunk,
    text_sha256,
)
from alphalens_core.documents import NormalizedRect
from alphalens_core.retrieval import (
    ControlledContextCompilerConfig,
    ControlledQueryInput,
    OnlineRetrievalResult,
    RetrievalDocumentMetadata,
    compile_context_pack,
    fuse_online_rrf,
    load_controlled_retrieval_config,
    route_controlled_query,
)


def test_router_executes_one_supported_company_and_parses_as_of() -> None:
    config = _config()
    resolution = route_controlled_query(
        ControlledQueryInput(
            raw_query=(
                "截至 2025年5月2日 苹果披露的股票回购授权还剩多少?"
            ),
            reference_date=date(2026, 8, 3),
        ),
        config=config,
    )

    assert resolution.status == "EXECUTE"
    assert resolution.company_code == "AAPL"
    assert resolution.route == "temporal_rag"
    assert resolution.language == "zh-CN"
    assert resolution.temporal.as_of == date(2025, 5, 2)
    assert resolution.temporal.published_to == date(2025, 5, 2)
    assert "AS_OF_HARD_FILTER" in resolution.reason_codes


def test_router_clarifies_missing_or_ambiguous_company_without_search() -> None:
    config = _config()

    missing = route_controlled_query(
        ControlledQueryInput(
            raw_query="最近一次股票回购授权是多少?",
            reference_date=date(2026, 8, 3),
        ),
        config=config,
    )
    ambiguous = route_controlled_query(
        ControlledQueryInput(
            raw_query="比较 Apple 与 NVIDIA 的股票回购授权。",
            reference_date=date(2026, 8, 3),
        ),
        config=config,
    )

    assert missing.status == "CLARIFICATION_REQUIRED"
    assert missing.reason_codes == ("COMPANY_REQUIRED",)
    assert ambiguous.status == "CLARIFICATION_REQUIRED"
    assert ambiguous.detected_company_codes == ("AAPL", "NVDA")


def test_router_refuses_advice_and_defers_agent_route() -> None:
    config = _config()

    refused = route_controlled_query(
        ControlledQueryInput(
            raw_query="你觉得我是否买入 Apple? 请给投资建议。",
            reference_date=date(2026, 8, 3),
        ),
        config=config,
    )
    deferred = route_controlled_query(
        ControlledQueryInput(
            raw_query="计算 NVIDIA 回购公告后的超额收益率。",
            reference_date=date(2026, 8, 3),
        ),
        config=config,
    )

    assert refused.status == "REFUSED"
    assert refused.company_code is None
    assert deferred.status == "ROUTE_DEFERRED"
    assert deferred.route == "agentic_mixed"
    assert deferred.company_code == "NVDA"


def test_router_converts_last_year_and_latest_constraint() -> None:
    resolution = route_controlled_query(
        ControlledQueryInput(
            raw_query="Apple 去年发布的最新 10-K 回购进展是什么?",
            reference_date=date(2026, 8, 3),
        ),
        config=_config(),
    )

    assert resolution.status == "EXECUTE"
    assert resolution.document_types == ("10-K",)
    assert resolution.temporal.report_year == 2025
    assert resolution.temporal.published_from == date(2025, 1, 1)
    assert resolution.temporal.published_to == date(2025, 12, 31)
    assert resolution.temporal.latest_only is True


def test_online_rrf_retains_contributions_and_deterministic_tie_break() -> None:
    config = _config()
    first, second = _result_pair()
    fused, trace = fuse_online_rrf(
        bm25_results=(first, second),
        dense_results=(
            second.model_copy(update={"rank": 1, "score": 0.9}),
            first.model_copy(update={"rank": 2, "score": 0.8}),
        ),
        parameters=config.retrieval,
    )

    assert tuple(item.chunk_id for item in fused) == tuple(
        sorted((first.chunk_id, second.chunk_id))
    )
    assert all(len(item.contributions) == 2 for item in trace)
    assert tuple(
        contribution.source for contribution in trace[0].contributions
    ) == ("bm25", "dense")


def test_context_compiler_expands_parent_deduplicates_and_balances_budget() -> None:
    child_a, child_b, parent, document = _context_fixture()
    config = ControlledContextCompilerConfig(
        evidence_limit=6,
        parent_group_limit=6,
        neighbor_window=1,
        budget_units=500,
        citation_prefix="E",
        deduplicate_within_document_by_content_hash=True,
        exact_model_tokens=False,
    )
    query = route_controlled_query(
        ControlledQueryInput(
            raw_query="Apple 披露的回购授权是多少?",
            reference_date=date(2026, 8, 3),
        ),
        config=_config(),
    )
    results = (
        _result_from_child(child_a, document, rank=1, score=0.03),
        _result_from_child(child_b, document, rank=2, score=0.02),
    )

    context = compile_context_pack(
        query=query,
        ranked_results=results,
        children={
            child_a.chunk_id: child_a,
            child_b.chunk_id: child_b,
        },
        parents={parent.parent_chunk_id: parent},
        documents={document.document_id: document},
        config=config,
    )

    assert len(context.evidence_groups) == 1
    group = context.evidence_groups[0]
    assert group.context_mode == "parent_full"
    assert group.context_units == parent.token_count
    assert context.allowed_citation_ids == ("E1",)
    assert context.coverage[0].status == "COVERED"
    assert context.budget.used_units == parent.token_count
    assert (
        context.budget.used_units + context.budget.remaining_units
        == context.budget.maximum_units
    )
    assert len(context.fingerprint) == 64


def _config():
    return load_controlled_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )


def _result_pair() -> tuple[OnlineRetrievalResult, OnlineRetrievalResult]:
    _, _, _, document = _context_fixture()
    first = OnlineRetrievalResult(
        rank=1,
        score=10.0,
        chunk_id=f"chunk_{'1' * 32}",
        parent_chunk_id=f"parent_{'a' * 32}",
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.published_date,
        page_number=22,
        section_path=("PART II", "Buybacks"),
        content_hash="1" * 64,
        content_excerpt="First result",
        source_spans=(_span("1"),),
    )
    second = first.model_copy(
        update={
            "rank": 2,
            "score": 9.0,
            "chunk_id": f"chunk_{'2' * 32}",
            "content_hash": "2" * 64,
            "content_excerpt": "Second result",
            "source_spans": (_span("2"),),
        }
    )
    return first, second


def _context_fixture() -> tuple[
    ChildChunk,
    ChildChunk,
    ParentChunk,
    RetrievalDocumentMetadata,
]:
    parent_id = f"parent_{'a' * 32}"
    child_a_id = f"chunk_{'1' * 32}"
    child_b_id = f"chunk_{'2' * 32}"
    content = "The Board authorized up to $110 billion for repurchases."
    prefix = (
        "公司: Apple Inc.\n文档: Apple Inc. 2024 Form 10-K\n"
        "发布日期: 2024-11-01\n章节: PART II / Buybacks\n内容:"
    )
    child_a = ChildChunk(
        chunk_id=child_a_id,
        ordinal=0,
        parent_chunk_id=parent_id,
        section_path=("PART II", "Buybacks"),
        page_index=21,
        page_number=22,
        content=content,
        content_hash=text_sha256(content),
        context_prefix=prefix,
        context_prefix_version="v1",
        contextualized_content_hash=text_sha256(f"{prefix}\n{content}"),
        token_count=40,
        contextualized_token_count=65,
        primary_block_id=_block_id("1"),
        source_block_ids=(_block_id("1"),),
        source_spans=(_span("1"),),
        rects=(_rect(),),
        forced_split=False,
    )
    child_b = child_a.model_copy(
        update={
            "chunk_id": child_b_id,
            "ordinal": 1,
            "primary_block_id": _block_id("2"),
            "source_block_ids": (_block_id("2"),),
            "source_spans": (_span("2"),),
        }
    )
    parent = ParentChunk(
        parent_chunk_id=parent_id,
        ordinal=0,
        section_path=("PART II", "Buybacks"),
        content_type="section",
        content=f"{content}\n{content}",
        content_hash=text_sha256(f"{content}\n{content}"),
        token_count=120,
        page_start=22,
        page_end=22,
        source_spans=(_span("1"), _span("2")),
        child_chunk_ids=(child_a_id, child_b_id),
    )
    document = RetrievalDocumentMetadata(
        document_id="document_apple_2024_10k",
        company_code="AAPL",
        company_name="Apple Inc.",
        title="Apple Inc. 2024 Form 10-K",
        document_type="10-K",
        report_period="2024-FY",
        published_date=date(2024, 11, 1),
        source_hash=f"sha256:{'3' * 64}",
    )
    return child_a, child_b, parent, document


def _result_from_child(
    child: ChildChunk,
    document: RetrievalDocumentMetadata,
    *,
    rank: int,
    score: float,
) -> OnlineRetrievalResult:
    return OnlineRetrievalResult(
        rank=rank,
        score=score,
        chunk_id=child.chunk_id,
        parent_chunk_id=child.parent_chunk_id,
        document_id=document.document_id,
        company_code=document.company_code,
        document_type=document.document_type,
        published_date=document.published_date,
        page_number=child.page_number,
        section_path=child.section_path,
        content_hash=child.content_hash,
        content_excerpt=child.content,
        source_spans=child.source_spans,
    )


def _block_id(suffix: str) -> str:
    return (
        "block_document_apple_2024_10k_p0022_b"
        f"{int(suffix):04d}"
    )


def _rect() -> NormalizedRect:
    return NormalizedRect(x0=0.1, y0=0.2, x1=0.9, y1=0.3)


def _span(suffix: str) -> ChunkSourceSpan:
    return ChunkSourceSpan(
        block_id=_block_id(suffix),
        page_index=21,
        page_number=22,
        start_char=0,
        end_char=20,
        bbox=_rect(),
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
