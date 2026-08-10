"""REST routes for the complete M21 final foundation."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.final_foundation.schemas import (
    FinalCorpusFoundationDetail,
    FinalEvaluationFoundationDetail,
)
from alphalens_api.final_foundation.service import (
    FinalFoundationArtifactError,
    FinalFoundationLiveStateDrift,
    FinalFoundationSearchUnavailable,
    FinalFoundationService,
)


def create_final_foundation_router(service: FinalFoundationService) -> APIRouter:
    router = APIRouter(tags=["final-foundation"])

    def corpus_foundation() -> FinalCorpusFoundationDetail:
        return _execute(service.get_corpus_foundation)

    def evaluation_foundation() -> FinalEvaluationFoundationDetail:
        return _execute(service.get_evaluation_foundation)

    router.add_api_route(
        "/corpora/final/foundation",
        corpus_foundation,
        methods=["GET"],
        response_model=FinalCorpusFoundationDetail,
        responses={500: {"model": ApiErrorResponse}, 503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/evaluations/final/foundation",
        evaluation_foundation,
        methods=["GET"],
        response_model=FinalEvaluationFoundationDetail,
        responses={500: {"model": ApiErrorResponse}, 503: {"model": ApiErrorResponse}},
    )
    return router


def _execute[DetailT](operation: Callable[[], DetailT]) -> DetailT:
    try:
        return operation()
    except FinalFoundationSearchUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "final_foundation_search_unavailable",
                "message": "最终语料索引当前不可用。",
            },
        ) from error
    except FinalFoundationLiveStateDrift as error:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "final_foundation_live_state_drift",
                "message": "最终索引实时状态与冻结报告不一致。",
            },
        ) from error
    except FinalFoundationArtifactError as error:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "final_foundation_artifact_error",
                "message": "最终语料、数据集、行情或索引身份无法验证。",
            },
        ) from error
