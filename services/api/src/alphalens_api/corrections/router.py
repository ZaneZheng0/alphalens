"""REST routes for correction-aware Temporal RAG."""

from fastapi import APIRouter, HTTPException

from alphalens_api.corrections.schemas import (
    CorrectionEvaluationFoundationDetail,
    CorrectionQueryRequest,
    CorrectionQueryResponse,
)
from alphalens_api.corrections.service import (
    CorrectionTemporalApiError,
    CorrectionTemporalService,
)
from alphalens_api.errors import ApiErrorResponse


def create_correction_router(service: CorrectionTemporalService) -> APIRouter:
    """Bind the bounded M19 query and evaluation endpoints."""

    router = APIRouter(tags=["corrections"])

    def query_correction(request: CorrectionQueryRequest) -> CorrectionQueryResponse:
        try:
            return service.query(request)
        except CorrectionTemporalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.public_message},
            ) from error

    def get_correction_foundation() -> CorrectionEvaluationFoundationDetail:
        try:
            return service.get_evaluation_foundation()
        except CorrectionTemporalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.public_message},
            ) from error

    router.add_api_route(
        "/temporal/corrections/query",
        query_correction,
        methods=["POST"],
        response_model=CorrectionQueryResponse,
        responses={
            422: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/evaluations/corrections/foundation",
        get_correction_foundation,
        methods=["GET"],
        response_model=CorrectionEvaluationFoundationDetail,
        responses={500: {"model": ApiErrorResponse}},
    )
    return router
