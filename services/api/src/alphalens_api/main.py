"""FastAPI application factory."""

from alphalens_core.documents import (
    DocumentManifestCatalog,
    DocumentObjectStore,
    LocalDocumentObjectStore,
    MinioDocumentObjectStore,
)
from fastapi import APIRouter, FastAPI

from alphalens_api.documents.router import create_document_router
from alphalens_api.documents.service import DocumentService
from alphalens_api.research.fixture import FixtureResearchService
from alphalens_api.research.router import create_research_router
from alphalens_api.schemas import HealthResponse
from alphalens_api.settings import Settings, get_settings


def build_document_object_store(settings: Settings) -> DocumentObjectStore:
    if settings.object_store_backend == "local":
        return LocalDocumentObjectStore(settings.local_object_store_root)
    return MinioDocumentObjectStore(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket_name=settings.minio_document_bucket,
        secure=settings.minio_secure,
    )


def build_document_service(settings: Settings) -> DocumentService:
    return DocumentService(
        catalog=DocumentManifestCatalog(settings.manifest_directory),
        object_store=build_document_object_store(settings),
        api_prefix=settings.api_prefix,
    )


def create_health_router(settings: Settings) -> APIRouter:
    router = APIRouter()

    def liveness() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="api",
            environment=settings.environment,
        )

    def readiness() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="api",
            environment=settings.environment,
        )

    router.add_api_route(
        "/health/live",
        liveness,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["health"],
    )
    router.add_api_route(
        "/health/ready",
        readiness,
        methods=["GET"],
        response_model=HealthResponse,
        tags=["health"],
    )
    return router


def create_app(
    *,
    settings: Settings | None = None,
    document_service: DocumentService | None = None,
) -> FastAPI:
    """Create the AlphaLens API application."""

    resolved_settings = settings or get_settings()
    resolved_document_service = document_service or build_document_service(
        resolved_settings
    )
    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        docs_url=f"{resolved_settings.api_prefix}/docs",
        openapi_url=f"{resolved_settings.api_prefix}/openapi.json",
    )
    application.include_router(
        create_health_router(resolved_settings),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_document_router(resolved_document_service),
        prefix=resolved_settings.api_prefix,
    )
    application.include_router(
        create_research_router(FixtureResearchService(resolved_document_service)),
        prefix=resolved_settings.api_prefix,
    )
    return application


app = create_app()
