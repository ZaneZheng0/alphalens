"""FastAPI application factory."""

from fastapi import APIRouter, FastAPI

from alphalens_api.research.router import router as research_router
from alphalens_api.schemas import HealthResponse
from alphalens_api.settings import get_settings

health_router = APIRouter()


@health_router.get("/health/live", response_model=HealthResponse, tags=["health"])
def liveness() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="api",
        environment=settings.environment,
    )


@health_router.get("/health/ready", response_model=HealthResponse, tags=["health"])
def readiness() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service="api",
        environment=settings.environment,
    )


def create_app() -> FastAPI:
    """Create the AlphaLens API application."""

    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url=f"{settings.api_prefix}/docs",
        openapi_url=f"{settings.api_prefix}/openapi.json",
    )
    application.include_router(health_router, prefix=settings.api_prefix)
    application.include_router(research_router, prefix=settings.api_prefix)
    return application


app = create_app()
