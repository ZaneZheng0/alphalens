# ruff: noqa: RUF001
"""Process-local M14 Agent task runner and replayable event repository."""

import hashlib
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import RLock
from time import perf_counter
from typing import Literal, cast
from uuid import uuid4

from alphalens_core.agent import (
    AgentEventType,
    AgentPlan,
    AgentPlannerRequest,
    AgentTaskEvent,
    AgentTaskStatus,
    AgentToolCallSnapshot,
    AgentToolExecutionError,
    AgentToolTimeoutError,
    CalculateEventReturnToolInput,
    CalculateEventReturnToolOutput,
    InspectDocumentArtifactToolInput,
    InspectDocumentArtifactToolOutput,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
    SearchDocumentsToolInput,
    SearchDocumentsToolOutput,
    SingleAgentConfig,
    ToolExecutionContext,
    ToolName,
    ToolOutput,
    TypedToolRegistry,
    build_agent_event,
    plan_agent_task,
)
from alphalens_core.answer import (
    AnswerContractError,
    AnswerPipeline,
    AnswerPipelineResult,
    AnswerProviderExecutionError,
    build_agent_answer_input,
)
from alphalens_core.retrieval import ControlledRetrievalConfig
from pydantic import JsonValue

from alphalens_api.agent.schemas import (
    AgentCancelResponse,
    AgentCapabilityBoundaryDetail,
    AgentPlanDetail,
    AgentTaskCreatedResponse,
    AgentTaskCreateRequest,
    AgentTaskErrorDetail,
    AgentTaskEventDetail,
    AgentTaskResultDetail,
    AgentTaskSnapshot,
    AgentToolCallDetail,
    AnswerRuntimeDetail,
    AnswerValidationReportDetail,
    ResearchAnswerDetail,
    ResolvedAnswerCitationDetail,
)

_TERMINAL_STATUSES: frozenset[AgentTaskStatus] = frozenset(
    {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
)
_StoppedOutcome = Literal[
    "CLARIFICATION_REQUIRED",
    "REFUSED",
    "DIRECT_RETRIEVAL_REQUIRED",
    "ROUTE_DEFERRED",
]


class AgentTaskApiError(RuntimeError):
    """Stable API-facing Agent task failure."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        status_code: int,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.status_code = status_code


@dataclass
class _AgentTaskRecord:
    task_id: str
    trace_id: str
    request: AgentTaskCreateRequest
    created_at: datetime
    status: AgentTaskStatus = "QUEUED"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    plan: AgentPlan | None = None
    tool_calls: list[AgentToolCallSnapshot] = field(
        default_factory=lambda: list[AgentToolCallSnapshot]()
    )
    events: list[AgentTaskEvent] = field(
        default_factory=lambda: list[AgentTaskEvent]()
    )
    result: AgentTaskResultDetail | None = None
    answer_result: AnswerPipelineResult | None = None
    error: AgentTaskErrorDetail | None = None
    cancellation_requested: bool = False
    lock: RLock = field(default_factory=RLock)


class InMemoryAgentTaskRepository:
    """Thread-safe process-lifetime task ownership."""

    def __init__(self) -> None:
        self._records: dict[str, _AgentTaskRecord] = {}
        self._lock = RLock()

    def add(self, record: _AgentTaskRecord) -> None:
        with self._lock:
            if record.task_id in self._records:
                raise AgentTaskApiError(
                    code="agent_task_id_collision",
                    public_message="Agent Task ID 发生冲突。",
                    status_code=500,
                )
            self._records[record.task_id] = record

    def get(self, task_id: str) -> _AgentTaskRecord:
        with self._lock:
            record = self._records.get(task_id)
        if record is None:
            raise AgentTaskApiError(
                code="agent_task_not_found",
                public_message="不存在该 Agent 研究任务。",
                status_code=404,
            )
        return record


class AgentTaskService:
    """Create, execute, cancel, snapshot, and replay one bounded Agent task."""

    def __init__(
        self,
        *,
        config: SingleAgentConfig,
        retrieval_config: ControlledRetrievalConfig,
        tool_registry: TypedToolRegistry,
        repository: InMemoryAgentTaskRepository | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
        execute_inline: bool = False,
        maximum_concurrent_tasks: int = 2,
        answer_pipeline: AnswerPipeline | None = None,
    ) -> None:
        if (
            config.upstream.controlled_retrieval_config_version
            != retrieval_config.config_version
            or config.upstream.controlled_retrieval_config_fingerprint
            != retrieval_config.fingerprint
        ):
            raise ValueError(
                "M14 Agent Config does not match the frozen retrieval Config"
            )
        self._config = config
        self._retrieval_config = retrieval_config
        self._tool_registry = tool_registry
        self._repository = repository or InMemoryAgentTaskRepository()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: uuid4().hex)
        self._execute_inline = execute_inline
        if (
            answer_pipeline is not None
            and answer_pipeline.config.upstream.agent_config_version
            != config.config_version
        ):
            raise ValueError("M15 Answer Config does not match M14 Agent version")
        if (
            answer_pipeline is not None
            and answer_pipeline.config.upstream.agent_config_fingerprint
            != config.fingerprint
        ):
            raise ValueError(
                "M15 Answer Config does not match M14 Agent fingerprint"
            )
        self._answer_pipeline = answer_pipeline
        self._executor = ThreadPoolExecutor(
            max_workers=maximum_concurrent_tasks,
            thread_name_prefix="alphalens-agent",
        )

    @property
    def config(self) -> SingleAgentConfig:
        return self._config

    def create_task(
        self,
        request: AgentTaskCreateRequest,
    ) -> AgentTaskCreatedResponse:
        """Create a task exactly once and schedule the state machine."""

        self._explicit_company(request)
        task_id = f"task_{self._id_factory()}"
        if len(task_id) != 37:
            raise AgentTaskApiError(
                code="agent_task_id_invalid",
                public_message="Agent Task ID 生成失败。",
                status_code=500,
            )
        created_at = self._utc_now()
        trace_id = _trace_id(
            task_id=task_id,
            query=request.query,
            config_fingerprint=self._config.fingerprint,
        )
        record = _AgentTaskRecord(
            task_id=task_id,
            trace_id=trace_id,
            request=request,
            created_at=created_at,
        )
        with record.lock:
            self._append_event_locked(
                record,
                "task.created",
                {
                    "status": "QUEUED",
                    "mode": "user",
                    "config_version": self._config.config_version,
                    "config_fingerprint": self._config.fingerprint,
                },
            )
        self._repository.add(record)
        if self._execute_inline:
            self._run_task(task_id)
        else:
            self._executor.submit(self._run_task, task_id)
        return AgentTaskCreatedResponse(
            task_id=task_id,
            status="QUEUED",
            snapshot_url=f"/api/v1/research/tasks/{task_id}",
            events_url=f"/api/v1/research/tasks/{task_id}/events",
        )

    def get_task(self, task_id: str) -> AgentTaskSnapshot:
        """Return one immutable projection for refresh or recovery."""

        record = self._repository.get(task_id)
        with record.lock:
            return self._snapshot_locked(record)

    def get_events_after(
        self,
        task_id: str,
        *,
        after_sequence: int,
    ) -> tuple[AgentTaskEventDetail, ...]:
        """Read events without executing or rescheduling any tool."""

        if after_sequence < 0:
            raise AgentTaskApiError(
                code="agent_event_cursor_invalid",
                public_message="SSE sequence 游标不能小于 0。",
                status_code=422,
            )
        record = self._repository.get(task_id)
        with record.lock:
            return tuple(
                AgentTaskEventDetail.from_core(event)
                for event in record.events
                if event.sequence > after_sequence
            )

    def resolve_event_cursor(
        self,
        task_id: str,
        *,
        after_sequence: int,
        last_event_id: str | None,
    ) -> int:
        """Resolve an explicit sequence and optional Last-Event-ID safely."""

        if last_event_id is None:
            return after_sequence
        record = self._repository.get(task_id)
        with record.lock:
            event = next(
                (
                    candidate
                    for candidate in record.events
                    if candidate.event_id == last_event_id
                ),
                None,
            )
        if event is None:
            raise AgentTaskApiError(
                code="agent_last_event_id_unknown",
                public_message="Last-Event-ID 不属于该任务，请重新拉取 Snapshot。",
                status_code=409,
            )
        return max(after_sequence, event.sequence)

    def cancel_task(self, task_id: str) -> AgentCancelResponse:
        """Request cooperative cancellation without rerunning prior tools."""

        record = self._repository.get(task_id)
        with record.lock:
            if record.status not in _TERMINAL_STATUSES:
                record.cancellation_requested = True
                if record.status == "QUEUED":
                    self._finish_cancelled_locked(record)
            return AgentCancelResponse(
                task_id=record.task_id,
                status=record.status,
                cancellation_requested=record.cancellation_requested,
                snapshot_url=f"/api/v1/research/tasks/{record.task_id}",
            )

    def is_terminal(self, task_id: str) -> bool:
        record = self._repository.get(task_id)
        with record.lock:
            return record.status in _TERMINAL_STATUSES

    def close(self) -> None:
        """Release task and tool executors."""

        self._executor.shutdown(wait=False, cancel_futures=True)
        self._tool_registry.close()
        if self._answer_pipeline is not None:
            self._answer_pipeline.close()

    def _run_task(self, task_id: str) -> None:
        record = self._repository.get(task_id)
        task_started = perf_counter()
        with record.lock:
            if record.status in _TERMINAL_STATUSES:
                return
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            record.status = "PLANNING"
            record.started_at = self._utc_now()
            self._append_event_locked(
                record,
                "task.started",
                {"status": "PLANNING"},
            )

        try:
            plan = plan_agent_task(
                AgentPlannerRequest(
                    raw_query=record.request.query,
                    explicit_company_code=self._explicit_company(
                        record.request
                    ),
                    as_of=record.request.filters.as_of,
                    reference_date=record.created_at.date(),
                ),
                agent_config=self._config,
                retrieval_config=self._retrieval_config,
            )
            with record.lock:
                record.plan = plan
                record.tool_calls = [
                    AgentToolCallSnapshot(
                        call_id=call.call_id,
                        sequence=call.sequence,
                        tool_name=call.tool_name,
                        status="PENDING",
                        arguments=call.argument_preview,
                    )
                    for call in plan.tool_calls
                ]
                self._append_event_locked(
                    record,
                    "route.selected",
                    {
                        "route": plan.route,
                        "plan_status": plan.status,
                        "plan_fingerprint": plan.fingerprint,
                        "reason_codes": list(plan.reason_codes),
                        "tool_count": len(plan.tool_calls),
                    },
                )
                if record.cancellation_requested:
                    self._finish_cancelled_locked(record)
                    return
            if plan.status != "EXECUTE":
                with record.lock:
                    self._finish_stopped_plan_locked(record, plan)
                return
            self._execute_plan(
                record,
                plan=plan,
                task_started=task_started,
            )
        except AgentTaskApiError as error:
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code=error.code,
                    message=error.public_message,
                )
        except Exception:
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code="agent_task_unexpected_failure",
                    message=(
                        "Agent 状态机发生未预期错误，请使用 Trace ID 排查。"
                    ),
                )

    def _execute_plan(
        self,
        record: _AgentTaskRecord,
        *,
        plan: AgentPlan,
        task_started: float,
    ) -> None:
        results: dict[str, ToolOutput] = {}
        if len(plan.tool_calls) > self._config.planner.maximum_tool_calls:
            raise AgentTaskApiError(
                code="agent_tool_budget_exceeded",
                public_message="Agent 计划超过四次工具调用上限。",
                status_code=500,
            )
        for call in plan.tool_calls:
            with record.lock:
                if record.cancellation_requested:
                    self._finish_cancelled_locked(record)
                    return
                if (
                    perf_counter() - task_started
                    > self._config.planner.maximum_task_seconds
                ):
                    self._finish_failed_locked(
                        record,
                        code="agent_task_timeout",
                        message="Agent 任务超过 60 秒总时限。",
                    )
                    return
            arguments = self._resolve_arguments(
                plan,
                tool_name=call.tool_name,
                results=results,
            )
            started_at = self._utc_now()
            with record.lock:
                record.status = (
                    "RETRIEVING"
                    if call.tool_name == "search_documents"
                    else "TOOL_RUNNING"
                )
                if call.tool_name == "search_documents":
                    self._append_event_locked(
                        record,
                        "retrieval.started",
                        {
                            "call_id": call.call_id,
                            "query": arguments.get("query"),
                        },
                    )
                running = AgentToolCallSnapshot(
                    call_id=call.call_id,
                    sequence=call.sequence,
                    tool_name=call.tool_name,
                    status="RUNNING",
                    arguments=arguments,
                    started_at=started_at,
                )
                self._replace_tool_call_locked(record, running)
                self._append_event_locked(
                    record,
                    "tool.started",
                    {
                        "tool_call": AgentToolCallDetail.from_core(
                            running
                        ).model_dump(mode="json", by_alias=True)
                    },
                )
            try:
                outcome = self._tool_registry.execute(
                    tool_name=call.tool_name,
                    arguments=arguments,
                    context=ToolExecutionContext(results=dict(results)),
                )
            except (AgentToolTimeoutError, AgentToolExecutionError) as error:
                completed_at = self._utc_now()
                status = (
                    "TIMED_OUT"
                    if isinstance(error, AgentToolTimeoutError)
                    else "FAILED"
                )
                with record.lock:
                    failed = AgentToolCallSnapshot(
                        call_id=call.call_id,
                        sequence=call.sequence,
                        tool_name=call.tool_name,
                        status=status,
                        arguments=arguments,
                        started_at=started_at,
                        completed_at=completed_at,
                        duration_milliseconds=round(
                            (
                                completed_at - started_at
                            ).total_seconds()
                            * 1_000,
                            6,
                        ),
                        error_code=error.code,
                        error_message=error.message,
                    )
                    self._replace_tool_call_locked(record, failed)
                    self._append_event_locked(
                        record,
                        "tool.failed",
                        {
                            "tool_call": AgentToolCallDetail.from_core(
                                failed
                            ).model_dump(mode="json", by_alias=True)
                        },
                    )
                    self._finish_failed_locked(
                        record,
                        code=error.code,
                        message=error.message,
                    )
                return
            completed_at = self._utc_now()
            results[call.call_id] = outcome.output_value
            completed = AgentToolCallSnapshot(
                call_id=call.call_id,
                sequence=call.sequence,
                tool_name=call.tool_name,
                status="COMPLETED",
                arguments=outcome.input_value.model_dump(mode="json"),
                result=outcome.output_value.model_dump(mode="json"),
                started_at=started_at,
                completed_at=completed_at,
                duration_milliseconds=outcome.duration_milliseconds,
            )
            with record.lock:
                self._replace_tool_call_locked(record, completed)
                self._append_event_locked(
                    record,
                    "tool.completed",
                    {
                        "tool_call": AgentToolCallDetail.from_core(
                            completed
                        ).model_dump(mode="json", by_alias=True)
                    },
                )
                if call.tool_name == "search_documents":
                    search = cast(
                        SearchDocumentsToolOutput,
                        outcome.output_value,
                    )
                    self._append_event_locked(
                        record,
                        "retrieval.completed",
                        {
                            "call_id": call.call_id,
                            "retrieval_trace_id": search.retrieval_trace_id,
                            "current_document_id": (
                                search.current_document_id
                            ),
                            "evidence_count": len(search.evidence),
                            "context_fingerprint": (
                                search.context_fingerprint
                            ),
                        },
                    )
                if record.cancellation_requested:
                    self._finish_cancelled_locked(record)
                    return
        with record.lock:
            record.status = "ASSEMBLING_CONTEXT"
            result = self._success_result(results)
            record.result = result
            self._append_event_locked(
                record,
                "context.assembled",
                {
                    "document_id": result.document_id,
                    "evidence_id": result.evidence_id,
                    "symbol": result.symbol,
                    "benchmark": result.benchmark,
                    "window_sessions": result.window_sessions,
                    "excess_return": result.excess_return,
                    "answer_generation_allowed": (
                        self._answer_pipeline is not None
                    ),
                },
            )
            if self._answer_pipeline is None:
                record.status = "COMPLETED"
                record.completed_at = self._utc_now()
                self._append_event_locked(
                    record,
                    "task.completed",
                    {
                        "status": "COMPLETED",
                        "outcome": result.outcome,
                        "tool_call_count": len(record.tool_calls),
                        "answer_generated": False,
                    },
                )
                return
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            record.status = "GENERATING"
            self._append_event_locked(
                record,
                "generation.started",
                {
                    "provider_id": (
                        self._answer_pipeline.config.provider.provider_id
                    ),
                    "config_version": (
                        self._answer_pipeline.config.config_version
                    ),
                    "config_fingerprint": (
                        self._answer_pipeline.config.fingerprint
                    ),
                    "model_called": False,
                    "runtime_network_access": False,
                    "unvalidated_answer_delta_emitted": False,
                },
            )
        event_as_of = plan.event_as_of
        search = results.get("call_01_search_documents")
        artifact = results.get("call_02_inspect_document_artifact")
        market = results.get("call_03_query_market_data")
        calculation = results.get("call_04_calculate_event_return")
        if (
            event_as_of is None
            or not isinstance(search, SearchDocumentsToolOutput)
            or not isinstance(artifact, InspectDocumentArtifactToolOutput)
            or not isinstance(market, QueryMarketDataToolOutput)
            or not isinstance(calculation, CalculateEventReturnToolOutput)
        ):
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code="answer_input_assembly_failed",
                    message="已验证工具结果无法组装为 AnswerInputPack。",
                )
            return
        try:
            input_pack = build_agent_answer_input(
                query=record.request.query,
                as_of=event_as_of,
                agent_config_fingerprint=self._config.fingerprint,
                search=search,
                artifact=artifact,
                market=market,
                calculation=calculation,
            )
            candidate = self._answer_pipeline.generate(input_pack)
            with record.lock:
                if record.cancellation_requested:
                    self._finish_cancelled_locked(record)
                    return
                record.status = "VALIDATING"
            answer_result = self._answer_pipeline.validate(
                input_pack,
                candidate,
            )
        except AnswerProviderExecutionError as error:
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code=error.code,
                    message=error.message,
                )
            return
        except (AnswerContractError, ValueError) as error:
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code="answer_contract_failed",
                    message=str(error),
                )
            return
        with record.lock:
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            record.answer_result = answer_result
            report = answer_result.validation_report
            self._append_event_locked(
                record,
                "validation.completed",
                {
                    "status": report.status,
                    "report_fingerprint": report.fingerprint,
                    "check_count": len(report.checks),
                    "failed_codes": list(report.failed_codes),
                    "candidate_fingerprint": (
                        answer_result.candidate_fingerprint
                    ),
                },
            )
            if not answer_result.accepted or answer_result.answer is None:
                record.result = result.model_copy(
                    update={
                        "outcome": "ANSWER_VALIDATION_FAILED",
                        "summary": (
                            "候选 ResearchAnswer 未通过服务端验证，"
                            "因此未作为答案返回。"
                        ),
                        "answer_generation_allowed": True,
                    }
                )
                record.status = "PARTIAL"
                record.completed_at = self._utc_now()
                self._append_event_locked(
                    record,
                    "task.completed",
                    {
                        "status": "PARTIAL",
                        "outcome": "ANSWER_VALIDATION_FAILED",
                        "answer_generated": False,
                        "validation_report_fingerprint": report.fingerprint,
                    },
                )
                return
            for citation in answer_result.citations:
                self._append_event_locked(
                    record,
                    "citation.resolved",
                    {
                        "citation_id": citation.citation_id,
                        "claim_id": citation.claim_id,
                        "evidence_id": citation.evidence_id,
                        "locator_type": citation.locator_type,
                    },
                )
            record.result = result.model_copy(
                update={
                    "outcome": "ANSWER_COMPLETED",
                    "summary": (
                        "结构化 ResearchAnswer 已通过 Citation、Numeric "
                        "与 Temporal 验证。"
                    ),
                    "answer_generation_allowed": True,
                }
            )
            record.status = "COMPLETED"
            record.completed_at = self._utc_now()
            self._append_event_locked(
                record,
                "answer.completed",
                {
                    "status": "COMPLETED",
                    "outcome": "ANSWER_COMPLETED",
                    "answer": ResearchAnswerDetail.from_core(
                        answer_result.answer
                    ).model_dump(mode="json", by_alias=True),
                    "citations": [
                        ResolvedAnswerCitationDetail.from_core(
                            citation
                        ).model_dump(mode="json", by_alias=True)
                        for citation in answer_result.citations
                    ],
                    "validation": (
                        AnswerValidationReportDetail.from_core(
                            report
                        ).model_dump(mode="json", by_alias=True)
                    ),
                    "answer_runtime": AnswerRuntimeDetail.from_core(
                        answer_result
                    ).model_dump(mode="json", by_alias=True),
                    "answer_generated": True,
                    "unvalidated_answer_delta_emitted": False,
                },
            )

    def _resolve_arguments(
        self,
        plan: AgentPlan,
        *,
        tool_name: ToolName,
        results: dict[str, ToolOutput],
    ) -> dict[str, JsonValue]:
        company = plan.company_code
        event_as_of = plan.event_as_of
        if company is None or event_as_of is None:
            raise AgentTaskApiError(
                code="agent_plan_binding_missing",
                public_message="Agent 计划缺少公司或事件日期绑定。",
                status_code=500,
            )
        if tool_name == "search_documents":
            if plan.search_query is None:
                raise AgentTaskApiError(
                    code="agent_search_query_missing",
                    public_message="Agent 计划缺少受控检索 Query。",
                    status_code=500,
                )
            return SearchDocumentsToolInput(
                query=plan.search_query,
                company_codes=(company,),
                as_of=event_as_of,
                document_types=plan.document_types,
            ).model_dump(mode="json")
        search = results.get("call_01_search_documents")
        if not isinstance(search, SearchDocumentsToolOutput):
            raise AgentTaskApiError(
                code="agent_search_result_missing",
                public_message="Agent 后续工具缺少已验证检索结果。",
                status_code=500,
            )
        if tool_name == "inspect_document_artifact":
            return InspectDocumentArtifactToolInput(
                search_call_id="call_01_search_documents",
                evidence_id=search.selected_evidence_id,
            ).model_dump(mode="json")
        if tool_name == "query_market_data":
            return QueryMarketDataToolInput(
                symbol=company,
                benchmark="SPY",
                start_date=search.current_document_published_date
                - timedelta(days=3),
                end_date=search.current_document_published_date
                + timedelta(days=10),
            ).model_dump(mode="json")
        if plan.window_sessions is None:
            raise AgentTaskApiError(
                code="agent_window_binding_missing",
                public_message="Agent 计划缺少事件窗口。",
                status_code=500,
            )
        return CalculateEventReturnToolInput(
            market_data_call_id="call_03_query_market_data",
            publication_date=search.current_document_published_date,
            window_sessions=plan.window_sessions,
            method="close_to_close_after_publication_v1",
        ).model_dump(mode="json")

    def _success_result(
        self,
        results: dict[str, ToolOutput],
    ) -> AgentTaskResultDetail:
        search = results.get("call_01_search_documents")
        artifact = results.get("call_02_inspect_document_artifact")
        market = results.get("call_03_query_market_data")
        calculation = results.get("call_04_calculate_event_return")
        if (
            not isinstance(search, SearchDocumentsToolOutput)
            or not isinstance(
                artifact,
                InspectDocumentArtifactToolOutput,
            )
            or not isinstance(market, QueryMarketDataToolOutput)
            or not isinstance(
                calculation,
                CalculateEventReturnToolOutput,
            )
        ):
            raise AgentTaskApiError(
                code="agent_result_assembly_failed",
                public_message="Agent 工具结果无法组装为结构化输出。",
                status_code=500,
            )
        return AgentTaskResultDetail(
            outcome="TOOLCHAIN_COMPLETED",
            summary=(
                "四个受控工具已完成；结构化证据与计算结果已通过"
                "工具契约校验。"
            ),
            company_code=search.company_code,
            document_id=search.current_document_id,
            document_published_date=(
                search.current_document_published_date
            ),
            evidence_id=artifact.evidence_id,
            evidence_page_number=artifact.page_number,
            symbol=market.symbol,
            benchmark=market.benchmark,
            window_sessions=calculation.window_sessions,
            baseline_date=calculation.baseline_date,
            event_session_date=calculation.event_session_date,
            end_date=calculation.end_date,
            symbol_return=calculation.symbol_return,
            benchmark_return=calculation.benchmark_return,
            excess_return=calculation.excess_return,
            assumptions=calculation.assumptions,
            answer_generation_allowed=(self._answer_pipeline is not None),
        )

    def _finish_stopped_plan_locked(
        self,
        record: _AgentTaskRecord,
        plan: AgentPlan,
    ) -> None:
        outcomes: dict[str, _StoppedOutcome] = {
            "CLARIFICATION_REQUIRED": "CLARIFICATION_REQUIRED",
            "REFUSED": "REFUSED",
            "DIRECT_RETRIEVAL": "DIRECT_RETRIEVAL_REQUIRED",
            "ROUTE_DEFERRED": "ROUTE_DEFERRED",
        }
        outcome = outcomes.get(plan.status)
        if outcome is None:
            self._finish_failed_locked(
                record,
                code="agent_plan_status_invalid",
                message="Agent Planner 返回了不可处理状态。",
            )
            return
        record.status = "PARTIAL"
        record.completed_at = self._utc_now()
        record.result = AgentTaskResultDetail(
            outcome=outcome,
            summary=plan.user_message,
            company_code=plan.company_code,
            answer_generation_allowed=False,
        )
        self._append_event_locked(
            record,
            "task.completed",
            {
                "status": "PARTIAL",
                "outcome": outcome,
                "reason_codes": list(plan.reason_codes),
                "tool_call_count": 0,
                "answer_generated": False,
            },
        )

    def _finish_failed_locked(
        self,
        record: _AgentTaskRecord,
        *,
        code: str,
        message: str,
    ) -> None:
        if record.status in _TERMINAL_STATUSES:
            return
        record.status = "FAILED"
        record.completed_at = self._utc_now()
        record.error = AgentTaskErrorDetail(code=code, message=message)
        record.result = AgentTaskResultDetail(
            outcome="FAILED",
            summary=message,
            company_code=(
                record.plan.company_code
                if record.plan is not None
                else None
            ),
            answer_generation_allowed=False,
        )
        self._append_event_locked(
            record,
            "task.failed",
            {
                "status": "FAILED",
                "code": code,
                "message": message,
                "answer_generated": False,
            },
        )

    def _finish_cancelled_locked(self, record: _AgentTaskRecord) -> None:
        if record.status in _TERMINAL_STATUSES:
            return
        record.status = "CANCELLED"
        record.cancellation_requested = True
        record.completed_at = self._utc_now()
        record.result = AgentTaskResultDetail(
            outcome="CANCELLED",
            summary=(
                "任务已取消；已经完成的工具结果保留，未执行后续工具。"
            ),
            company_code=(
                record.plan.company_code
                if record.plan is not None
                else None
            ),
            answer_generation_allowed=False,
        )
        self._append_event_locked(
            record,
            "task.cancelled",
            {
                "status": "CANCELLED",
                "completed_tool_call_ids": [
                    call.call_id
                    for call in record.tool_calls
                    if call.status == "COMPLETED"
                ],
                "answer_generated": False,
            },
        )

    def _snapshot_locked(
        self,
        record: _AgentTaskRecord,
    ) -> AgentTaskSnapshot:
        answer_result = record.answer_result
        return AgentTaskSnapshot(
            task_id=record.task_id,
            trace_id=record.trace_id,
            schema_version="1.0",
            config_version=self._config.config_version,
            config_fingerprint=self._config.fingerprint,
            query=record.request.query,
            mode="user",
            status=record.status,
            created_at=record.created_at,
            started_at=record.started_at,
            completed_at=record.completed_at,
            plan=(
                AgentPlanDetail.from_core(record.plan)
                if record.plan is not None
                else None
            ),
            tool_calls=tuple(
                AgentToolCallDetail.from_core(call)
                for call in record.tool_calls
            ),
            events=tuple(
                AgentTaskEventDetail.from_core(event)
                for event in record.events
            ),
            latest_sequence=record.events[-1].sequence,
            cancellation_requested=record.cancellation_requested,
            result=record.result,
            answer=(
                ResearchAnswerDetail.from_core(answer_result.answer)
                if answer_result is not None
                and answer_result.accepted
                and answer_result.answer is not None
                else None
            ),
            citations=(
                tuple(
                    ResolvedAnswerCitationDetail.from_core(citation)
                    for citation in answer_result.citations
                )
                if answer_result is not None and answer_result.accepted
                else ()
            ),
            validation=(
                AnswerValidationReportDetail.from_core(
                    answer_result.validation_report
                )
                if answer_result is not None
                else None
            ),
            answer_runtime=(
                AnswerRuntimeDetail.from_core(answer_result)
                if answer_result is not None
                else None
            ),
            error=record.error,
            capability_boundary=self._capabilities_locked(record),
            task_store="process_memory_replay_v1",
            limitations=(
                "The deterministic planner supports only one AAPL/NVDA "
                "Filing event-return workflow.",
                "Market data is a frozen local snapshot for two event windows; "
                "the runtime makes no provider request.",
                "Task events survive refresh and SSE reconnect only while this "
                "API process remains alive.",
                (
                    "M15 uses a deterministic offline Answer Provider; no "
                    "cloud or local generation model is called."
                    if self._answer_pipeline is not None
                    else "M14 does not generate a final ResearchAnswer or "
                    "execute a multimodal model."
                ),
                (
                    "Citation, Numeric, and Temporal validation do not prove "
                    "general semantic entailment."
                    if self._answer_pipeline is not None
                    else "Answer validation is disabled in the M14-only path."
                ),
                "Observed local durations are not concurrency, p95/p99, or "
                "SLA evidence.",
                "Production approval and investment advice remain unavailable.",
            ),
        )

    def _capabilities_locked(
        self,
        record: _AgentTaskRecord,
    ) -> AgentCapabilityBoundaryDetail:
        completed = {
            call.tool_name
            for call in record.tool_calls
            if call.status == "COMPLETED"
        }
        answer_result = record.answer_result
        validators: set[str] = (
            {
                check.validator
                for check in answer_result.validation_report.checks
            }
            if answer_result is not None
            else set()
        )
        return AgentCapabilityBoundaryDetail(
            single_agent_state_machine_executed=(
                record.started_at is not None
            ),
            typed_tool_registry_executed=bool(record.tool_calls),
            controlled_retrieval_executed=(
                "search_documents" in completed
            ),
            document_artifact_inspected=(
                "inspect_document_artifact" in completed
            ),
            local_market_snapshot_queried=(
                "query_market_data" in completed
            ),
            deterministic_calculation_executed=(
                "calculate_event_return" in completed
            ),
            runtime_network_executed=False,
            arbitrary_code_execution_enabled=False,
            answer_provider_executed=(answer_result is not None),
            citation_validation_completed=("citation" in validators),
            numeric_validation_completed=("numeric" in validators),
            temporal_validation_completed=("temporal" in validators),
            answer_generated=(
                answer_result is not None
                and answer_result.accepted
                and answer_result.answer is not None
            ),
            unvalidated_answer_delta_emitted=False,
            durable_restart_recovery=False,
            production_approved=False,
        )

    def _append_event_locked(
        self,
        record: _AgentTaskRecord,
        event_type: AgentEventType,
        payload: dict[str, JsonValue],
    ) -> None:
        record.events.append(
            build_agent_event(
                task_id=record.task_id,
                trace_id=record.trace_id,
                sequence=len(record.events) + 1,
                event_type=event_type,
                timestamp=self._utc_now(),
                payload=payload,
            )
        )

    @staticmethod
    def _replace_tool_call_locked(
        record: _AgentTaskRecord,
        value: AgentToolCallSnapshot,
    ) -> None:
        for index, existing in enumerate(record.tool_calls):
            if existing.call_id == value.call_id:
                if existing.status == "COMPLETED":
                    raise AgentTaskApiError(
                        code="agent_completed_tool_mutation",
                        public_message=(
                            "已完成工具调用不能被覆盖或重复执行。"
                        ),
                        status_code=500,
                    )
                record.tool_calls[index] = value
                return
        raise AgentTaskApiError(
            code="agent_tool_call_not_planned",
            public_message="工具调用不属于冻结 Agent 计划。",
            status_code=500,
        )

    @staticmethod
    def _explicit_company(
        request: AgentTaskCreateRequest,
    ) -> Literal["AAPL", "NVDA"] | None:
        codes = tuple(
            code.strip().upper()
            for code in request.filters.company_codes
            if code.strip()
        )
        if len(codes) != len(set(codes)):
            raise AgentTaskApiError(
                code="agent_company_filter_duplicated",
                public_message="公司筛选不能重复。",
                status_code=422,
            )
        if len(codes) > 1:
            raise AgentTaskApiError(
                code="agent_single_company_required",
                public_message="一个 Agent 任务只能选择一家公司。",
                status_code=422,
            )
        if codes and codes[0] not in {"AAPL", "NVDA"}:
            raise AgentTaskApiError(
                code="agent_company_not_supported",
                public_message="当前 Agent 只支持 AAPL 与 NVDA。",
                status_code=422,
            )
        if not codes:
            return None
        return cast(Literal["AAPL", "NVDA"], codes[0])

    def _utc_now(self) -> datetime:
        value = self._clock()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Agent clock must return a timezone-aware datetime")
        return value.astimezone(UTC)


def _trace_id(
    *,
    task_id: str,
    query: str,
    config_fingerprint: str,
) -> str:
    canonical = json.dumps(
        {
            "task_id": task_id,
            "query": query,
            "config_fingerprint": config_fingerprint,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()
