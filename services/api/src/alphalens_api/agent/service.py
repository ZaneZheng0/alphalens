# ruff: noqa: RUF001
"""Process-local M14 Agent task runner and replayable event repository."""

import hashlib
import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import RLock
from time import perf_counter
from typing import Literal, Protocol, cast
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
    NormalizedQueryBundle,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
    ResearchControlsConfig,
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
    AnswerValidationReport,
    ResearchAnswer,
    ResolvedAnswerCitation,
    build_agent_answer_input,
)
from alphalens_core.retrieval import ControlledRetrievalConfig
from pydantic import JsonValue

from alphalens_api.agent.persistence import (
    AgentPersistenceStore,
    JobLease,
    PersistedTask,
    PersistedTaskNotFoundError,
    PersistenceConflictError,
)
from alphalens_api.agent.schemas import (
    AgentCancelResponse,
    AgentCapabilityBoundaryDetail,
    AgentPlanDetail,
    AgentQueryBundleDetail,
    AgentTaskCreatedResponse,
    AgentTaskCreateRequest,
    AgentTaskErrorDetail,
    AgentTaskEventDetail,
    AgentTaskHistoryResponse,
    AgentTaskJobDetail,
    AgentTaskResultDetail,
    AgentTaskSnapshot,
    AgentTaskSummaryDetail,
    AgentToolCallDetail,
    AnswerRuntimeDetail,
    AnswerValidationReportDetail,
    MarketEventPointDetail,
    MarketQueryAuditDetail,
    ResearchAnswerDetail,
    ResolvedAnswerCitationDetail,
)
from alphalens_api.market.repository import MarketQueryAudit

_TERMINAL_STATUSES: frozenset[AgentTaskStatus] = frozenset(
    {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
)
_StoppedOutcome = Literal[
    "CLARIFICATION_REQUIRED",
    "REFUSED",
    "DIRECT_RETRIEVAL_REQUIRED",
    "ROUTE_DEFERRED",
]
TaskOperation = Literal["CREATE", "RERUN", "RETRY_FAILED_STEP"]


class MarketQueryAuditReader(Protocol):
    def latest_audit(
        self,
        *,
        task_id: str,
        call_id: str,
    ) -> MarketQueryAudit | None: ...


class AgentTaskApiError(RuntimeError):
    """Stable API-facing Agent task failure."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        status_code: int,
        trace_id: str | None = None,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.status_code = status_code
        self.trace_id = trace_id


@dataclass
class _AgentTaskRecord:
    task_id: str
    trace_id: str
    request: AgentTaskCreateRequest
    created_at: datetime
    operation: TaskOperation = "CREATE"
    parent_task_id: str | None = None
    root_task_id: str = ""
    retry_from_call_id: str | None = None
    query_bundle: NormalizedQueryBundle | None = None
    idempotency_key: str | None = None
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
    job_status: str | None = None
    job_attempts: int = 0
    job_max_attempts: int = 0
    lock: RLock = field(default_factory=RLock)


class AgentTaskRepository(Protocol):
    """Persistence boundary shared by inline tests, API, and Worker."""

    store_id: str
    durable_restart_recovery: bool

    def add(self, record: _AgentTaskRecord) -> str: ...

    def get(self, task_id: str) -> _AgentTaskRecord: ...

    def save(self, record: _AgentTaskRecord) -> None: ...

    def request_cancellation(self, task_id: str) -> None: ...

    def cancellation_requested(self, task_id: str) -> bool: ...

    def bind_lease(self, lease: JobLease | None) -> None: ...

    def list(self, *, limit: int) -> tuple[AgentTaskSummaryDetail, ...]: ...

    def close(self) -> None: ...


class InMemoryAgentTaskRepository:
    """Thread-safe process-lifetime task ownership."""

    store_id = "process_memory_replay_v1"
    durable_restart_recovery = False

    def __init__(self) -> None:
        self._records: dict[str, _AgentTaskRecord] = {}
        self._idempotency: dict[str, str] = {}
        self._lock = RLock()

    def add(self, record: _AgentTaskRecord) -> str:
        with self._lock:
            if record.idempotency_key is not None:
                existing_id = self._idempotency.get(record.idempotency_key)
                if existing_id is not None:
                    existing = self._records[existing_id]
                    if (
                        existing.request != record.request
                        or existing.operation != record.operation
                        or existing.parent_task_id != record.parent_task_id
                        or existing.retry_from_call_id
                        != record.retry_from_call_id
                    ):
                        raise AgentTaskApiError(
                            code="agent_idempotency_payload_conflict",
                            public_message=(
                                "Idempotency-Key 已绑定到不同的任务请求。"
                            ),
                            status_code=409,
                        )
                    return existing_id
            if record.task_id in self._records:
                raise AgentTaskApiError(
                    code="agent_task_id_collision",
                    public_message="Agent Task ID 发生冲突。",
                    status_code=500,
                )
            self._records[record.task_id] = record
            if record.idempotency_key is not None:
                self._idempotency[record.idempotency_key] = record.task_id
            return record.task_id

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

    def save(self, record: _AgentTaskRecord) -> None:
        """The owned record is already the in-memory checkpoint."""

    def request_cancellation(self, task_id: str) -> None:
        record = self.get(task_id)
        with record.lock:
            record.cancellation_requested = True

    def cancellation_requested(self, task_id: str) -> bool:
        record = self.get(task_id)
        with record.lock:
            return record.cancellation_requested

    def bind_lease(self, lease: JobLease | None) -> None:
        if lease is not None:
            raise ValueError("in-memory Agent execution cannot bind a Job lease")

    def list(self, *, limit: int) -> tuple[AgentTaskSummaryDetail, ...]:
        if limit < 1 or limit > 100:
            raise ValueError("Task history limit must be between one and 100")
        with self._lock:
            records = tuple(
                sorted(
                    self._records.values(),
                    key=lambda record: (record.created_at, record.task_id),
                    reverse=True,
                )[:limit]
            )
        return tuple(_in_memory_summary(record) for record in records)

    def close(self) -> None:
        """No external resource is owned by the in-memory repository."""


class PostgresAgentTaskRepository:
    """Strict projection Adapter over the M17 PostgreSQL store."""

    store_id = "postgresql_job_table_v1"
    durable_restart_recovery = True

    def __init__(
        self,
        store: AgentPersistenceStore,
        *,
        config_version: str,
        config_fingerprint: str,
        maximum_job_attempts: int = 3,
        checkpoint_observer: Callable[[_AgentTaskRecord], None] | None = None,
        close_callback: Callable[[], None] | None = None,
    ) -> None:
        if maximum_job_attempts < 1 or maximum_job_attempts > 3:
            raise ValueError("maximum_job_attempts must be between one and three")
        self._store = store
        self._config_version = config_version
        self._config_fingerprint = config_fingerprint
        self._maximum_job_attempts = maximum_job_attempts
        self._checkpoint_observer = checkpoint_observer
        self._close_callback = close_callback
        self._active_lease: JobLease | None = None

    def add(self, record: _AgentTaskRecord) -> str:
        if len(record.events) != 1 or record.events[0].type != "task.created":
            raise AgentTaskApiError(
                code="agent_initial_checkpoint_invalid",
                public_message="Agent 初始持久化边界无效。",
                status_code=500,
            )
        job_id = _job_id(record.task_id)
        persisted_key = (
            f"agent-request:{record.idempotency_key}"
            if record.idempotency_key is not None
            else f"agent-task:{record.task_id}"
        )
        try:
            self._store.create_task_and_job(
                task_id=record.task_id,
                trace_id=record.trace_id,
                request_payload=record.request.model_dump(mode="json"),
                operation=record.operation,
                parent_task_id=record.parent_task_id,
                root_task_id=record.root_task_id or record.task_id,
                retry_from_call_id=record.retry_from_call_id,
                config_version=self._config_version,
                config_fingerprint=self._config_fingerprint,
                created_at=record.created_at,
                first_event=record.events[0],
                job_id=job_id,
                job_type="agent_task",
                job_payload={
                    "schema_version": "1.0",
                    "task_id": record.task_id,
                },
                idempotency_key=persisted_key,
                max_attempts=self._maximum_job_attempts,
            )
        except PersistenceConflictError as error:
            if record.idempotency_key is not None:
                existing = self._store.get_task_by_idempotency_key(
                    persisted_key
                )
                if existing is not None:
                    request_payload = record.request.model_dump(mode="json")
                    if (
                        existing.request_payload == request_payload
                        and existing.operation == record.operation
                        and existing.parent_task_id == record.parent_task_id
                        and existing.retry_from_call_id
                        == record.retry_from_call_id
                        and existing.config_version == self._config_version
                        and existing.config_fingerprint
                        == self._config_fingerprint
                    ):
                        return existing.task_id
                    raise AgentTaskApiError(
                        code="agent_idempotency_payload_conflict",
                        public_message=(
                            "Idempotency-Key 已绑定到不同的任务请求。"
                        ),
                        status_code=409,
                    ) from error
            raise AgentTaskApiError(
                code="agent_task_persistence_conflict",
                public_message="Agent Task 持久化发生冲突。",
                status_code=409,
            ) from error
        record.job_status = "QUEUED"
        record.job_attempts = 0
        record.job_max_attempts = self._maximum_job_attempts
        return record.task_id

    def get(self, task_id: str) -> _AgentTaskRecord:
        try:
            persisted = self._store.get_task(task_id)
            job = self._store.get_job(_job_id(task_id))
        except PersistedTaskNotFoundError as error:
            raise AgentTaskApiError(
                code="agent_task_not_found",
                public_message="不存在该 Agent 研究任务。",
                status_code=404,
            ) from error
        if (
            persisted.config_version != self._config_version
            or persisted.config_fingerprint != self._config_fingerprint
        ):
            raise AgentTaskApiError(
                code="agent_task_config_drift",
                public_message="持久化 Agent Task 与当前配置不一致。",
                status_code=409,
            )
        try:
            record = _record_from_persisted(persisted)
        except ValueError as error:
            raise AgentTaskApiError(
                code="agent_task_checkpoint_invalid",
                public_message="持久化 Agent Task 无法通过契约校验。",
                status_code=500,
            ) from error
        record.job_status = job.status
        record.job_attempts = job.attempts
        record.job_max_attempts = job.max_attempts
        return record

    def save(self, record: _AgentTaskRecord) -> None:
        answer_result = record.answer_result
        try:
            self._store.checkpoint_task(
                task_id=record.task_id,
                status=record.status,
                started_at=record.started_at,
                completed_at=record.completed_at,
                plan_payload=(
                    record.plan.model_dump(mode="json")
                    if record.plan is not None
                    else None
                ),
                query_bundle_payload=(
                    record.query_bundle.model_dump(mode="json")
                    if record.query_bundle is not None
                    else None
                ),
                result_payload=(
                    record.result.model_dump(mode="json")
                    if record.result is not None
                    else None
                ),
                answer_payload=(
                    answer_result.answer.model_dump(mode="json")
                    if answer_result is not None
                    and answer_result.answer is not None
                    else None
                ),
                citations_payload=(
                    [
                        citation.model_dump(mode="json")
                        for citation in answer_result.citations
                    ]
                    if answer_result is not None
                    else None
                ),
                validation_payload=(
                    answer_result.validation_report.model_dump(mode="json")
                    if answer_result is not None
                    else None
                ),
                answer_runtime_payload=(
                    _answer_runtime_payload(answer_result)
                    if answer_result is not None
                    else None
                ),
                error_payload=(
                    record.error.model_dump(mode="json")
                    if record.error is not None
                    else None
                ),
                capability_payload={
                    "durable_restart_recovery": True,
                    "recovery_count": sum(
                        event.type == "task.recovered" for event in record.events
                    ),
                },
                tool_calls=tuple(record.tool_calls),
                events=tuple(record.events),
                lease=self._active_lease,
            )
            if self._checkpoint_observer is not None:
                self._checkpoint_observer(record)
        except (PersistenceConflictError, PersistedTaskNotFoundError) as error:
            raise AgentTaskApiError(
                code="agent_task_checkpoint_conflict",
                public_message="Agent Task checkpoint 无法提交。",
                status_code=409,
            ) from error

    def request_cancellation(self, task_id: str) -> None:
        try:
            self._store.request_cancellation(task_id)
        except PersistedTaskNotFoundError as error:
            raise AgentTaskApiError(
                code="agent_task_not_found",
                public_message="不存在该 Agent 研究任务。",
                status_code=404,
            ) from error

    def cancellation_requested(self, task_id: str) -> bool:
        try:
            return self._store.cancellation_requested(task_id)
        except PersistedTaskNotFoundError as error:
            raise AgentTaskApiError(
                code="agent_task_not_found",
                public_message="不存在该 Agent 研究任务。",
                status_code=404,
            ) from error

    def bind_lease(self, lease: JobLease | None) -> None:
        if lease is not None and self._active_lease is not None:
            raise RuntimeError("Agent repository already owns an execution lease")
        self._active_lease = lease

    def list(self, *, limit: int) -> tuple[AgentTaskSummaryDetail, ...]:
        try:
            summaries = self._store.list_tasks(limit=limit)
            return tuple(
                AgentTaskSummaryDetail(
                    task_id=item.task_id,
                    trace_id=item.trace_id,
                    query=(
                        request := AgentTaskCreateRequest.model_validate(
                            item.request_payload
                        )
                    ).query,
                    status=cast(AgentTaskStatus, item.status),
                    created_at=item.created_at,
                    completed_at=item.completed_at,
                    latest_sequence=item.latest_event_sequence,
                    job_status=item.job_status,
                    attempts=item.attempts,
                    max_attempts=item.max_attempts,
                    operation=cast(TaskOperation, item.operation),
                    parent_task_id=item.parent_task_id,
                    root_task_id=item.root_task_id,
                    retry_from_call_id=item.retry_from_call_id,
                    submitted_filters=request.filters,
                    query_bundle=(
                        AgentQueryBundleDetail.from_core(
                            NormalizedQueryBundle.model_validate(
                                item.query_bundle_payload
                            )
                        )
                        if item.query_bundle_payload is not None
                        else None
                    ),
                    outcome=(
                        cast(str, item.result_payload.get("outcome"))
                        if item.result_payload is not None
                        and isinstance(item.result_payload.get("outcome"), str)
                        else None
                    ),
                    error_code=(
                        cast(str, item.error_payload.get("code"))
                        if item.error_payload is not None
                        and isinstance(item.error_payload.get("code"), str)
                        else None
                    ),
                )
                for item in summaries
            )
        except ValueError as error:
            raise AgentTaskApiError(
                code="agent_task_history_invalid",
                public_message="Agent Task 历史记录无法通过契约校验。",
                status_code=500,
            ) from error

    def close(self) -> None:
        """SQLAlchemy session scopes are opened per operation."""

        if self._close_callback is not None:
            self._close_callback()


class AgentTaskService:
    """Create, execute, cancel, snapshot, and replay one bounded Agent task."""

    def __init__(
        self,
        *,
        config: SingleAgentConfig,
        retrieval_config: ControlledRetrievalConfig,
        tool_registry: TypedToolRegistry,
        repository: AgentTaskRepository | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
        execute_inline: bool = False,
        external_execution: bool = False,
        maximum_concurrent_tasks: int = 2,
        answer_pipeline: AnswerPipeline | None = None,
        research_controls: ResearchControlsConfig | None = None,
        market_query_audits: MarketQueryAuditReader | None = None,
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
        if execute_inline and external_execution:
            raise ValueError(
                "execute_inline and external_execution are mutually exclusive"
            )
        self._execute_inline = execute_inline
        self._external_execution = external_execution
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
        if research_controls is not None and (
            research_controls.upstream.agent_config_version
            != config.config_version
            or research_controls.upstream.agent_config_fingerprint
            != config.fingerprint
            or research_controls.upstream.controlled_retrieval_config_version
            != retrieval_config.config_version
            or research_controls.upstream.controlled_retrieval_config_fingerprint
            != retrieval_config.fingerprint
        ):
            raise ValueError(
                "M18 Research Controls do not match Agent/Retrieval Configs"
            )
        self._research_controls = research_controls
        self._market_query_audits = market_query_audits
        self._executor = (
            ThreadPoolExecutor(
                max_workers=maximum_concurrent_tasks,
                thread_name_prefix="alphalens-agent",
            )
            if not execute_inline and not external_execution
            else None
        )

    @property
    def config(self) -> SingleAgentConfig:
        return self._config

    def create_task(
        self,
        request: AgentTaskCreateRequest,
        *,
        idempotency_key: str | None = None,
    ) -> AgentTaskCreatedResponse:
        """Create a root task exactly once and schedule the state machine."""

        return self._create_task(
            request,
            idempotency_key=idempotency_key,
            operation="CREATE",
            parent_task_id=None,
            root_task_id=None,
            retry_from_call_id=None,
        )

    def rerun_task(
        self,
        task_id: str,
        *,
        idempotency_key: str | None = None,
    ) -> AgentTaskCreatedResponse:
        """Create a new full child Task from one terminal Task request."""

        source = self._repository.get(task_id)
        with source.lock:
            if source.status not in _TERMINAL_STATUSES:
                raise AgentTaskApiError(
                    code="agent_rerun_requires_terminal_task",
                    public_message="只能重新运行已经结束的研究任务。",
                    status_code=409,
                    trace_id=source.trace_id,
                )
            return self._create_task(
                source.request,
                idempotency_key=idempotency_key,
                operation="RERUN",
                parent_task_id=source.task_id,
                root_task_id=source.root_task_id or source.task_id,
                retry_from_call_id=None,
            )

    def retry_failed_step(
        self,
        task_id: str,
        *,
        idempotency_key: str | None = None,
    ) -> AgentTaskCreatedResponse:
        """Create a child Task that reuses safe checkpoints before failure."""

        source = self._repository.get(task_id)
        with source.lock:
            if source.status != "FAILED":
                raise AgentTaskApiError(
                    code="agent_retry_requires_failed_task",
                    public_message="只有失败任务可以重试失败步骤。",
                    status_code=409,
                    trace_id=source.trace_id,
                )
            failed = next(
                (
                    call
                    for call in source.tool_calls
                    if call.status in {"FAILED", "TIMED_OUT"}
                ),
                None,
            )
            if failed is None:
                raise AgentTaskApiError(
                    code="agent_retryable_step_missing",
                    public_message="该失败任务没有可安全重试的工具步骤。",
                    status_code=409,
                    trace_id=source.trace_id,
                )
            return self._create_task(
                source.request,
                idempotency_key=idempotency_key,
                operation="RETRY_FAILED_STEP",
                parent_task_id=source.task_id,
                root_task_id=source.root_task_id or source.task_id,
                retry_from_call_id=failed.call_id,
            )

    def _create_task(
        self,
        request: AgentTaskCreateRequest,
        *,
        idempotency_key: str | None,
        operation: TaskOperation,
        parent_task_id: str | None,
        root_task_id: str | None,
        retry_from_call_id: str | None,
    ) -> AgentTaskCreatedResponse:
        self._validate_research_filters(request)
        normalized_idempotency_key = _normalize_idempotency_key(
            idempotency_key
        )
        task_id = f"task_{self._id_factory()}"
        if len(task_id) != 37:
            raise AgentTaskApiError(
                code="agent_task_id_invalid",
                public_message="Agent Task ID 生成失败。",
                status_code=500,
            )
        created_at = self._utc_now()
        resolved_root_task_id = root_task_id or task_id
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
            operation=operation,
            parent_task_id=parent_task_id,
            root_task_id=resolved_root_task_id,
            retry_from_call_id=retry_from_call_id,
            idempotency_key=normalized_idempotency_key,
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
                    "operation": operation,
                    "parent_task_id": parent_task_id,
                    "root_task_id": resolved_root_task_id,
                    "retry_from_call_id": retry_from_call_id,
                    "research_controls_config_fingerprint": (
                        self._research_controls.fingerprint
                        if self._research_controls is not None
                        else None
                    ),
                },
                checkpoint=False,
            )
        persisted_task_id = self._repository.add(record)
        reused = persisted_task_id != task_id
        if not reused and self._execute_inline:
            self.execute_task(task_id)
        elif not reused and not self._external_execution:
            if self._executor is None:
                raise RuntimeError("Agent task executor is unavailable")
            self._executor.submit(self._run_task, task_id)
        return AgentTaskCreatedResponse(
            task_id=persisted_task_id,
            status="QUEUED",
            snapshot_url=f"/api/v1/research/tasks/{persisted_task_id}",
            events_url=(
                f"/api/v1/research/tasks/{persisted_task_id}/events"
            ),
            idempotency_reused=reused,
            operation=operation,
            parent_task_id=parent_task_id,
            root_task_id=resolved_root_task_id,
            retry_from_call_id=retry_from_call_id,
        )

    def get_task(self, task_id: str) -> AgentTaskSnapshot:
        """Return one immutable projection for refresh or recovery."""

        record = self._repository.get(task_id)
        with record.lock:
            return self._snapshot_locked(record)

    def list_tasks(self, *, limit: int = 20) -> AgentTaskHistoryResponse:
        tasks = self._repository.list(limit=limit)
        return AgentTaskHistoryResponse(
            tasks=tasks,
            returned=len(tasks),
            task_store=cast(
                Literal[
                    "process_memory_replay_v1",
                    "postgresql_job_table_v1",
                ],
                self._repository.store_id,
            ),
        )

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
            if record.status in _TERMINAL_STATUSES:
                return AgentCancelResponse(
                    task_id=record.task_id,
                    status=record.status,
                    cancellation_requested=record.cancellation_requested,
                    snapshot_url=f"/api/v1/research/tasks/{record.task_id}",
                )
        self._repository.request_cancellation(task_id)
        with record.lock:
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

        if self._executor is not None:
            self._executor.shutdown(wait=False, cancel_futures=True)
        self._tool_registry.close()
        if self._answer_pipeline is not None:
            self._answer_pipeline.close()
        self._repository.close()

    def execute_task(
        self,
        task_id: str,
        *,
        recovered: bool = False,
        attempt_number: int = 1,
        lease: JobLease | None = None,
    ) -> AgentTaskStatus:
        """Execute or recover one task from its latest durable checkpoint."""

        self._repository.bind_lease(lease)
        try:
            self._run_task(
                task_id,
                recovered=recovered,
                attempt_number=attempt_number,
            )
            return self._repository.get(task_id).status
        finally:
            self._repository.bind_lease(None)

    def record_job_retry(
        self,
        task_id: str,
        *,
        attempt_number: int,
        max_attempts: int,
        available_at: datetime,
        error_code: str,
    ) -> None:
        """Expose one bounded infrastructure retry without a stack trace."""

        record = self._repository.get(task_id)
        with record.lock:
            if record.status in _TERMINAL_STATUSES:
                return
            self._append_event_locked(
                record,
                "job.retrying",
                {
                    "status": "RETRYING",
                    "attempt_number": attempt_number,
                    "max_attempts": max_attempts,
                    "available_at": available_at.isoformat(),
                    "error_code": error_code,
                },
            )

    def fail_exhausted_job(
        self,
        task_id: str,
        *,
        error_code: str,
        public_message: str,
    ) -> None:
        """Project a retry-exhausted Job into one stable terminal Task."""

        record = self._repository.get(task_id)
        with record.lock:
            self._finish_failed_locked(
                record,
                code=error_code,
                message=public_message,
            )

    def _run_task(
        self,
        task_id: str,
        *,
        recovered: bool = False,
        attempt_number: int = 1,
    ) -> None:
        record = self._repository.get(task_id)
        task_started = perf_counter()
        with record.lock:
            if record.status in _TERMINAL_STATUSES:
                return
            self._refresh_cancellation_locked(record)
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            if recovered:
                self._append_event_locked(
                    record,
                    "task.recovered",
                    {
                        "status": record.status,
                        "attempt_number": attempt_number,
                        "completed_tool_call_ids": [
                            call.call_id
                            for call in record.tool_calls
                            if call.status == "COMPLETED"
                        ],
                        "semantics": "at_least_once_idempotent_checkpoint_v1",
                    },
                )
            event_types = {event.type for event in record.events}
            if "task.started" not in event_types:
                record.status = "PLANNING"
                record.started_at = self._utc_now()
                self._append_event_locked(
                    record,
                    "task.started",
                    {"status": "PLANNING"},
                )
            elif record.started_at is None:
                raise AgentTaskApiError(
                    code="agent_task_checkpoint_invalid",
                    public_message="Agent Task 启动时间 checkpoint 缺失。",
                    status_code=500,
                )

        try:
            plan = record.plan
            if plan is None:
                plan = plan_agent_task(
                    AgentPlannerRequest(
                        raw_query=record.request.query,
                        explicit_company_code=self._explicit_company(
                            record.request
                        ),
                        document_types=cast(
                            tuple[Literal["10-K", "10-Q"], ...],
                            tuple(record.request.filters.document_types),
                        ),
                        as_of=record.request.filters.as_of,
                        reference_date=record.created_at.date(),
                        published_from=record.request.filters.date_from,
                        published_to=record.request.filters.date_to,
                        event_type=cast(
                            Literal["share_repurchase"] | None,
                            (
                                record.request.filters.event_types[0]
                                if record.request.filters.event_types
                                else None
                            ),
                        ),
                        benchmark=cast(
                            Literal["SPY", "XLK", "SOXX"] | None,
                            record.request.filters.benchmark,
                        ),
                        window_sessions=(
                            record.request.filters.window_sessions
                        ),
                    ),
                    agent_config=self._config,
                    retrieval_config=self._retrieval_config,
                    research_controls=self._research_controls,
                )
                with record.lock:
                    record.plan = plan
                    if self._research_controls is not None:
                        record.query_bundle = self._build_query_bundle(
                            record.request,
                            plan,
                        )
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
                            "query_bundle_fingerprint": (
                                record.query_bundle.fingerprint
                                if record.query_bundle is not None
                                else None
                            ),
                            "metadata_filter": (
                                record.query_bundle.metadata_filter
                                if record.query_bundle is not None
                                else None
                            ),
                        },
                    )
                    if record.operation == "RETRY_FAILED_STEP":
                        self._reuse_retry_checkpoints_locked(record, plan)
                    self._refresh_cancellation_locked(record)
                    if record.cancellation_requested:
                        self._finish_cancelled_locked(record)
                        return
            elif record.query_bundle is None and self._research_controls is not None:
                with record.lock:
                    record.query_bundle = self._build_query_bundle(
                        record.request,
                        plan,
                    )
                    self._repository.save(record)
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
            if error.code.startswith(
                ("agent_task_checkpoint_", "agent_task_persistence_")
            ):
                raise
            with record.lock:
                self._finish_failed_locked(
                    record,
                    code=error.code,
                    message=error.public_message,
                )
        except Exception:
            if self._external_execution:
                raise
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
        planned_ids = {call.call_id for call in plan.tool_calls}
        persisted_ids = {call.call_id for call in record.tool_calls}
        if planned_ids != persisted_ids:
            raise AgentTaskApiError(
                code="agent_task_checkpoint_invalid",
                public_message="持久化工具调用与冻结 Agent 计划不一致。",
                status_code=500,
            )
        for call in plan.tool_calls:
            with record.lock:
                existing = next(
                    (
                        candidate
                        for candidate in record.tool_calls
                        if candidate.call_id == call.call_id
                    ),
                    None,
                )
                if (
                    existing is None
                    or existing.sequence != call.sequence
                    or existing.tool_name != call.tool_name
                ):
                    raise AgentTaskApiError(
                        code="agent_task_checkpoint_invalid",
                        public_message="持久化工具调用身份发生漂移。",
                        status_code=500,
                    )
                if existing.status == "COMPLETED":
                    results[call.call_id] = self._restore_completed_tool(
                        existing
                    )
                    continue
                if existing.status in {"FAILED", "TIMED_OUT"}:
                    self._finish_failed_locked(
                        record,
                        code=existing.error_code or "agent_tool_failed",
                        message=existing.error_message or "Agent 工具执行失败。",
                    )
                    return
                if existing.status == "CANCELLED":
                    self._finish_cancelled_locked(record)
                    return
                self._refresh_cancellation_locked(record)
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
            retry_count = existing.retry_count + (
                1 if existing.status == "RUNNING" else 0
            )
            if retry_count > 2:
                with record.lock:
                    self._finish_failed_locked(
                        record,
                        code="agent_tool_retry_exhausted",
                        message="Agent 工具恢复重试次数已耗尽。",
                    )
                return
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
                            "retry_count": retry_count,
                        },
                    )
                running = AgentToolCallSnapshot(
                    call_id=call.call_id,
                    sequence=call.sequence,
                    tool_name=call.tool_name,
                    status="RUNNING",
                    arguments=arguments,
                    started_at=started_at,
                    retry_count=retry_count,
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
                    context=ToolExecutionContext(
                        results=dict(results),
                        task_id=record.task_id,
                        call_id=call.call_id,
                        retry_count=retry_count,
                        published_from=record.request.filters.date_from,
                        published_to=record.request.filters.date_to,
                        query_bundle_fingerprint=(
                            record.query_bundle.fingerprint
                            if record.query_bundle is not None
                            else None
                        ),
                    ),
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
                        retry_count=retry_count,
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
                retry_count=retry_count,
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
                self._refresh_cancellation_locked(record)
                if record.cancellation_requested:
                    self._finish_cancelled_locked(record)
                    return
        with record.lock:
            event_types = {event.type for event in record.events}
            result = record.result
            if result is None:
                record.status = "ASSEMBLING_CONTEXT"
                result = self._success_result(record, results)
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
                event_types.add("context.assembled")
            elif "context.assembled" not in event_types:
                raise AgentTaskApiError(
                    code="agent_task_checkpoint_invalid",
                    public_message="Agent 结果缺少 context checkpoint。",
                    status_code=500,
                )
            if self._answer_pipeline is None:
                if "task.completed" not in event_types:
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
            self._refresh_cancellation_locked(record)
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            answer_result = record.answer_result
            if answer_result is None and "generation.started" not in event_types:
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
        if answer_result is None:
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
                    self._refresh_cancellation_locked(record)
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
                self._refresh_cancellation_locked(record)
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
        with record.lock:
            self._refresh_cancellation_locked(record)
            if record.cancellation_requested:
                self._finish_cancelled_locked(record)
                return
            report = answer_result.validation_report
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
            resolved_citation_ids = {
                cast(str, event.payload.get("citation_id"))
                for event in record.events
                if event.type == "citation.resolved"
                and isinstance(event.payload.get("citation_id"), str)
            }
            for citation in answer_result.citations:
                if citation.citation_id in resolved_citation_ids:
                    continue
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
            if any(event.type == "answer.completed" for event in record.events):
                return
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
            if plan.benchmark is None:
                raise AgentTaskApiError(
                    code="agent_benchmark_binding_missing",
                    public_message="Agent 计划缺少行情基准。",
                    status_code=500,
                )
            return QueryMarketDataToolInput(
                symbol=company,
                benchmark=plan.benchmark,
                start_date=search.current_document_published_date
                - timedelta(
                    days=7 if self._research_controls is not None else 3
                ),
                end_date=search.current_document_published_date
                + timedelta(
                    days=45 if self._research_controls is not None else 10
                ),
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
        record: _AgentTaskRecord,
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
        market_audit: MarketQueryAudit | None = None
        if self._research_controls is not None:
            if self._market_query_audits is None:
                raise AgentTaskApiError(
                    code="agent_market_query_audit_unavailable",
                    public_message="SQL 行情查询缺少审计仓库。",
                    status_code=500,
                    trace_id=record.trace_id,
                )
            market_audit = self._market_query_audits.latest_audit(
                task_id=record.task_id,
                call_id="call_03_query_market_data",
            )
            if market_audit is None or market_audit.status != "COMPLETED":
                raise AgentTaskApiError(
                    code="agent_market_query_audit_missing",
                    public_message="SQL 行情查询缺少成功审计记录。",
                    status_code=500,
                    trace_id=record.trace_id,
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
            symbol_start_price=calculation.symbol_start_price,
            symbol_end_price=calculation.symbol_end_price,
            benchmark_start_price=calculation.benchmark_start_price,
            benchmark_end_price=calculation.benchmark_end_price,
            adjustment_type="adjusted_close",
            formula=calculation.formula,
            missing_session_policy=(
                self._research_controls.market_sql.missing_session_policy
                if self._research_controls is not None
                else None
            ),
            market_series=self._market_series(
                market,
                calculation,
            ),
            market_query=(
                MarketQueryAuditDetail(
                    audit_id=market_audit.audit_id,
                    query_template_id=cast(
                        Literal["aligned_adjusted_close_window_v1"],
                        market_audit.query_template_id,
                    ),
                    parameter_fingerprint=(
                        market_audit.parameter_fingerprint
                    ),
                    reader_role=cast(
                        Literal["alphalens_market_reader"],
                        market_audit.reader_role,
                    ),
                    transaction_read_only=True,
                    statement_timeout_milliseconds=(
                        market_audit.statement_timeout_milliseconds
                    ),
                    row_limit=market_audit.row_limit,
                    rows_returned=market_audit.rows_returned,
                    duration_milliseconds=(
                        market_audit.duration_milliseconds
                    ),
                    retry_count=market_audit.retry_count,
                )
                if market_audit is not None
                else None
            ),
            assumptions=calculation.assumptions,
            answer_generation_allowed=(self._answer_pipeline is not None),
        )

    @staticmethod
    def _market_series(
        market: QueryMarketDataToolOutput,
        calculation: CalculateEventReturnToolOutput,
    ) -> tuple[MarketEventPointDetail, ...]:
        baseline = next(
            (
                item
                for item in market.observations
                if item.date == calculation.baseline_date
            ),
            None,
        )
        if baseline is None:
            raise AgentTaskApiError(
                code="agent_market_series_baseline_missing",
                public_message="行情序列缺少计算基准交易日。",
                status_code=500,
            )
        eligible = tuple(
            item
            for item in market.observations
            if item.date >= calculation.baseline_date
        )[:21]
        points: list[MarketEventPointDetail] = []
        for index, item in enumerate(eligible):
            symbol_return = round(
                item.symbol_adjusted_close
                / baseline.symbol_adjusted_close
                - 1,
                10,
            )
            benchmark_return = round(
                item.benchmark_adjusted_close
                / baseline.benchmark_adjusted_close
                - 1,
                10,
            )
            points.append(
                MarketEventPointDetail(
                    session_index=index,
                    date=item.date,
                    phase=(
                        "BASELINE"
                        if index == 0
                        else (
                            "EVENT_WINDOW"
                            if index <= calculation.window_sessions
                            else "POST_WINDOW"
                        )
                    ),
                    symbol_adjusted_close=item.symbol_adjusted_close,
                    benchmark_adjusted_close=(
                        item.benchmark_adjusted_close
                    ),
                    symbol_cumulative_return=symbol_return,
                    benchmark_cumulative_return=benchmark_return,
                    excess_return=round(
                        symbol_return - benchmark_return,
                        10,
                    ),
                )
            )
        return tuple(points)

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
        record.error = AgentTaskErrorDetail(
            code=code,
            message=message,
            trace_id=record.trace_id,
        )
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
            operation=record.operation,
            parent_task_id=record.parent_task_id,
            root_task_id=record.root_task_id or record.task_id,
            retry_from_call_id=record.retry_from_call_id,
            submitted_filters=record.request.filters,
            query_bundle=(
                AgentQueryBundleDetail.from_core(record.query_bundle)
                if record.query_bundle is not None
                else None
            ),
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
            job=(
                AgentTaskJobDetail(
                    status=cast(
                        Literal[
                            "QUEUED",
                            "RUNNING",
                            "RETRYING",
                            "COMPLETED",
                            "FAILED",
                            "CANCELLED",
                        ],
                        record.job_status,
                    ),
                    attempts=record.job_attempts,
                    max_attempts=record.job_max_attempts,
                    recovery_count=sum(
                        event.type == "task.recovered" for event in record.events
                    ),
                )
                if record.job_status is not None
                else None
            ),
            capability_boundary=self._capabilities_locked(record),
            task_store=cast(
                Literal[
                    "process_memory_replay_v1",
                    "postgresql_job_table_v1",
                ],
                self._repository.store_id,
            ),
            limitations=(
                "The deterministic planner supports only one AAPL/NVDA "
                "Filing event-return workflow.",
                (
                    "Market data is read through one allowlisted PostgreSQL "
                    "template and a dedicated read-only role; the immutable "
                    "seed makes no runtime provider request."
                    if self._research_controls is not None
                    else "Market data is a frozen local snapshot for two "
                    "event windows; the runtime makes no provider request."
                ),
                (
                    "Task, Event, Tool, Answer, and Citation checkpoints "
                    "survive API restart through PostgreSQL; execution remains "
                    "at-least-once rather than exactly-once."
                    if self._repository.durable_restart_recovery
                    else "Task events survive refresh and SSE reconnect only "
                    "while this API process remains alive."
                ),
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
            query_bundle_normalized=(record.query_bundle is not None),
            sql_market_query_executed=(
                self._research_controls is not None
                and "query_market_data" in completed
            ),
            task_lineage_available=bool(
                record.parent_task_id
                or record.operation != "CREATE"
            ),
            failed_step_checkpoint_reuse=any(
                event.type == "tool.reused" for event in record.events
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
            durable_restart_recovery=(
                self._repository.durable_restart_recovery
            ),
            production_approved=False,
        )

    def _append_event_locked(
        self,
        record: _AgentTaskRecord,
        event_type: AgentEventType,
        payload: dict[str, JsonValue],
        *,
        checkpoint: bool = True,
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
        if checkpoint:
            self._repository.save(record)

    def _refresh_cancellation_locked(self, record: _AgentTaskRecord) -> None:
        if self._repository.cancellation_requested(record.task_id):
            record.cancellation_requested = True

    @staticmethod
    def _restore_completed_tool(
        call: AgentToolCallSnapshot,
    ) -> ToolOutput:
        if call.result is None:
            raise AgentTaskApiError(
                code="agent_task_checkpoint_invalid",
                public_message="已完成工具 checkpoint 缺少结果。",
                status_code=500,
            )
        input_models = {
            "search_documents": SearchDocumentsToolInput,
            "inspect_document_artifact": InspectDocumentArtifactToolInput,
            "query_market_data": QueryMarketDataToolInput,
            "calculate_event_return": CalculateEventReturnToolInput,
        }
        output_models = {
            "search_documents": SearchDocumentsToolOutput,
            "inspect_document_artifact": InspectDocumentArtifactToolOutput,
            "query_market_data": QueryMarketDataToolOutput,
            "calculate_event_return": CalculateEventReturnToolOutput,
        }
        try:
            input_models[call.tool_name].model_validate(call.arguments)
            return output_models[call.tool_name].model_validate(call.result)
        except ValueError as error:
            raise AgentTaskApiError(
                code="agent_task_checkpoint_invalid",
                public_message="已完成工具 checkpoint 未通过类型校验。",
                status_code=500,
            ) from error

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

    def _build_query_bundle(
        self,
        request: AgentTaskCreateRequest,
        plan: AgentPlan,
    ) -> NormalizedQueryBundle:
        controls = self._research_controls
        if controls is None:
            raise RuntimeError("M18 QueryBundle requires Research Controls")
        filters = request.filters
        query_upper = request.query.upper()
        event_types = cast(
            tuple[Literal["share_repurchase"], ...],
            tuple(filters.event_types),
        ) or (
            ("share_repurchase",) if plan.company_code is not None else ()
        )
        field_sources: dict[
            str,
            Literal["query", "filter", "default", "router"],
        ] = {
            "company_code": "filter" if filters.company_codes else "router",
            "date_range": (
                "filter"
                if filters.date_from is not None or filters.date_to is not None
                else "router"
            ),
            "as_of": "filter" if filters.as_of is not None else "query",
            "event_types": "filter" if filters.event_types else "router",
            "document_types": (
                "filter" if filters.document_types else "router"
            ),
            "benchmark": (
                "filter"
                if filters.benchmark is not None
                else (
                    "query"
                    if plan.benchmark is not None
                    and plan.benchmark in query_upper
                    else "default"
                )
            ),
            "window_sessions": (
                "filter"
                if filters.window_sessions is not None
                else (
                    "query"
                    if _query_mentions_event_window(request.query)
                    else "default"
                )
            ),
        }
        metadata_filter: dict[str, JsonValue] = {
            "company_codes": (
                [plan.company_code] if plan.company_code is not None else []
            ),
            "published_from": (
                filters.date_from.isoformat()
                if filters.date_from is not None
                else None
            ),
            "published_to": (
                filters.date_to.isoformat()
                if filters.date_to is not None
                else None
            ),
            "as_of": (
                plan.event_as_of.isoformat()
                if plan.event_as_of is not None
                else None
            ),
            "event_types": list(event_types),
            "document_types": list(plan.document_types),
            "applicable_document_scope": (
                "temporal_service_resolved_before_retrieval"
            ),
        }
        warnings = tuple(
            warning
            for warning, active in (
                (
                    "No explicit publish-date range; As-Of and Temporal Service define the scope.",
                    filters.date_from is None and filters.date_to is None,
                ),
                (
                    "Benchmark defaulted from the company policy.",
                    field_sources["benchmark"] == "default",
                ),
                (
                    "Event window defaulted from the M18 control Config.",
                    field_sources["window_sessions"] == "default",
                ),
            )
            if active
        )
        return NormalizedQueryBundle(
            schema_version="1.0",
            config_version=controls.config_version,
            config_fingerprint=controls.fingerprint,
            raw_query=request.query,
            company_code=plan.company_code,
            date_from=filters.date_from,
            date_to=filters.date_to,
            as_of=plan.event_as_of,
            event_types=event_types,
            document_types=plan.document_types,
            benchmark=plan.benchmark,
            window_sessions=plan.window_sessions,
            route=plan.route,
            metadata_filter=metadata_filter,
            field_sources=field_sources,
            warnings=warnings,
        )

    def _reuse_retry_checkpoints_locked(
        self,
        record: _AgentTaskRecord,
        plan: AgentPlan,
    ) -> None:
        if record.parent_task_id is None or record.retry_from_call_id is None:
            raise AgentTaskApiError(
                code="agent_retry_lineage_invalid",
                public_message="失败步骤重试缺少来源任务或工具身份。",
                status_code=500,
                trace_id=record.trace_id,
            )
        source = self._repository.get(record.parent_task_id)
        with source.lock:
            if source.plan is None or source.plan.fingerprint != plan.fingerprint:
                raise AgentTaskApiError(
                    code="agent_retry_plan_drift",
                    public_message="来源任务计划已漂移，请改为重新运行整个任务。",
                    status_code=409,
                    trace_id=record.trace_id,
                )
            target = next(
                (
                    call
                    for call in plan.tool_calls
                    if call.call_id == record.retry_from_call_id
                ),
                None,
            )
            if target is None:
                raise AgentTaskApiError(
                    code="agent_retry_target_invalid",
                    public_message="失败步骤不属于当前冻结计划。",
                    status_code=409,
                    trace_id=record.trace_id,
                )
            for planned in plan.tool_calls:
                if planned.sequence >= target.sequence:
                    break
                prior = next(
                    (
                        call
                        for call in source.tool_calls
                        if call.call_id == planned.call_id
                    ),
                    None,
                )
                if prior is None or prior.status != "COMPLETED":
                    raise AgentTaskApiError(
                        code="agent_retry_checkpoint_incomplete",
                        public_message="失败步骤之前存在未完成 checkpoint，无法安全复用。",
                        status_code=409,
                        trace_id=record.trace_id,
                    )
                self._restore_completed_tool(prior)
                self._replace_tool_call_locked(record, prior)
                self._append_event_locked(
                    record,
                    "tool.reused",
                    {
                        "source_task_id": source.task_id,
                        "retry_from_call_id": record.retry_from_call_id,
                        "tool_call": AgentToolCallDetail.from_core(
                            prior
                        ).model_dump(mode="json", by_alias=True),
                    },
                )

    def _validate_research_filters(
        self,
        request: AgentTaskCreateRequest,
    ) -> None:
        if not request.query.strip():
            raise AgentTaskApiError(
                code="agent_query_empty",
                public_message="研究问题不能为空。",
                status_code=422,
            )
        company = self._explicit_company(request)
        controls = self._research_controls
        if controls is None:
            return
        policy = controls.filters
        for value in (
            request.filters.date_from,
            request.filters.date_to,
            request.filters.as_of,
        ):
            if value is not None and not (
                policy.minimum_date <= value <= policy.maximum_date
            ):
                raise AgentTaskApiError(
                    code="agent_date_filter_out_of_range",
                    public_message=(
                        "日期筛选超出当前公开语料的受控范围。"
                    ),
                    status_code=422,
                )
        if (
            request.filters.date_from is not None
            and request.filters.date_to is not None
            and (
                request.filters.date_to - request.filters.date_from
            ).days
            > policy.maximum_date_span_days
        ):
            raise AgentTaskApiError(
                code="agent_date_filter_span_exceeded",
                public_message="日期筛选跨度超过受控上限。",
                status_code=422,
            )
        if any(
            value not in policy.allowed_event_types
            for value in request.filters.event_types
        ):
            raise AgentTaskApiError(
                code="agent_event_filter_not_supported",
                public_message="当前只支持股票回购事件筛选。",
                status_code=422,
            )
        if any(
            value not in policy.allowed_document_types
            for value in request.filters.document_types
        ):
            raise AgentTaskApiError(
                code="agent_document_filter_not_supported",
                public_message="当前只支持 10-K 与 10-Q 文档筛选。",
                status_code=422,
            )
        if (
            request.filters.window_sessions is not None
            and not (
                policy.custom_window_minimum
                <= request.filters.window_sessions
                <= policy.custom_window_maximum
            )
        ):
            raise AgentTaskApiError(
                code="agent_window_filter_out_of_range",
                public_message="事件窗口必须在 1-20 个交易日之间。",
                status_code=422,
            )
        if company is not None and request.filters.benchmark is not None:
            benchmark_policy = policy.benchmark_policy(company)
            if request.filters.benchmark not in benchmark_policy.allowed_benchmarks:
                raise AgentTaskApiError(
                    code="agent_benchmark_filter_not_supported",
                    public_message=(
                        f"{company} 不支持所选行情基准。"
                    ),
                    status_code=422,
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


def _job_id(task_id: str) -> str:
    return f"job_{task_id.removeprefix('task_')}"


def _normalize_idempotency_key(value: str | None) -> str | None:
    if value is None:
        return None
    if (
        value != value.strip()
        or len(value) < 8
        or len(value) > 120
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", value) is None
    ):
        raise AgentTaskApiError(
            code="agent_idempotency_key_invalid",
            public_message=(
                "Idempotency-Key 必须是 8-120 位安全 ASCII 标识符。"
            ),
            status_code=422,
        )
    return value


def _in_memory_summary(record: _AgentTaskRecord) -> AgentTaskSummaryDetail:
    if record.status == "QUEUED":
        job_status = "QUEUED"
    elif record.status == "FAILED":
        job_status = "FAILED"
    elif record.status == "CANCELLED":
        job_status = "CANCELLED"
    elif record.status in {"COMPLETED", "PARTIAL"}:
        job_status = "COMPLETED"
    else:
        job_status = "RUNNING"
    return AgentTaskSummaryDetail(
        task_id=record.task_id,
        trace_id=record.trace_id,
        query=record.request.query,
        status=record.status,
        created_at=record.created_at,
        completed_at=record.completed_at,
        latest_sequence=record.events[-1].sequence,
        job_status=cast(
            Literal[
                "QUEUED",
                "RUNNING",
                "RETRYING",
                "COMPLETED",
                "FAILED",
                "CANCELLED",
            ],
            job_status,
        ),
        attempts=1 if record.started_at is not None else 0,
        max_attempts=1,
        operation=record.operation,
        parent_task_id=record.parent_task_id,
        root_task_id=record.root_task_id or record.task_id,
        retry_from_call_id=record.retry_from_call_id,
        submitted_filters=record.request.filters,
        query_bundle=(
            AgentQueryBundleDetail.from_core(record.query_bundle)
            if record.query_bundle is not None
            else None
        ),
        outcome=(record.result.outcome if record.result is not None else None),
        error_code=(record.error.code if record.error is not None else None),
    )


def _answer_runtime_payload(
    value: AnswerPipelineResult,
) -> dict[str, JsonValue]:
    return {
        "schema_version": value.schema_version,
        "accepted": value.accepted,
        "provider_id": value.provider_id,
        "model_called": value.model_called,
        "runtime_network_access": value.runtime_network_access,
        "unvalidated_answer_delta_emitted": (
            value.unvalidated_answer_delta_emitted
        ),
        "input_fingerprint": value.input_fingerprint,
        "candidate_fingerprint": value.candidate_fingerprint,
    }


def _record_from_persisted(value: PersistedTask) -> _AgentTaskRecord:
    if not value.events or value.latest_event_sequence != value.events[-1].sequence:
        raise ValueError("persisted Task Event sequence projection drifted")
    answer_result: AnswerPipelineResult | None = None
    if value.answer_runtime_payload is not None:
        if value.validation_payload is None:
            raise ValueError("persisted Answer runtime lacks validation")
        runtime = value.answer_runtime_payload
        answer_result = AnswerPipelineResult.model_validate(
            {
                "schema_version": runtime.get("schema_version"),
                "accepted": runtime.get("accepted"),
                "provider_id": runtime.get("provider_id"),
                "model_called": runtime.get("model_called"),
                "runtime_network_access": runtime.get(
                    "runtime_network_access"
                ),
                "unvalidated_answer_delta_emitted": runtime.get(
                    "unvalidated_answer_delta_emitted"
                ),
                "input_fingerprint": runtime.get("input_fingerprint"),
                "candidate_fingerprint": runtime.get(
                    "candidate_fingerprint"
                ),
                "validation_report": AnswerValidationReport.model_validate(
                    value.validation_payload
                ),
                "answer": (
                    ResearchAnswer.model_validate(value.answer_payload)
                    if value.answer_payload is not None
                    else None
                ),
                "citations": tuple(
                    ResolvedAnswerCitation.model_validate(item)
                    for item in (value.citations_payload or [])
                ),
            }
        )
    elif any(
        payload is not None
        for payload in (
            value.answer_payload,
            value.citations_payload,
            value.validation_payload,
        )
    ):
        raise ValueError("persisted Answer projection is incomplete")
    return _AgentTaskRecord(
        task_id=value.task_id,
        trace_id=value.trace_id,
        request=AgentTaskCreateRequest.model_validate(value.request_payload),
        created_at=value.created_at,
        operation=cast(TaskOperation, value.operation),
        parent_task_id=value.parent_task_id,
        root_task_id=value.root_task_id,
        retry_from_call_id=value.retry_from_call_id,
        query_bundle=(
            NormalizedQueryBundle.model_validate(value.query_bundle_payload)
            if value.query_bundle_payload is not None
            else None
        ),
        status=cast(AgentTaskStatus, value.status),
        started_at=value.started_at,
        completed_at=value.completed_at,
        plan=(
            AgentPlan.model_validate(value.plan_payload)
            if value.plan_payload is not None
            else None
        ),
        tool_calls=list(value.tool_calls),
        events=list(value.events),
        result=(
            AgentTaskResultDetail.model_validate(value.result_payload)
            if value.result_payload is not None
            else None
        ),
        answer_result=answer_result,
        error=(
            AgentTaskErrorDetail.model_validate(value.error_payload)
            if value.error_payload is not None
            else None
        ),
        cancellation_requested=value.cancellation_requested,
    )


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


def _query_mentions_event_window(query: str) -> bool:
    folded = query.casefold()
    return bool(
        re.search(
            r"(?:[1-9][0-9]*\s*个?交易日|"
            r"(?:next|following|for)\s+[1-9][0-9]*\s+trading days?|"
            r"[1-9][0-9]*\s*[- ]day event window)",
            folded,
        )
        or any(
            label in query
            for label in (
                "一个交易日",
                "两个交易日",
                "三个交易日",
                "五个交易日",
                "十个交易日",
                "二十个交易日",
            )
        )
    )
