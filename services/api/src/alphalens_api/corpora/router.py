"""REST route for the committed M7 temporal corpus foundation."""

from fastapi import APIRouter, HTTPException

from alphalens_api.corpora.schemas import TemporalCorpusFoundationDetail
from alphalens_api.corpora.service import (
    TemporalCorpusFoundationIntegrityError,
    TemporalCorpusFoundationService,
)
from alphalens_api.errors import ApiErrorResponse


def create_corpus_router(
    service: TemporalCorpusFoundationService,
) -> APIRouter:
    """Bind one read-only temporal corpus service."""

    router = APIRouter(tags=["corpora"])

    def get_temporal_foundation() -> TemporalCorpusFoundationDetail:
        try:
            return service.get_foundation()
        except TemporalCorpusFoundationIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "temporal_corpus_foundation_integrity_error",
                    "message": "时序语料、批处理报告或 held-out 数据集身份无法验证。",
                },
            ) from error

    router.add_api_route(
        "/corpora/temporal/foundation",
        get_temporal_foundation,
        methods=["GET"],
        response_model=TemporalCorpusFoundationDetail,
        responses={500: {"model": ApiErrorResponse}},
    )
    return router
