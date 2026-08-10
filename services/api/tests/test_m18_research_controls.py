"""M18 structured controls, chart result, rerun, and failed-step retry tests."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import cast

import pytest
from alphalens_api.agent.service import AgentTaskService, InMemoryAgentTaskRepository
from alphalens_api.agent.tools import (
    CalculateEventReturnToolAdapter,
    InspectDocumentArtifactToolAdapter,
)
from alphalens_api.main import build_document_service
from alphalens_api.market import MarketQueryAudit
from alphalens_api.research.fixture import FixtureResearchService
from alphalens_api.research.router import create_research_router
from alphalens_api.settings import Settings
from alphalens_core.agent import (
    AgentToolExecutionError,
    MarketDataObservation,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
    SearchDocumentsToolInput,
    SearchDocumentsToolOutput,
    SearchToolEvidence,
    ToolExecutionContext,
    ToolInput,
    ToolName,
    ToolOutput,
    ToolRect,
    ToolSourceSpan,
    TypedToolRegistry,
    load_research_controls_config,
    load_single_agent_config,
)
from alphalens_core.answer import (
    AnswerPipeline,
    DeterministicOfflineAnswerProvider,
    load_structured_answer_config,
)
from alphalens_core.market import MarketSqlSeed, load_market_sql_seed
from alphalens_core.retrieval import load_controlled_retrieval_config
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _M18SearchAdapter:
    def __init__(self) -> None:
        self.calls = 0

    @property
    def name(self) -> ToolName:
        return "search_documents"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        self.calls += 1
        if not isinstance(arguments, SearchDocumentsToolInput):
            raise AssertionError(type(arguments))
        company = arguments.company_codes[0]
        document_id, published_date, page_number, block_id = (
            (
                "document_apple_2025_q2_10q",
                date(2025, 5, 2),
                25,
                "block_document_apple_2025_q2_10q_p0025_b0018",
            )
            if company == "AAPL"
            else (
                "document_nvidia_fy2025_q2_10q",
                date(2024, 8, 28),
                20,
                "block_document_nvidia_fy2025_q2_10q_p0020_b0008",
            )
        )
        if (
            context.published_from is not None
            and published_date < context.published_from
        ) or (
            context.published_to is not None
            and published_date > context.published_to
        ):
            raise AgentToolExecutionError(
                code="agent_search_filtered_out",
                message="structured publish-date filter removed the event Filing",
            )
        return SearchDocumentsToolOutput(
            retrieval_trace_id="1" * 64,
            route="temporal_rag",
            company_code=company,
            current_document_id=document_id,
            current_document_published_date=published_date,
            context_fingerprint="2" * 64,
            coverage_status="COVERED",
            selected_evidence_id="E1",
            evidence_selection_strategy="current_document_ranked_lexical_guard_v1",
            evidence=(
                SearchToolEvidence(
                    evidence_id="E1",
                    retrieval_rank=1,
                    retrieval_score=0.5,
                    document_id=document_id,
                    title=f"{company} Filing",
                    published_date=published_date,
                    page_number=page_number,
                    section_path=("Capital Return Program",),
                    quote=(
                        "The Filing disclosed share repurchase activity, "
                        "authorization availability, and the capital return program."
                    ),
                    source_spans=(
                        ToolSourceSpan(
                            block_id=block_id,
                            page_index=page_number - 1,
                            page_number=page_number,
                            start_char=0,
                            end_char=112,
                            bbox=ToolRect(x0=0.1, y0=0.2, x1=0.9, y1=0.4),
                        ),
                    ),
                    matched_event_terms=(
                        "repurchase",
                        "authorization",
                        "capital return",
                    ),
                ),
            ),
            assumptions=("Structured filters were applied before retrieval.",),
        )


class _M18SqlMarketAdapter:
    def __init__(self, seed: MarketSqlSeed, *, fail_first: bool = False) -> None:
        self._seed = seed
        self._fail_first = fail_first
        self.calls = 0
        self._audits: dict[tuple[str, str], MarketQueryAudit] = {}

    @property
    def name(self) -> ToolName:
        return "query_market_data"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        self.calls += 1
        if self._fail_first and self.calls == 1:
            raise AgentToolExecutionError(
                code="agent_market_sql_timeout",
                message="deterministic SQL timeout probe",
            )
        if not isinstance(arguments, QueryMarketDataToolInput):
            raise AssertionError(type(arguments))
        if context.task_id is None or context.call_id is None:
            raise AssertionError("durable SQL context is missing")
        values = {
            (item.symbol, item.session_date): item.adjusted_close
            for item in self._seed.prices
        }
        dates = tuple(
            sorted(
                session_date
                for symbol, session_date in values
                if symbol == arguments.symbol
                and (arguments.benchmark, session_date) in values
                and arguments.start_date <= session_date <= arguments.end_date
            )
        )
        output = QueryMarketDataToolOutput(
            dataset_id=self._seed.dataset_id,
            dataset_version=self._seed.dataset_version,
            dataset_fingerprint=self._seed.fingerprint,
            source_name="PostgreSQL · aligned_adjusted_close_window_v1",
            symbol=arguments.symbol,
            benchmark=arguments.benchmark,
            requested_start_date=arguments.start_date,
            requested_end_date=arguments.end_date,
            observations=tuple(
                MarketDataObservation(
                    date=session_date,
                    symbol_adjusted_close=values[
                        (arguments.symbol, session_date)
                    ],
                    benchmark_adjusted_close=values[
                        (arguments.benchmark, session_date)
                    ],
                )
                for session_date in dates
            ),
            runtime_network_access=False,
        )
        now = datetime(2026, 8, 5, 12, 0, tzinfo=UTC)
        self._audits[(context.task_id, context.call_id)] = MarketQueryAudit(
            audit_id=f"mqa_{context.task_id[-8:]}_{self.calls}",
            task_id=context.task_id,
            call_id=context.call_id,
            retry_count=context.retry_count,
            query_template_id="aligned_adjusted_close_window_v1",
            parameter_fingerprint="3" * 64,
            reader_role="alphalens_market_reader",
            transaction_read_only=True,
            statement_timeout_milliseconds=1500,
            row_limit=64,
            rows_returned=len(output.observations),
            started_at=now,
            completed_at=now,
            duration_milliseconds=1.25,
            status="COMPLETED",
            error_code=None,
        )
        return output

    def latest_audit(
        self,
        *,
        task_id: str,
        call_id: str,
    ) -> MarketQueryAudit | None:
        return self._audits.get((task_id, call_id))


def test_structured_filters_produce_sql_chart_ready_snapshot() -> None:
    client, search, market = _client()
    created = client.post(
        "/api/v1/research/tasks",
        json={
            "query": (
                "截至 2025-05-02，Apple 回购披露后二十个交易日"  # noqa: RUF001
                "相对 SPY 的超额收益是多少？"  # noqa: RUF001
            ),
            "filters": {
                "companyCodes": ["AAPL"],
                "dateFrom": "2025-04-01",
                "dateTo": "2025-05-31",
                "asOf": "2025-05-02",
                "eventTypes": ["share_repurchase"],
                "documentTypes": ["10-Q"],
                "benchmark": "SPY",
                "windowSessions": 20,
            },
            "mode": "user",
        },
    )
    assert created.status_code == 201
    snapshot = client.get(
        f"/api/v1/research/tasks/{created.json()['taskId']}"
    ).json()

    assert snapshot["status"] == "COMPLETED"
    assert snapshot["operation"] == "CREATE"
    assert snapshot["submittedFilters"] == {
        "companyCodes": ["AAPL"],
        "dateFrom": "2025-04-01",
        "dateTo": "2025-05-31",
        "asOf": "2025-05-02",
        "eventTypes": ["share_repurchase"],
        "documentTypes": ["10-Q"],
        "benchmark": "SPY",
        "windowSessions": 20,
    }
    assert snapshot["queryBundle"]["companyCode"] == "AAPL"
    assert snapshot["queryBundle"]["dateFrom"] == "2025-04-01"
    assert snapshot["queryBundle"]["documentTypes"] == ["10-Q"]
    assert snapshot["queryBundle"]["windowSessions"] == 20
    assert snapshot["queryBundle"]["metadataFilter"]["publishedFrom"] == (
        "2025-04-01"
    )
    assert snapshot["result"]["windowSessions"] == 20
    assert snapshot["result"]["endDate"] == "2025-06-02"
    assert snapshot["result"]["excessReturn"] == -0.0622732523
    assert len(snapshot["result"]["marketSeries"]) == 21
    assert snapshot["result"]["marketQuery"]["readerRole"] == (
        "alphalens_market_reader"
    )
    assert snapshot["result"]["marketQuery"]["transactionReadOnly"] is True
    assert snapshot["capabilityBoundary"]["queryBundleNormalized"] is True
    assert snapshot["capabilityBoundary"]["sqlMarketQueryExecuted"] is True
    assert snapshot["answerRuntime"]["configVersion"] == (
        "structured-answer-validation-v2"
    )
    assert search.calls == 1
    assert market.calls == 1


def test_publish_date_filter_is_applied_before_retrieval() -> None:
    client, _, _ = _client()
    created = client.post(
        "/api/v1/research/tasks",
        json={
            "query": (
                "截至 2025-05-02，Apple 回购披露后五个交易日"  # noqa: RUF001
                "相对 SPY 的超额收益是多少？"  # noqa: RUF001
            ),
            "filters": {
                "companyCodes": ["AAPL"],
                "dateFrom": "2025-05-03",
                "dateTo": "2025-05-31",
                "asOf": "2025-05-03",
                "eventTypes": ["share_repurchase"],
                "documentTypes": ["10-Q"],
                "benchmark": "SPY",
                "windowSessions": 5,
            },
            "mode": "user",
        },
    )
    assert created.status_code == 201
    snapshot = client.get(
        f"/api/v1/research/tasks/{created.json()['taskId']}"
    ).json()
    assert snapshot["status"] == "FAILED"
    assert snapshot["error"]["code"] == "agent_search_filtered_out"
    assert snapshot["error"]["traceId"] == snapshot["traceId"]


@pytest.mark.parametrize(
    ("window_sessions", "expected_excess", "expected_end_date"),
    [
        (5, -0.0289418507, "2025-05-09"),
        (10, -0.0182865028, "2025-05-16"),
        (17, -0.0597278515, "2025-05-28"),
        (20, -0.0622732523, "2025-06-02"),
    ],
)
def test_preset_and_custom_windows_match_chart_terminal_point(
    window_sessions: int,
    expected_excess: float,
    expected_end_date: str,
) -> None:
    client, _, _ = _client()
    created = client.post(
        "/api/v1/research/tasks",
        json={
            "query": (
                "As of 2025-05-02 calculate Apple share repurchase event "
                f"return versus SPY for {window_sessions} trading days."
            ),
            "filters": {
                "companyCodes": ["AAPL"],
                "asOf": "2025-05-02",
                "eventTypes": ["share_repurchase"],
                "documentTypes": ["10-Q"],
                "benchmark": "SPY",
                "windowSessions": window_sessions,
            },
            "mode": "user",
        },
    ).json()
    snapshot = client.get(created["snapshotUrl"]).json()
    result = snapshot["result"]

    assert snapshot["status"] == "COMPLETED"
    assert result["windowSessions"] == window_sessions
    assert result["endDate"] == expected_end_date
    assert result["excessReturn"] == expected_excess
    assert len(result["marketSeries"]) == 21
    terminal = result["marketSeries"][window_sessions]
    assert terminal["date"] == expected_end_date
    assert terminal["excessReturn"] == expected_excess
    assert terminal["phase"] == "EVENT_WINDOW"
    assert all(
        point["phase"] == "POST_WINDOW"
        for point in result["marketSeries"][window_sessions + 1 :]
    )


def test_rerun_and_failed_step_retry_create_distinct_lineage() -> None:
    client, search, market = _client(fail_market_first=True)
    payload = {
        "query": (
            "截至 2024-08-28，NVIDIA 回购披露后五个交易日"  # noqa: RUF001
            "相对 SPY 的超额收益是多少？"  # noqa: RUF001
        ),
        "filters": {
            "companyCodes": ["NVDA"],
            "asOf": "2024-08-28",
            "eventTypes": ["share_repurchase"],
            "documentTypes": ["10-Q"],
            "benchmark": "SPY",
            "windowSessions": 5,
        },
        "mode": "user",
    }
    failed = client.post("/api/v1/research/tasks", json=payload).json()
    failed_snapshot = client.get(failed["snapshotUrl"]).json()
    assert failed_snapshot["status"] == "FAILED"
    assert failed_snapshot["toolCalls"][2]["status"] == "FAILED"

    retried = client.post(
        f"/api/v1/research/tasks/{failed['taskId']}/retry-failed-step"
    )
    assert retried.status_code == 201
    retried_snapshot = client.get(retried.json()["snapshotUrl"]).json()
    assert retried_snapshot["status"] == "COMPLETED"
    assert retried_snapshot["operation"] == "RETRY_FAILED_STEP"
    assert retried_snapshot["parentTaskId"] == failed["taskId"]
    assert retried_snapshot["rootTaskId"] == failed["taskId"]
    assert retried_snapshot["retryFromCallId"] == (
        "call_03_query_market_data"
    )
    assert [
        event["type"]
        for event in retried_snapshot["events"]
    ].count("tool.reused") == 2
    assert search.calls == 1
    assert market.calls == 2

    rerun = client.post(
        f"/api/v1/research/tasks/{retried.json()['taskId']}/rerun"
    )
    assert rerun.status_code == 201
    rerun_snapshot = client.get(rerun.json()["snapshotUrl"]).json()
    assert rerun_snapshot["operation"] == "RERUN"
    assert rerun_snapshot["parentTaskId"] == retried.json()["taskId"]
    assert rerun_snapshot["rootTaskId"] == failed["taskId"]
    assert not any(
        event["type"] == "tool.reused"
        for event in rerun_snapshot["events"]
    )

    history = client.get("/api/v1/research/tasks/history?limit=10").json()
    assert [item["operation"] for item in history["tasks"][:3]] == [
        "RERUN",
        "RETRY_FAILED_STEP",
        "CREATE",
    ]
    assert history["tasks"][0]["submittedFilters"] == {
        **payload["filters"],
        "dateFrom": None,
        "dateTo": None,
    }


def _client(
    *,
    fail_market_first: bool = False,
) -> tuple[TestClient, _M18SearchAdapter, _M18SqlMarketAdapter]:
    root = Path(__file__).resolve().parents[3]
    agent_config = load_single_agent_config(
        root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    controls = load_research_controls_config(
        root / "configs" / "agent" / "research-controls-sql-market-v1.json"
    )
    seed = load_market_sql_seed(
        root / "data" / "market" / "market-daily-sql-foundation-v1.json"
    )
    search = _M18SearchAdapter()
    market = _M18SqlMarketAdapter(seed, fail_first=fail_market_first)
    registry = TypedToolRegistry(
        config=agent_config,
        adapters=(
            search,
            InspectDocumentArtifactToolAdapter(),
            market,
            CalculateEventReturnToolAdapter(),
        ),
    )
    counter = 0

    def identifier() -> str:
        nonlocal counter
        counter += 1
        return f"{counter:032x}"

    service = AgentTaskService(
        config=agent_config,
        retrieval_config=load_controlled_retrieval_config(
            root
            / "configs"
            / "retrieval"
            / "controlled-online-retrieval-v1.json"
        ),
        tool_registry=registry,
        repository=InMemoryAgentTaskRepository(),
        clock=lambda: datetime(2026, 8, 5, 12, 0, tzinfo=UTC),
        id_factory=identifier,
        execute_inline=True,
        answer_pipeline=AnswerPipeline(
            config=load_structured_answer_config(
                root
                / "configs"
                / "answer"
                / "structured-answer-validation-v2.json"
            ),
            provider=DeterministicOfflineAnswerProvider(),
        ),
        research_controls=controls,
        market_query_audits=market,
    )
    settings = Settings(
        manifest_directory=root / "data" / "manifests",
        object_store_backend="local",
        local_object_store_root=root / "data" / "raw",
    )
    app = FastAPI()
    app.include_router(
        create_research_router(
            FixtureResearchService(build_document_service(settings)),
            service,
        ),
        prefix="/api/v1",
    )
    return TestClient(app), search, market


def _as_dict(value: object) -> dict[str, object]:
    return cast(dict[str, object], value)
