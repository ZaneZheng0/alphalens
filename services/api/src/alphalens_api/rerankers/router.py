"""REST routes for M11 reranker selection audit and frozen replay."""

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.rerankers.schemas import (
    RerankerDebugCaseDetail,
    RerankerSelectionFoundationDetail,
)
from alphalens_api.rerankers.service import (
    RerankerSelectionAuditError,
    RerankerSelectionAuditService,
)


def create_reranker_selection_router(
    service: RerankerSelectionAuditService,
) -> APIRouter:
    router = APIRouter(tags=["rerankers"])

    def get_foundation() -> RerankerSelectionFoundationDetail:
        try:
            return service.get_foundation()
        except RerankerSelectionAuditError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    def get_debug_case(case_id: str) -> RerankerDebugCaseDetail:
        try:
            return service.get_case(case_id)
        except RerankerSelectionAuditError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    router.add_api_route(
        "/evaluations/reranker-selection/foundation",
        get_foundation,
        methods=["GET"],
        response_model=RerankerSelectionFoundationDetail,
        responses={
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/reranker/debug/cases/{case_id}",
        get_debug_case,
        methods=["GET"],
        response_model=RerankerDebugCaseDetail,
        responses={
            404: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    return router
