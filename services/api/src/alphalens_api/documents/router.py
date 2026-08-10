"""REST routes for manifest-backed document metadata and content."""

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse

from alphalens_api.documents.chunking import (
    DocumentChunkIntegrityError,
    DocumentChunkService,
)
from alphalens_api.documents.indexing import (
    DocumentIndexIntegrityError,
    DocumentIndexService,
)
from alphalens_api.documents.parsing import (
    DocumentParseIntegrityError,
    DocumentParseService,
)
from alphalens_api.documents.schemas import (
    DocumentChunkDetail,
    DocumentDetail,
    DocumentIndexDetail,
    DocumentParseDetail,
)
from alphalens_api.documents.service import (
    DocumentContentUnavailableError,
    DocumentNotFoundError,
    DocumentRangeError,
    DocumentService,
)
from alphalens_api.errors import ApiErrorResponse


def create_document_router(
    service: DocumentService,
    parse_service: DocumentParseService,
    chunk_service: DocumentChunkService,
    index_service: DocumentIndexService,
) -> APIRouter:
    """Bind document routes to one configured service instance."""

    router = APIRouter(tags=["documents"])

    def get_document(document_id: str) -> DocumentDetail:
        try:
            return service.get_document(document_id)
        except DocumentNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "document_not_found",
                    "message": "该文档不存在于受信任 Manifest 目录中。",
                },
            ) from error

    def get_document_content(
        document_id: str,
        range_header: str | None = Header(default=None, alias="Range"),
    ) -> StreamingResponse:
        try:
            content = service.open_content(document_id, range_header)
        except DocumentNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "document_not_found",
                    "message": "该文档不存在于受信任 Manifest 目录中。",
                },
            ) from error
        except DocumentContentUnavailableError as error:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "document_content_unavailable",
                    "message": "文档元数据存在。不可变 PDF 尚未完成受控摄入。",
                },
            ) from error
        except DocumentRangeError as error:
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
            "Content-Disposition": f'inline; filename="{content.file_name}"',
            "Content-Length": str(content.content_length),
            "ETag": f'"sha256-{content.source_hash}"',
            "X-Content-Type-Options": "nosniff",
        }
        if content.status_code == 206:
            headers["Content-Range"] = (
                f"bytes {content.range_start}-{content.range_end}/{content.total_size}"
            )

        return StreamingResponse(
            content.body,
            status_code=content.status_code,
            media_type="application/pdf",
            headers=headers,
        )

    def get_document_parse(document_id: str) -> DocumentParseDetail:
        try:
            return parse_service.get_document_parse(document_id)
        except DocumentNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "document_not_found",
                    "message": "该文档不存在于受信任 Manifest 目录中。",
                },
            ) from error
        except DocumentParseIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "document_parse_integrity_error",
                    "message": "解析制品与不可变来源或解析器身份冲突。",
                },
            ) from error

    def get_document_chunks(document_id: str) -> DocumentChunkDetail:
        try:
            return chunk_service.get_document_chunks(document_id)
        except DocumentNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "document_not_found",
                    "message": "该文档不存在于受信任 Manifest 目录中。",
                },
            ) from error
        except DocumentChunkIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "document_chunk_integrity_error",
                    "message": "Chunk 制品与 DocumentIR 或 ChunkConfig 身份冲突。",
                },
            ) from error

    def get_document_index(document_id: str) -> DocumentIndexDetail:
        try:
            return index_service.get_document_index(document_id)
        except DocumentNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "document_not_found",
                    "message": "该文档不存在于受信任 Manifest 目录中。",
                },
            ) from error
        except DocumentIndexIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "document_index_integrity_error",
                    "message": "Embedding 或 Elasticsearch 索引与上游制品身份冲突。",
                },
            ) from error
        except DocumentChunkIntegrityError as error:
            raise HTTPException(
                status_code=500,
                detail={
                    "code": "document_chunk_integrity_error",
                    "message": "Chunk 制品与 DocumentIR 或 ChunkConfig 身份冲突。",
                },
            ) from error

    router.add_api_route(
        "/documents/{document_id}",
        get_document,
        methods=["GET"],
        response_model=DocumentDetail,
        responses={404: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/documents/{document_id}/content",
        get_document_content,
        methods=["GET"],
        response_class=StreamingResponse,
        responses={
            404: {"model": ApiErrorResponse},
            409: {"model": ApiErrorResponse},
            416: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/documents/{document_id}/parse",
        get_document_parse,
        methods=["GET"],
        response_model=DocumentParseDetail,
        responses={
            404: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/documents/{document_id}/chunks",
        get_document_chunks,
        methods=["GET"],
        response_model=DocumentChunkDetail,
        responses={
            404: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    router.add_api_route(
        "/documents/{document_id}/index",
        get_document_index,
        methods=["GET"],
        response_model=DocumentIndexDetail,
        responses={
            404: {"model": ApiErrorResponse},
            500: {"model": ApiErrorResponse},
        },
    )
    return router
