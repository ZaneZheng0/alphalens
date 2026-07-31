"""FastAPI routes for the deterministic M1 research fixture."""

from fastapi import APIRouter, HTTPException

from alphalens_api.research.fixture import (
    SUPPORTED_QUERY,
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


def create_research_router(fixture_service: FixtureResearchService) -> APIRouter:
    """Bind research fixture routes to the shared document foundation."""

    router = APIRouter(tags=["research"])

    def create_research_task(
        request: ResearchTaskCreateRequest,
    ) -> ResearchTaskCreatedResponse:
        """Execute the only supported M1 public-document fixture."""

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

    def get_research_task(task_id: str) -> ResearchTaskSnapshot:
        """Return the completed fixture task snapshot."""

        try:
            return fixture_service.get_task(task_id)
        except FixtureNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={"code": error.code, "message": error.message},
            ) from error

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
        response_model=ResearchTaskCreatedResponse,
        status_code=201,
        responses={422: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/research/tasks/{task_id}",
        get_research_task,
        methods=["GET"],
        response_model=ResearchTaskSnapshot,
        responses={404: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/citations/{citation_id}",
        get_citation,
        methods=["GET"],
        response_model=CitationDetail,
        responses={404: {"model": ApiErrorResponse}},
    )
    return router
