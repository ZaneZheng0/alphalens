"""REST routes for frozen retrieval audit and controlled online execution."""

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.retrieval.online_schemas import (
    ControlledQueryRequest,
    ControlledRetrievalResponse,
)
from alphalens_api.retrieval.online_service import (
    ControlledOnlineRetrievalService,
    ControlledRetrievalApiError,
)
from alphalens_api.retrieval.schemas import (
    HybridRetrievalFoundationDetail,
    RetrievalDebugCaseDetail,
)
from alphalens_api.retrieval.service import (
    HybridRetrievalAuditError,
    HybridRetrievalAuditService,
)


def create_hybrid_retrieval_router(
    service: HybridRetrievalAuditService,
) -> APIRouter:
    router = APIRouter(tags=["retrieval"])

    def get_foundation() -> HybridRetrievalFoundationDetail:
        try:
            return service.get_foundation()
        except HybridRetrievalAuditError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    def get_debug_case(case_id: str) -> RetrievalDebugCaseDetail:
        try:
            return service.get_case(case_id)
        except HybridRetrievalAuditError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    router.add_api_route(
        "/evaluations/retrieval/hybrid/foundation",
        get_foundation,
        methods=["GET"],
        response_model=HybridRetrievalFoundationDetail,
        responses={
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/retrieval/debug/cases/{case_id}",
        get_debug_case,
        methods=["GET"],
        response_model=RetrievalDebugCaseDetail,
        responses={
            404: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    return router


def create_controlled_retrieval_router(
    service: ControlledOnlineRetrievalService,
) -> APIRouter:
    router = APIRouter(tags=["retrieval"])

    def query_retrieval(
        request: ControlledQueryRequest,
    ) -> ControlledRetrievalResponse:
        try:
            return service.query(request)
        except ControlledRetrievalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    router.add_api_route(
        "/retrieval/query",
        query_retrieval,
        methods=["POST"],
        response_model=ControlledRetrievalResponse,
        responses={
            422: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
            503: {"model": ApiErrorResponse},
        },
    )
    return router
