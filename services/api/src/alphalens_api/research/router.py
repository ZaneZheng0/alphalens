"""Unified fixture and M14 Agent research-task routes."""

import asyncio
import json
from collections.abc import AsyncIterator
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import Field

from alphalens_api.agent.schemas import (
    AgentCancelResponse,
    AgentTaskCreatedResponse,
    AgentTaskCreateRequest,
    AgentTaskHistoryResponse,
    AgentTaskSnapshot,
)
from alphalens_api.agent.service import AgentTaskApiError, AgentTaskService
from alphalens_api.research.fixture import (
    SUPPORTED_QUERY,
    TASK_ID,
    FixtureNotFoundError,
    FixtureRequestError,
    FixtureResearchService,
)
from alphalens_api.research.schemas import (
    ApiErrorResponse,
    CitationDetail,
    ResearchTaskCreatedResponse,
    ResearchTaskCreateRequest,
    ResearchTaskSnapshot,
)

ResearchTaskCreatePayload = Annotated[
    ResearchTaskCreateRequest | AgentTaskCreateRequest,
    Field(discriminator="mode"),
]
ResearchTaskCreatedPayload = (
    ResearchTaskCreatedResponse | AgentTaskCreatedResponse
)
ResearchTaskSnapshotPayload = ResearchTaskSnapshot | AgentTaskSnapshot


def create_research_router(
    fixture_service: FixtureResearchService,
    agent_service: AgentTaskService,
) -> APIRouter:
    """Bind deterministic fixture and Agent runtime to one task namespace."""

    router = APIRouter(tags=["research"])

    def create_research_task(
        request: ResearchTaskCreatePayload,
        idempotency_key: Annotated[
            str | None,
            Header(alias="Idempotency-Key"),
        ] = None,
    ) -> ResearchTaskCreatedPayload:
        """Create a fixture result or one bounded asynchronous Agent task."""

        if isinstance(request, AgentTaskCreateRequest):
            try:
                return agent_service.create_task(
                    request,
                    idempotency_key=idempotency_key,
                )
            except AgentTaskApiError as error:
                raise _agent_http_error(error) from error
        try:
            return fixture_service.create_task(request)
        except FixtureRequestError as error:
            raise HTTPException(
                status_code=422,
                detail={
                    "code": error.code,
                    "message": error.message,
                    "supportedQuery": SUPPORTED_QUERY,
                },
            ) from error

    def get_research_task(task_id: str) -> ResearchTaskSnapshotPayload:
        """Return the fixture or Agent task snapshot."""

        if task_id != TASK_ID and _looks_like_agent_task_id(task_id):
            try:
                return agent_service.get_task(task_id)
            except AgentTaskApiError as error:
                raise _agent_http_error(error) from error
        try:
            return fixture_service.get_task(task_id)
        except FixtureNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={"code": error.code, "message": error.message},
            ) from error

    def list_agent_tasks(
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> AgentTaskHistoryResponse:
        """Return a bounded durable Agent Task history."""

        try:
            return agent_service.list_tasks(limit=limit)
        except AgentTaskApiError as error:
            raise _agent_http_error(error) from error

    async def stream_research_task_events(
        task_id: str,
        http_request: Request,
        after_sequence: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[
            str | None,
            Header(alias="Last-Event-ID"),
        ] = None,
    ) -> StreamingResponse:
        """Replay durable events and then follow the current Task."""

        try:
            cursor = agent_service.resolve_event_cursor(
                task_id,
                after_sequence=after_sequence,
                last_event_id=last_event_id,
            )
        except AgentTaskApiError as error:
            raise _agent_http_error(error) from error

        async def event_stream() -> AsyncIterator[str]:
            current = cursor
            last_heartbeat = monotonic()
            yield "retry: 1000\n\n"
            while True:
                try:
                    events = agent_service.get_events_after(
                        task_id,
                        after_sequence=current,
                    )
                except AgentTaskApiError:
                    return
                for event in events:
                    current = event.sequence
                    payload = json.dumps(
                        event.model_dump(mode="json", by_alias=True),
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                    yield (
                        f"id: {event.event_id}\n"
                        f"event: {event.type}\n"
                        f"data: {payload}\n\n"
                    )
                    last_heartbeat = monotonic()
                if agent_service.is_terminal(task_id):
                    return
                if await http_request.is_disconnected():
                    return
                now = monotonic()
                if (
                    now - last_heartbeat
                    >= agent_service.config.sse.heartbeat_seconds
                ):
                    yield f": heartbeat sequence={current}\n\n"
                    last_heartbeat = now
                await asyncio.sleep(0.1)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )

    def cancel_research_task(task_id: str) -> AgentCancelResponse:
        """Request cooperative cancellation for an Agent task."""

        try:
            return agent_service.cancel_task(task_id)
        except AgentTaskApiError as error:
            raise _agent_http_error(error) from error

    def rerun_research_task(
        task_id: str,
        idempotency_key: Annotated[
            str | None,
            Header(alias="Idempotency-Key"),
        ] = None,
    ) -> AgentTaskCreatedResponse:
        """Create a distinct durable Task from a terminal Task request."""

        try:
            return agent_service.rerun_task(
                task_id,
                idempotency_key=idempotency_key,
            )
        except AgentTaskApiError as error:
            raise _agent_http_error(error) from error

    def retry_research_task_step(
        task_id: str,
        idempotency_key: Annotated[
            str | None,
            Header(alias="Idempotency-Key"),
        ] = None,
    ) -> AgentTaskCreatedResponse:
        """Create a child Task that resumes from one failed Tool step."""

        try:
            return agent_service.retry_failed_step(
                task_id,
                idempotency_key=idempotency_key,
            )
        except AgentTaskApiError as error:
            raise _agent_http_error(error) from error

    def get_citation(citation_id: str) -> CitationDetail:
        """Resolve a server-owned fixture citation."""

        try:
            return fixture_service.get_citation(citation_id)
        except FixtureNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={"code": error.code, "message": error.message},
            ) from error

    router.add_api_route(
        "/research/tasks",
        create_research_task,
        methods=["POST"],
        response_model=ResearchTaskCreatedPayload,
        status_code=201,
        responses={422: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/research/tasks/history",
        list_agent_tasks,
        methods=["GET"],
        response_model=AgentTaskHistoryResponse,
        responses={500: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/research/tasks/{task_id}",
        get_research_task,
        methods=["GET"],
        response_model=ResearchTaskSnapshotPayload,
        responses={404: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/research/tasks/{task_id}/events",
        stream_research_task_events,
        methods=["GET"],
        response_class=StreamingResponse,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
            422: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/research/tasks/{task_id}/cancel",
        cancel_research_task,
        methods=["POST"],
        response_model=AgentCancelResponse,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/research/tasks/{task_id}/rerun",
        rerun_research_task,
        methods=["POST"],
        response_model=AgentTaskCreatedResponse,
        status_code=201,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/research/tasks/{task_id}/retry-failed-step",
        retry_research_task_step,
        methods=["POST"],
        response_model=AgentTaskCreatedResponse,
        status_code=201,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/citations/{citation_id}",
        get_citation,
        methods=["GET"],
        response_model=CitationDetail,
        responses={404: {"model": ApiErrorResponse}},
    )
    return router


def _agent_http_error(error: AgentTaskApiError) -> HTTPException:
    return HTTPException(
        status_code=error.status_code,
        detail={
            "code": error.code,
            "message": error.public_message,
            "traceId": error.trace_id,
        },
    )


def _looks_like_agent_task_id(task_id: str) -> bool:
    return (
        len(task_id) == 37
        and task_id.startswith("task_")
        and all(character in "0123456789abcdef" for character in task_id[5:])
    )
