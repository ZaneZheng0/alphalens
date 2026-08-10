"""REST route for the committed retrieval Eval foundation."""

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.evaluations.schemas import (
    EmbeddingSelectionFoundationDetail,
    RetrievalEvalFoundationDetail,
)
from alphalens_api.evaluations.service import (
    EmbeddingSelectionFoundationIntegrityError,
    EmbeddingSelectionFoundationService,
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


def create_embedding_selection_router(
    service: EmbeddingSelectionFoundationService,
) -> APIRouter:
    """Bind the cross-validated M8 selection projection."""

    router = APIRouter(tags=["evaluations"])

    def get_embedding_selection_foundation(
    ) -> EmbeddingSelectionFoundationDetail:
        try:
            return service.get_foundation()
        except EmbeddingSelectionFoundationIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": error.code,
                    "message": error.public_message,
                },
            ) from error

    router.add_api_route(
        "/evaluations/embedding-selection/foundation",
        get_embedding_selection_foundation,
        methods=["GET"],
        response_model=EmbeddingSelectionFoundationDetail,
        responses={500: {"model": ApiErrorResponse}},
    )
    return router
