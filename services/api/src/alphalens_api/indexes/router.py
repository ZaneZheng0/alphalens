"""REST route for the selected-Qwen corpus index foundation."""

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.indexes.schemas import IndexFoundationDetail
from alphalens_api.indexes.service import (
    IndexFoundationAuditError,
    IndexFoundationAuditService,
)


def create_index_foundation_router(
    service: IndexFoundationAuditService,
) -> APIRouter:
    router = APIRouter(tags=["indexes"])

    def get_index_foundation() -> IndexFoundationDetail:
        try:
            return service.get_foundation()
        except IndexFoundationAuditError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    router.add_api_route(
        "/indexes/foundation",
        get_index_foundation,
        methods=["GET"],
        response_model=IndexFoundationDetail,
        responses={
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    return router
