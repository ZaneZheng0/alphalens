"""REST route for the committed retrieval Eval foundation."""

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.evaluations.schemas import RetrievalEvalFoundationDetail
from alphalens_api.evaluations.service import (
    RetrievalEvalFoundationIntegrityError,
    RetrievalEvalFoundationService,
)


def create_evaluation_router(
    service: RetrievalEvalFoundationService,
) -> APIRouter:
    """Bind one read-only Eval service to the public API."""

    router = APIRouter(tags=["evaluations"])

    def get_retrieval_foundation() -> RetrievalEvalFoundationDetail:
        try:
            return service.get_foundation()
        except RetrievalEvalFoundationIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "retrieval_eval_foundation_integrity_error",
                    "message": "评测集、实验报告或候选模型门禁的身份无法验证。",
                },
            ) from error

    router.add_api_route(
        "/evaluations/retrieval/foundation",
        get_retrieval_foundation,
        methods=["GET"],
        response_model=RetrievalEvalFoundationDetail,
        responses={500: {"model": ApiErrorResponse}},
    )
    return router
