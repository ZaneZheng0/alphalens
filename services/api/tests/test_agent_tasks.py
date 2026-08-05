# ruff: noqa: RUF001
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Event
from time import sleep
from typing import cast

import pytest
from alphalens_api.agent.persistence import AgentPersistenceStore, Base
from alphalens_api.agent.service import (
    AgentTaskRepository,
    AgentTaskService,
    PostgresAgentTaskRepository,
)
from alphalens_api.agent.tools import (
    CalculateEventReturnToolAdapter,
    InspectDocumentArtifactToolAdapter,
    QueryMarketDataToolAdapter,
)
from alphalens_api.database import (
    create_database_engine,
    create_session_factory,
)
from alphalens_api.main import build_document_service
from alphalens_api.research.fixture import FixtureResearchService
from alphalens_api.research.router import create_research_router
from alphalens_api.settings import Settings
from alphalens_core.agent import (
    AgentToolExecutionError,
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
    load_market_data_snapshot,
    load_single_agent_config,
)
from alphalens_core.answer import (
    AnswerInputPack,
    AnswerPipeline,
    DeterministicOfflineAnswerProvider,
    ResearchAnswerCandidate,
    load_structured_answer_config,
)
from alphalens_core.retrieval import load_controlled_retrieval_config
from fastapi import FastAPI
from fastapi.testclient import TestClient


class _FakeSearchAdapter:
    def __init__(
        self,
        *,
        blocker: Event | None = None,
        release: Event | None = None,
        fail: bool = False,
    ) -> None:
        self.calls = 0
        self.blocker = blocker
        self.release = release
        self.fail = fail

    @property
    def name(self) -> ToolName:
        return "search_documents"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        del context
        self.calls += 1
        if self.blocker is not None:
            self.blocker.set()
        if self.release is not None:
            self.release.wait(timeout=5)
        if self.fail:
            raise AgentToolExecutionError(
                code="fake_search_failed",
                message="deterministic search failure",
            )
        if not isinstance(arguments, SearchDocumentsToolInput):
            raise AssertionError(type(arguments))
        company = arguments.company_codes[0]
        document_id, published_date, page_number, block_id = (
            (
                "document_nvidia_fy2025_q2_10q",
                date(2024, 8, 28),
                20,
                "block_document_nvidia_fy2025_q2_10q_p0020_b0021",
            )
            if company == "NVDA"
            else (
                "document_apple_2025_q2_10q",
                date(2025, 5, 2),
                13,
                "block_document_apple_2025_q2_10q_p0013_b0017",
            )
        )
        return SearchDocumentsToolOutput(
            retrieval_trace_id="1" * 64,
            route="temporal_rag",
            company_code=company,
            current_document_id=document_id,
            current_document_published_date=published_date,
            context_fingerprint="2" * 64,
            coverage_status="COVERED",
            evidence=(
                SearchToolEvidence(
                    evidence_id="E1",
                    retrieval_rank=1,
                    retrieval_score=0.0322580645,
                    document_id=document_id,
                    title=f"{company} filing",
                    published_date=published_date,
                    page_number=page_number,
                    section_path=("Capital Return Program",),
                    quote=(
                        "The filing disclosed share repurchase activity and "
                        "authorization availability."
                    ),
                    source_spans=(
                        ToolSourceSpan(
                            block_id=block_id,
                            page_index=page_number - 1,
                            page_number=page_number,
                            start_char=0,
                            end_char=88,
                            bbox=ToolRect(
                                x0=0.1,
                                y0=0.2,
                                x1=0.9,
                                y1=0.4,
                            ),
                        ),
                    ),
                    matched_event_terms=(
                        "repurchase",
                        "authorization",
                    ),
                ),
            ),
            selected_evidence_id="E1",
            evidence_selection_strategy=(
                "current_document_ranked_lexical_guard_v1"
            ),
            assumptions=("Fake deterministic search output for API tests.",),
        )


@dataclass
class _MutableClock:
    value: datetime

    def __call__(self) -> datetime:
        return self.value

    def advance(self, *, seconds: int) -> None:
        self.value += timedelta(seconds=seconds)


class _CrashAfterCheckpoint:
    def __init__(self, checkpoint_number: int) -> None:
        self.calls = 0
        self._checkpoint_number = checkpoint_number

    def __call__(self, record: object) -> None:
        del record
        self.calls += 1
        if self.calls == self._checkpoint_number:
            raise RuntimeError("simulated worker process death")


def test_agent_task_executes_four_tools_and_exposes_snapshot() -> None:
    fixture = _fixture(execute_inline=True)
    response = fixture.client.post(
        "/api/v1/research/tasks",
        json={
            "query": (
                "截至 2024-08-28，NVIDIA 回购披露后未来两个交易日"
                "相对 SPY 的超额收益是多少？"
            ),
            "filters": {"companyCodes": ["NVDA"]},
            "mode": "user",
        },
    )

    assert response.status_code == 201
    assert response.json()["status"] == "QUEUED"
    task_id = response.json()["taskId"]
    snapshot = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()
    assert snapshot["status"] == "COMPLETED"
    assert snapshot["plan"]["status"] == "EXECUTE"
    assert [call["toolName"] for call in snapshot["toolCalls"]] == [
        "search_documents",
        "inspect_document_artifact",
        "query_market_data",
        "calculate_event_return",
    ]
    assert all(
        call["status"] == "COMPLETED"
        for call in snapshot["toolCalls"]
    )
    assert snapshot["result"]["outcome"] == "TOOLCHAIN_COMPLETED"
    assert snapshot["result"]["documentId"] == (
        "document_nvidia_fy2025_q2_10q"
    )
    assert snapshot["result"]["evidencePageNumber"] == 20
    assert snapshot["toolCalls"][0]["result"]["selected_evidence_id"] == "E1"
    assert snapshot["result"]["excessReturn"] == -0.0593140041
    assert snapshot["result"]["answerGenerationAllowed"] is False
    assert snapshot["capabilityBoundary"] == {
        "singleAgentStateMachineExecuted": True,
        "typedToolRegistryExecuted": True,
        "controlledRetrievalExecuted": True,
        "documentArtifactInspected": True,
            "localMarketSnapshotQueried": True,
            "queryBundleNormalized": False,
            "sqlMarketQueryExecuted": False,
            "taskLineageAvailable": False,
            "failedStepCheckpointReuse": False,
        "deterministicCalculationExecuted": True,
        "runtimeNetworkExecuted": False,
        "arbitraryCodeExecutionEnabled": False,
        "answerProviderExecuted": False,
        "citationValidationCompleted": False,
        "numericValidationCompleted": False,
        "temporalValidationCompleted": False,
        "answerGenerated": False,
        "unvalidatedAnswerDeltaEmitted": False,
        "durableRestartRecovery": False,
        "productionApproved": False,
    }
    assert snapshot["answer"] is None
    assert snapshot["citations"] == []
    assert snapshot["validation"] is None
    assert snapshot["answerRuntime"] is None
    sequences = [event["sequence"] for event in snapshot["events"]]
    assert sequences == list(range(1, len(sequences) + 1))
    assert fixture.search.calls == 1
    fixture.service.close()


def test_sse_replay_and_last_event_id_do_not_repeat_tools() -> None:
    fixture = _fixture(execute_inline=True)
    task_id = _create_nvda_task(fixture.client)
    snapshot = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()
    events = snapshot["events"]

    replay = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}/events"
    )
    assert replay.status_code == 200
    replayed = _sse_events(replay.text)
    assert [event["sequence"] for event in replayed] == [
        event["sequence"] for event in events
    ]

    cursor_event = events[5]
    resumed = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}/events",
        headers={"Last-Event-ID": cursor_event["eventId"]},
    )
    resumed_events = _sse_events(resumed.text)
    assert all(
        event["sequence"] > cursor_event["sequence"]
        for event in resumed_events
    )
    assert fixture.search.calls == 1

    unknown = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}/events",
        headers={"Last-Event-ID": f"evt_{'0' * 24}"},
    )
    assert unknown.status_code == 409
    assert (
        unknown.json()["detail"]["code"]
        == "agent_last_event_id_unknown"
    )
    fixture.service.close()


def test_postgres_task_answer_and_sse_survive_api_service_restart(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "durable-restart.db"
    first = _fixture(
        execute_inline=False,
        answer_enabled=True,
        durable_database_path=database_path,
    )
    task_id = _create_nvda_task(first.client)
    store = first.persistence_store
    assert store is not None
    lease = store.claim_next_job(worker_id="worker-a", lease_seconds=30)
    assert lease is not None

    assert first.service.execute_task(task_id) == "COMPLETED"
    store.complete_job(lease)
    before_restart = first.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()
    first.service.close()

    second = _fixture(
        execute_inline=False,
        answer_enabled=True,
        durable_database_path=database_path,
    )
    after_restart = second.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()
    replay = second.client.get(
        f"/api/v1/research/tasks/{task_id}/events"
    )
    history = second.client.get(
        "/api/v1/research/tasks/history",
        params={"limit": 10},
    )

    assert after_restart == before_restart
    assert after_restart["taskStore"] == "postgresql_job_table_v1"
    assert after_restart["capabilityBoundary"][
        "durableRestartRecovery"
    ] is True
    assert after_restart["job"] == {
        "status": "COMPLETED",
        "attempts": 1,
        "maxAttempts": 3,
        "recoveryCount": 0,
    }
    assert len(after_restart["citations"]) == 6
    assert [event["sequence"] for event in _sse_events(replay.text)] == [
        event["sequence"] for event in after_restart["events"]
    ]
    assert second.search.calls == 0
    assert history.status_code == 200
    assert history.json()["taskStore"] == "postgresql_job_table_v1"
    assert history.json()["tasks"][0]["taskId"] == task_id
    assert history.json()["tasks"][0]["jobStatus"] == "COMPLETED"
    second.service.close()


def test_expired_worker_recovers_after_completed_tool_without_reexecution(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "durable-recovery.db"
    clock = _MutableClock(datetime(2026, 8, 4, 0, 0, tzinfo=UTC))
    crash = _CrashAfterCheckpoint(checkpoint_number=5)
    first = _fixture(
        execute_inline=False,
        answer_enabled=True,
        durable_database_path=database_path,
        checkpoint_observer=crash,
        persistence_clock=clock,
    )
    task_id = _create_nvda_task(first.client)
    first_store = first.persistence_store
    assert first_store is not None
    first_lease = first_store.claim_next_job(
        worker_id="worker-a",
        lease_seconds=30,
    )
    assert first_lease is not None

    with pytest.raises(RuntimeError, match="simulated worker process death"):
        first.service.execute_task(task_id)
    crashed_snapshot = first.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()
    assert crashed_snapshot["toolCalls"][0]["status"] == "COMPLETED"
    assert first.search.calls == 1
    first.service.close()

    clock.advance(seconds=31)
    second = _fixture(
        execute_inline=False,
        answer_enabled=True,
        durable_database_path=database_path,
        persistence_clock=clock,
    )
    second_store = second.persistence_store
    assert second_store is not None
    recovered_lease = second_store.claim_next_job(
        worker_id="worker-b",
        lease_seconds=30,
    )
    assert recovered_lease is not None
    assert recovered_lease.recovered_from_expired_lease is True
    assert recovered_lease.attempt_number == 2

    assert second.service.execute_task(
        task_id,
        recovered=True,
        attempt_number=2,
    ) == "COMPLETED"
    second_store.complete_job(recovered_lease)
    recovered = second.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()

    assert second.search.calls == 0
    assert recovered["status"] == "COMPLETED"
    assert recovered["toolCalls"][0]["retryCount"] == 0
    assert [event["type"] for event in recovered["events"]].count(
        "tool.completed"
    ) == 4
    assert "task.recovered" in [
        event["type"] for event in recovered["events"]
    ]
    assert recovered["job"] == {
        "status": "COMPLETED",
        "attempts": 2,
        "maxAttempts": 3,
        "recoveryCount": 1,
    }
    second.service.close()


def test_agent_clarification_and_direct_retrieval_execute_no_tools() -> None:
    fixture = _fixture(execute_inline=True)
    cases = (
        (
            "NVIDIA 回购披露后的超额收益是多少？",
            "CLARIFICATION_REQUIRED",
        ),
        (
            "What repurchase authorization did Apple disclose?",
            "DIRECT_RETRIEVAL_REQUIRED",
        ),
        (
            "Should I buy NVIDIA after its 2024-08-28 repurchase disclosure?",
            "REFUSED",
        ),
        (
            "As of 2024-08-28 inspect the filing chart and calculate "
            "NVIDIA excess return versus SPY.",
            "ROUTE_DEFERRED",
        ),
    )
    for query, expected in cases:
        response = fixture.client.post(
            "/api/v1/research/tasks",
            json={"query": query, "mode": "user"},
        )
        task_id = response.json()["taskId"]
        snapshot = fixture.client.get(
            f"/api/v1/research/tasks/{task_id}"
        ).json()
        assert snapshot["status"] == "PARTIAL"
        assert snapshot["result"]["outcome"] == expected
        assert snapshot["toolCalls"] == []
    assert fixture.search.calls == 0
    fixture.service.close()


def test_agent_tool_timeout_fails_closed() -> None:
    release = Event()
    fixture = _fixture(
        execute_inline=False,
        release=release,
        search_timeout_seconds=1,
    )
    task_id = _create_nvda_task(fixture.client)
    snapshot = _wait_for_terminal(fixture.client, task_id)
    release.set()

    assert snapshot["status"] == "FAILED"
    assert snapshot["error"]["code"] == "agent_tool_timeout"
    assert snapshot["toolCalls"][0]["status"] == "TIMED_OUT"
    assert [event["type"] for event in snapshot["events"]][-2:] == [
        "tool.failed",
        "task.failed",
    ]
    fixture.service.close()


def test_agent_failure_emits_tool_failed_and_task_failed() -> None:
    fixture = _fixture(execute_inline=True, fail=True)
    task_id = _create_nvda_task(fixture.client)
    snapshot = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()

    assert snapshot["status"] == "FAILED"
    assert snapshot["error"]["code"] == "fake_search_failed"
    assert snapshot["toolCalls"][0]["status"] == "FAILED"
    assert [event["type"] for event in snapshot["events"]][-2:] == [
        "tool.failed",
        "task.failed",
    ]
    assert fixture.search.calls == 1
    fixture.service.close()


def test_agent_cancel_preserves_completed_boundary_and_stops_next_tool() -> None:
    started = Event()
    release = Event()
    fixture = _fixture(
        execute_inline=False,
        blocker=started,
        release=release,
    )
    task_id = _create_nvda_task(fixture.client)
    assert started.wait(timeout=3)

    cancel = fixture.client.post(
        f"/api/v1/research/tasks/{task_id}/cancel"
    )
    assert cancel.status_code == 200
    assert cancel.json()["cancellationRequested"] is True
    release.set()

    snapshot = _wait_for_terminal(fixture.client, task_id)
    assert snapshot["status"] == "CANCELLED"
    assert fixture.search.calls == 1
    assert snapshot["toolCalls"][0]["status"] == "COMPLETED"
    assert snapshot["toolCalls"][1]["status"] == "PENDING"
    assert snapshot["events"][-1]["type"] == "task.cancelled"

    fixture.client.get(
        f"/api/v1/research/tasks/{task_id}/events",
        params={"after_sequence": 0},
    )
    assert fixture.search.calls == 1
    fixture.service.close()


def test_agent_company_filter_is_single_and_allowlisted() -> None:
    fixture = _fixture(execute_inline=True)
    multiple = fixture.client.post(
        "/api/v1/research/tasks",
        json={
            "query": "As of 2024-08-28 calculate event return.",
            "filters": {"companyCodes": ["AAPL", "NVDA"]},
            "mode": "user",
        },
    )
    unsupported = fixture.client.post(
        "/api/v1/research/tasks",
        json={
            "query": "As of 2024-08-28 calculate event return.",
            "filters": {"companyCodes": ["MSFT"]},
            "mode": "user",
        },
    )

    assert multiple.status_code == 422
    assert (
        multiple.json()["detail"]["code"]
        == "agent_single_company_required"
    )
    assert unsupported.status_code == 422
    assert (
        unsupported.json()["detail"]["code"]
        == "agent_company_not_supported"
    )
    fixture.service.close()


def test_explicit_idempotency_key_reuses_only_the_same_request(
    tmp_path: Path,
) -> None:
    fixture = _fixture(
        execute_inline=False,
        durable_database_path=tmp_path / "idempotency.db",
    )
    payload = {
        "query": (
            "As of 2024-08-28 calculate NVIDIA share repurchase "
            "event return versus SPY for two trading days."
        ),
        "filters": {"companyCodes": ["NVDA"]},
        "mode": "user",
    }
    headers = {"Idempotency-Key": "technical review-demo-0001"}

    first = fixture.client.post(
        "/api/v1/research/tasks",
        json=payload,
        headers=headers,
    )
    second = fixture.client.post(
        "/api/v1/research/tasks",
        json=payload,
        headers=headers,
    )
    conflict = fixture.client.post(
        "/api/v1/research/tasks",
        json={**payload, "query": f"{payload['query']} changed"},
        headers=headers,
    )
    invalid = fixture.client.post(
        "/api/v1/research/tasks",
        json=payload,
        headers={"Idempotency-Key": "bad key"},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["taskId"] == second.json()["taskId"]
    assert first.json()["idempotencyReused"] is False
    assert second.json()["idempotencyReused"] is True
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == (
        "agent_idempotency_payload_conflict"
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == (
        "agent_idempotency_key_invalid"
    )
    history = fixture.client.get("/api/v1/research/tasks/history").json()
    assert history["returned"] == 1
    fixture.service.close()


def test_m15_answer_is_validated_and_emitted_atomically() -> None:
    fixture = _fixture(execute_inline=True, answer_enabled=True)
    task_id = _create_nvda_task(fixture.client)
    snapshot = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()

    assert snapshot["status"] == "COMPLETED"
    assert snapshot["result"]["outcome"] == "ANSWER_COMPLETED"
    assert snapshot["result"]["answerGenerationAllowed"] is True
    assert snapshot["answer"]["status"] == "ANSWERABLE"
    assert snapshot["answer"]["coreConclusion"].endswith("-5.93%。")
    assert len(snapshot["answer"]["claims"]) == 6
    assert len(snapshot["citations"]) == 6
    assert snapshot["validation"]["status"] == "PASS"
    assert snapshot["answerRuntime"]["modelCalled"] is False
    assert (
        snapshot["answerRuntime"]["unvalidatedAnswerDeltaEmitted"]
        is False
    )
    event_types = [event["type"] for event in snapshot["events"]]
    assert "generation.started" in event_types
    assert "validation.completed" in event_types
    assert event_types.count("citation.resolved") == 6
    assert event_types[-1] == "answer.completed"
    assert "answer.delta" not in event_types
    assert fixture.answer_provider is not None
    assert fixture.answer_provider.calls == 1

    fixture.client.get(f"/api/v1/research/tasks/{task_id}")
    fixture.client.get(
        f"/api/v1/research/tasks/{task_id}/events",
        params={"after_sequence": 0},
    )
    assert fixture.search.calls == 1
    assert fixture.answer_provider.calls == 1
    fixture.service.close()


def test_m15_validation_failure_exposes_no_answer_or_citation() -> None:
    fixture = _fixture(
        execute_inline=True,
        answer_enabled=True,
        tamper_answer=True,
    )
    task_id = _create_nvda_task(fixture.client)
    snapshot = fixture.client.get(
        f"/api/v1/research/tasks/{task_id}"
    ).json()

    assert snapshot["status"] == "PARTIAL"
    assert snapshot["result"]["outcome"] == "ANSWER_VALIDATION_FAILED"
    assert snapshot["answer"] is None
    assert snapshot["citations"] == []
    assert snapshot["validation"]["status"] == "FAIL"
    assert "claim_percentages_supported" in (
        snapshot["validation"]["failedCodes"]
    )
    event_types = [event["type"] for event in snapshot["events"]]
    assert event_types[-2:] == ["validation.completed", "task.completed"]
    assert "citation.resolved" not in event_types
    assert "answer.completed" not in event_types
    fixture.service.close()


class _CountingAnswerProvider:
    def __init__(self, *, tamper: bool = False) -> None:
        self.calls = 0
        self._tamper = tamper
        self._delegate = DeterministicOfflineAnswerProvider()

    @property
    def provider_id(self) -> str:
        return self._delegate.provider_id

    def generate(self, value: AnswerInputPack) -> ResearchAnswerCandidate:
        self.calls += 1
        candidate = self._delegate.generate(value)
        if not self._tamper:
            return candidate
        wrong_text = (
            "NVDA 在公告后 2 个交易日窗口内相对 SPY 的超额收益为 -1.00%。"
        )
        claims = tuple(
            claim.model_copy(update={"text": wrong_text})
            if claim.section == "core_conclusion"
            else claim
            for claim in candidate.claims
        )
        return candidate.model_copy(
            update={"core_conclusion": wrong_text, "claims": claims}
        )


class _Fixture:
    def __init__(
        self,
        *,
        client: TestClient,
        service: AgentTaskService,
        search: _FakeSearchAdapter,
        answer_provider: _CountingAnswerProvider | None,
        repository: AgentTaskRepository,
        persistence_store: AgentPersistenceStore | None,
    ) -> None:
        self.client = client
        self.service = service
        self.search = search
        self.answer_provider = answer_provider
        self.repository = repository
        self.persistence_store = persistence_store


def _fixture(
    *,
    execute_inline: bool,
    blocker: Event | None = None,
    release: Event | None = None,
    fail: bool = False,
    search_timeout_seconds: int | None = None,
    answer_enabled: bool = False,
    tamper_answer: bool = False,
    durable_database_path: Path | None = None,
    checkpoint_observer: Callable[[object], None] | None = None,
    persistence_clock: Callable[[], datetime] | None = None,
) -> _Fixture:
    root = _root()
    config = load_single_agent_config(
        root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    if search_timeout_seconds is not None:
        policies = list(config.tools)
        policies[0] = policies[0].model_copy(
            update={"timeout_seconds": search_timeout_seconds}
        )
        config = config.model_copy(update={"tools": tuple(policies)})
    market = load_market_data_snapshot(
        root
        / "data"
        / "market"
        / "filing-event-market-snapshot-v1.json"
    )
    search = _FakeSearchAdapter(
        blocker=blocker,
        release=release,
        fail=fail,
    )
    registry = TypedToolRegistry(
        config=config,
        adapters=(
            search,
            InspectDocumentArtifactToolAdapter(),
            QueryMarketDataToolAdapter(
                snapshot=market,
                maximum_calendar_span_days=(
                    config.market_data.maximum_calendar_span_days
                ),
            ),
            CalculateEventReturnToolAdapter(),
        ),
    )
    answer_provider = (
        _CountingAnswerProvider(tamper=tamper_answer)
        if answer_enabled
        else None
    )
    answer_pipeline = (
        AnswerPipeline(
            config=load_structured_answer_config(
                root
                / "configs"
                / "answer"
                / "structured-answer-validation-v1.json"
            ),
            provider=answer_provider,
        )
        if answer_provider is not None
        else None
    )
    repository: AgentTaskRepository
    persistence_store: AgentPersistenceStore | None = None
    if durable_database_path is None:
        from alphalens_api.agent.service import InMemoryAgentTaskRepository

        repository = InMemoryAgentTaskRepository()
    else:
        engine = create_database_engine(
            f"sqlite+pysqlite:///{durable_database_path}"
        )
        Base.metadata.create_all(engine)
        persistence_store = AgentPersistenceStore(
            create_session_factory(engine),
            clock=persistence_clock,
        )
        repository = PostgresAgentTaskRepository(
            persistence_store,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            checkpoint_observer=checkpoint_observer,
        )
    service = AgentTaskService(
        config=config,
        retrieval_config=load_controlled_retrieval_config(
            root
            / "configs"
            / "retrieval"
            / "controlled-online-retrieval-v1.json"
        ),
        tool_registry=registry,
        clock=lambda: datetime(2026, 8, 3, 12, 0, tzinfo=UTC),
        id_factory=_id_factory(),
        execute_inline=execute_inline,
        external_execution=(durable_database_path is not None),
        answer_pipeline=answer_pipeline,
        repository=repository,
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
    return _Fixture(
        client=TestClient(app),
        service=service,
        search=search,
        answer_provider=answer_provider,
        repository=repository,
        persistence_store=persistence_store,
    )


def _id_factory():
    counter = 0

    def value() -> str:
        nonlocal counter
        counter += 1
        return f"{counter:032x}"

    return value


def _create_nvda_task(client: TestClient) -> str:
    response = client.post(
        "/api/v1/research/tasks",
        json={
            "query": (
                "As of 2024-08-28 calculate NVIDIA share repurchase "
                "event return versus SPY for two trading days."
            ),
            "filters": {"companyCodes": ["NVDA"]},
            "mode": "user",
        },
    )
    assert response.status_code == 201
    return cast(str, response.json()["taskId"])


def _sse_events(body: str) -> list[dict[str, object]]:
    return [
        cast(dict[str, object], json.loads(line.removeprefix("data: ")))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


def _wait_for_terminal(
    client: TestClient,
    task_id: str,
) -> dict[str, object]:
    for _ in range(100):
        snapshot = cast(
            dict[str, object],
            client.get(f"/api/v1/research/tasks/{task_id}").json(),
        )
        if snapshot["status"] in {
            "COMPLETED",
            "PARTIAL",
            "FAILED",
            "CANCELLED",
        }:
            return snapshot
        sleep(0.02)
    raise AssertionError("Agent task did not reach a terminal state")


def _root() -> Path:
    return Path(__file__).resolve().parents[3]
