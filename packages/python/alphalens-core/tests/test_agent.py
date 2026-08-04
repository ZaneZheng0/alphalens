# ruff: noqa: RUF001
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alphalens_core.agent import (
    AgentContractError,
    AgentPlannerRequest,
    AgentTaskEvent,
    CalculateEventReturnToolInput,
    QueryMarketDataToolInput,
    SearchDocumentsToolOutput,
    SearchToolEvidence,
    ToolRect,
    ToolSourceSpan,
    build_agent_event,
    calculate_event_return,
    load_market_data_snapshot,
    load_single_agent_config,
    plan_agent_task,
    query_market_snapshot,
    validate_supported_event_document,
)
from alphalens_core.retrieval import load_controlled_retrieval_config
from pydantic import ValidationError

EXPECTED_AGENT_CONFIG_FINGERPRINT = (
    "9a8c373ae47e946612004ccfbd88247a7875a5adf856c2f7f79b8085c00941ce"
)
EXPECTED_MARKET_DATA_FINGERPRINT = (
    "b832a073887247db7eba341c51e3371854e8901b5c7524d3d6ceb13966a92187"
)


def test_agent_config_and_market_snapshot_have_frozen_identities() -> None:
    config = _agent_config()
    snapshot = _market_snapshot()

    assert config.fingerprint == EXPECTED_AGENT_CONFIG_FINGERPRINT
    assert snapshot.fingerprint == EXPECTED_MARKET_DATA_FINGERPRINT
    assert tuple(tool.name for tool in config.tools) == (
        "search_documents",
        "inspect_document_artifact",
        "query_market_data",
        "calculate_event_return",
    )
    assert snapshot.boundaries.runtime_network_access is False


def test_agent_planner_builds_exact_four_tool_dependency_chain() -> None:
    plan = plan_agent_task(
        AgentPlannerRequest(
            raw_query=(
                "截至 2024-08-28，NVIDIA 股票回购披露后未来两个交易日"
                "相对 SPY 的超额收益是多少？"
            ),
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )

    assert plan.status == "EXECUTE"
    assert plan.route == "agentic_mixed"
    assert plan.company_code == "NVDA"
    assert plan.event_as_of == date(2024, 8, 28)
    assert plan.window_sessions == 2
    assert tuple(call.tool_name for call in plan.tool_calls) == (
        "search_documents",
        "inspect_document_artifact",
        "query_market_data",
        "calculate_event_return",
    )
    assert plan.tool_calls[1].depends_on == ("call_01_search_documents",)
    assert plan.tool_calls[3].depends_on == (
        "call_01_search_documents",
        "call_03_query_market_data",
    )
    assert "calculate" not in (plan.search_query or "").casefold()
    assert plan.search_query == (
        "As of 2024-08-28, what share repurchase activity, "
        "authorization amount, and availability for repurchase did "
        "NVDA disclose?"
    )


def test_simple_query_bypasses_agent_and_missing_event_date_clarifies() -> None:
    simple = plan_agent_task(
        AgentPlannerRequest(
            raw_query="What repurchase authorization did Apple disclose?",
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )
    missing_date = plan_agent_task(
        AgentPlannerRequest(
            raw_query="NVIDIA 回购披露后的超额收益是多少？",
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )

    assert simple.status == "DIRECT_RETRIEVAL"
    assert simple.tool_calls == ()
    assert missing_date.status == "CLARIFICATION_REQUIRED"
    assert "EVENT_AS_OF_REQUIRED" in missing_date.reason_codes
    assert missing_date.tool_calls == ()


def test_unsupported_benchmark_and_large_window_fail_closed() -> None:
    benchmark = plan_agent_task(
        AgentPlannerRequest(
            raw_query=(
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus QQQ for two trading days."
            ),
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )
    window = plan_agent_task(
        AgentPlannerRequest(
            raw_query=(
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus SPY for 5 trading days."
            ),
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )

    assert benchmark.status == "CLARIFICATION_REQUIRED"
    assert "UNSUPPORTED_BENCHMARK" in benchmark.reason_codes
    assert window.status == "CLARIFICATION_REQUIRED"
    assert "EVENT_WINDOW_TOO_LARGE" in window.reason_codes


def test_english_word_window_is_parsed_and_multimodal_route_is_deferred() -> None:
    one_day = plan_agent_task(
        AgentPlannerRequest(
            raw_query=(
                "As of 2025-05-02 calculate Apple share repurchase "
                "event return versus SPY for one trading day."
            ),
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )
    multimodal = plan_agent_task(
        AgentPlannerRequest(
            raw_query=(
                "As of 2024-08-28 inspect the filing chart and calculate "
                "NVIDIA excess return versus SPY."
            ),
            reference_date=date(2026, 8, 3),
        ),
        agent_config=_agent_config(),
        retrieval_config=_retrieval_config(),
    )

    assert one_day.status == "EXECUTE"
    assert one_day.window_sessions == 1
    assert (
        one_day.tool_calls[-1].argument_preview["window_sessions"]
        == 1
    )
    assert multimodal.status == "ROUTE_DEFERRED"
    assert multimodal.route == "multimodal"
    assert "MULTIMODAL_AGENT_ROUTE_DEFERRED" in multimodal.reason_codes
    assert multimodal.tool_calls == ()


@pytest.mark.parametrize(
    ("symbol", "publication_date", "expected_excess"),
    [
        ("NVDA", date(2024, 8, 28), -0.0593140041),
        ("AAPL", date(2025, 5, 2), -0.0192645055),
    ],
)
def test_market_snapshot_event_return_is_deterministic(
    symbol: str,
    publication_date: date,
    expected_excess: float,
) -> None:
    config = _agent_config()
    market = query_market_snapshot(
        _market_snapshot(),
        QueryMarketDataToolInput.model_validate(
            {
                "symbol": symbol,
                "benchmark": "SPY",
                "start_date": publication_date - timedelta(days=3),
                "end_date": publication_date + timedelta(days=7),
            }
        ),
        maximum_calendar_span_days=(
            config.market_data.maximum_calendar_span_days
        ),
    )
    result = calculate_event_return(
        market,
        CalculateEventReturnToolInput(
            market_data_call_id="call_03_query_market_data",
            publication_date=publication_date,
            window_sessions=2,
            method="close_to_close_after_publication_v1",
        ),
    )

    assert result.excess_return == expected_excess
    assert result.event_session_date > publication_date
    assert result.end_date >= result.event_session_date


def test_market_snapshot_rejects_unfrozen_event_document() -> None:
    with pytest.raises(AgentContractError):
        validate_supported_event_document(
            _market_snapshot(),
            document_id="document_apple_2025_q1_10q",
            company_code="AAPL",
            published_date=date(2025, 1, 31),
            benchmark="SPY",
        )


def test_agent_event_identity_is_task_sequence_and_payload_bound() -> None:
    event = build_agent_event(
        task_id=f"task_{'1' * 32}",
        trace_id="2" * 64,
        sequence=1,
        event_type="task.created",
        timestamp=datetime(2026, 8, 3, 12, 0, tzinfo=UTC),
        payload={"status": "QUEUED"},
    )

    assert event.event_id == f"evt_{event.fingerprint[:24]}"
    with pytest.raises(ValidationError):
        AgentTaskEvent.model_validate(
            event.model_copy(
                update={"payload": {"status": "PLANNING"}},
            ).model_dump()
        )


def test_search_output_rejects_irrelevant_or_lower_ranked_selection() -> None:
    relevant = _search_evidence(
        evidence_id="E2",
        retrieval_rank=2,
        matched_terms=("repurchase",),
    )
    higher_ranked = _search_evidence(
        evidence_id="E1",
        retrieval_rank=1,
        matched_terms=("authorization",),
    )

    with pytest.raises(ValidationError):
        SearchDocumentsToolOutput(
            retrieval_trace_id="1" * 64,
            route="temporal_rag",
            company_code="NVDA",
            current_document_id="document_nvidia_fy2025_q2_10q",
            current_document_published_date=date(2024, 8, 28),
            context_fingerprint="2" * 64,
            coverage_status="COVERED",
            selected_evidence_id="E2",
            evidence_selection_strategy=(
                "current_document_ranked_lexical_guard_v1"
            ),
            evidence=(higher_ranked, relevant),
            assumptions=("test",),
        )


def _search_evidence(
    *,
    evidence_id: str,
    retrieval_rank: int,
    matched_terms: tuple[str, ...],
) -> SearchToolEvidence:
    return SearchToolEvidence(
        evidence_id=evidence_id,
        retrieval_rank=retrieval_rank,
        retrieval_score=1 / (60 + retrieval_rank),
        document_id="document_nvidia_fy2025_q2_10q",
        title="NVIDIA FY2025 Q2 Form 10-Q",
        published_date=date(2024, 8, 28),
        page_number=20,
        section_path=("Capital Return Program",),
        quote="The filing disclosed a share repurchase authorization.",
        source_spans=(
            ToolSourceSpan(
                block_id="block_document_nvidia_fy2025_q2_10q_p0020_b0021",
                page_index=19,
                page_number=20,
                start_char=0,
                end_char=58,
                bbox=ToolRect(x0=0.1, y0=0.2, x1=0.9, y1=0.4),
            ),
        ),
        matched_event_terms=matched_terms,
    )


def _agent_config():
    return load_single_agent_config(
        _root() / "configs" / "agent" / "single-agent-tools-v1.json"
    )


def _market_snapshot():
    return load_market_data_snapshot(
        _root()
        / "data"
        / "market"
        / "filing-event-market-snapshot-v1.json"
    )


def _retrieval_config():
    return load_controlled_retrieval_config(
        _root()
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
