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

router = APIRouter(tags=["research"])
fixture_service = FixtureResearchService()


@router.post(
    "/research/tasks",
    response_model=ResearchTaskCreatedResponse,
    status_code=201,
    responses={422: {"model": ApiErrorResponse}},
)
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


@router.get(
    "/research/tasks/{task_id}",
    response_model=ResearchTaskSnapshot,
    responses={404: {"model": ApiErrorResponse}},
)
def get_research_task(task_id: str) -> ResearchTaskSnapshot:
    """Return the completed fixture task snapshot."""

    try:
        return fixture_service.get_task(task_id)
    except FixtureNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail={"code": error.code, "message": error.message},
        ) from error


@router.get(
    "/citations/{citation_id}",
    response_model=CitationDetail,
    responses={404: {"model": ApiErrorResponse}},
)
def get_citation(citation_id: str) -> CitationDetail:
    """Resolve a server-owned fixture citation."""

    try:
        return fixture_service.get_citation(citation_id)
    except FixtureNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail={"code": error.code, "message": error.message},
        ) from error
