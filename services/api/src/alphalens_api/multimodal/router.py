"""REST routes for selective multimodal Evidence."""

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.multimodal.schemas import (
    MultimodalEvaluationFoundationDetail,
    MultimodalQueryRequest,
    MultimodalQueryResponse,
)
from alphalens_api.multimodal.service import (
    MultimodalApiError,
    MultimodalRangeError,
    SelectiveMultimodalService,
)


def create_multimodal_router(service: SelectiveMultimodalService) -> APIRouter:
    """Bind the bounded M20 query, asset, and Eval endpoints."""

    router = APIRouter(tags=["multimodal"])

    def query_multimodal(request: MultimodalQueryRequest) -> MultimodalQueryResponse:
        try:
            return service.query(request)
        except MultimodalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.public_message},
            ) from error

    def get_artifact_content(
        artifact_id: str,
        range_header: str | None = Header(default=None, alias="Range"),
    ) -> StreamingResponse:
        try:
            content = service.open_artifact_content(artifact_id, range_header)
        except MultimodalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.public_message},
            ) from error
        except MultimodalRangeError as error:
            raise HTTPException(
                status_code=416,
                detail={"code": error.code, "message": error.message},
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes */{error.total_size}",
                },
            ) from error

        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Disposition": (f'inline; filename="{content.artifact_id}.png"'),
            "Content-Length": str(content.content_length),
            "ETag": f'"sha256-{content.asset_sha256}"',
            "X-Content-Type-Options": "nosniff",
        }
        if content.status_code == 206:
            headers["Content-Range"] = (
                f"bytes {content.range_start}-{content.range_end}/{content.total_size}"
            )
        return StreamingResponse(
            content.body,
            status_code=content.status_code,
            media_type="image/png",
            headers=headers,
        )

    def get_multimodal_foundation() -> MultimodalEvaluationFoundationDetail:
        try:
            return service.get_evaluation_foundation()
        except MultimodalApiError as error:
            raise HTTPException(
                status_code=error.status_code,
                detail={"code": error.code, "message": error.public_message},
            ) from error

    router.add_api_route(
        "/multimodal/query",
        query_multimodal,
        methods=["POST"],
        response_model=MultimodalQueryResponse,
        responses={
            422: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/multimodal/artifacts/{artifact_id}/content",
        get_artifact_content,
        methods=["GET"],
        response_class=StreamingResponse,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
            416: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/evaluations/multimodal/foundation",
        get_multimodal_foundation,
        methods=["GET"],
        response_model=MultimodalEvaluationFoundationDetail,
        responses={500: {"model": ApiErrorResponse}},
    )
    return router
