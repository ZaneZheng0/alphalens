"""Admin-only M23 document inventory and operation routes."""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Query, Request

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.operations.persistence import (
    DocumentOperationConflict,
    DocumentOperationStatus,
)
from alphalens_api.operations.schemas import (
    DocumentInventoryDetail,
    DocumentInventoryList,
    DocumentOperationDetail,
    DocumentOperationList,
    DocumentOperationRequest,
    DocumentOperationsBoundary,
    IngestionStatus,
)
from alphalens_api.operations.service import (
    DocumentOperationsArtifactError,
    DocumentOperationsDocumentNotFound,
    DocumentOperationsMutationDenied,
    DocumentOperationsService,
)
from alphalens_api.security.router import require_admin_csrf
from alphalens_api.security.sessions import LocalSessionService


def create_operations_router(
    service: DocumentOperationsService,
    *,
    session_service: LocalSessionService,
) -> APIRouter:
    router = APIRouter(tags=["document-operations"])

    def boundary() -> DocumentOperationsBoundary:
        return service.boundary()

    def documents(
        search: Annotated[str | None, Query(min_length=1, max_length=160)] = None,
        company_code: Annotated[
            str | None,
            Query(min_length=1, max_length=32),
        ] = None,
        split: Annotated[
            str | None,
            Query(pattern=r"^(development|held_out|final_test|adversarial)$"),
        ] = None,
        document_type: Annotated[
            str | None,
            Query(pattern=r"^(10-K|10-Q|10-Q/A)$"),
        ] = None,
        source_kind: Annotated[
            str | None,
            Query(
                pattern=(
                    r"^(sec_inline_xbrl_html|legacy_official_pdf|"
                    r"legacy_correction_pdf)$"
                )
            ),
        ] = None,
        parse_status: Annotated[
            str | None,
            Query(pattern=r"^(PARSED|PARTIALLY_PARSED)$"),
        ] = None,
        ingestion_status: IngestionStatus | None = None,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> DocumentInventoryList:
        return _execute(
            lambda: service.list_documents(
                search=search,
                company_code=company_code,
                split=split,
                document_type=document_type,
                source_kind=source_kind,
                parse_status=parse_status,
                ingestion_status=ingestion_status,
                offset=offset,
                limit=limit,
            )
        )

    def document_detail(document_id: str) -> DocumentInventoryDetail:
        return _execute(lambda: service.get_document(document_id))

    def history(
        document_id: Annotated[
            str | None,
            Query(min_length=1, max_length=160),
        ] = None,
        status: DocumentOperationStatus | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> DocumentOperationList:
        return _execute(
            lambda: service.list_operations(
                document_id=document_id,
                status=status,
                limit=limit,
            )
        )

    def create_operation(
        document_id: str,
        payload: DocumentOperationRequest,
        request: Request,
        idempotency_key: Annotated[
            str,
            Header(
                alias="Idempotency-Key",
                min_length=8,
                max_length=160,
                pattern=r"^[A-Za-z0-9._:-]+$",
            ),
        ],
    ) -> DocumentOperationDetail:
        require_admin_csrf(request, session_service)
        trace_id = getattr(request.state, "trace_id", None)
        if not isinstance(trace_id, str) or not trace_id:
            trace_id = f"operation-{idempotency_key}"
        return _execute(
            lambda: service.request_operation(
                document_id=document_id,
                action=payload.action,
                idempotency_key=idempotency_key,
                trace_id=trace_id,
            )
        )

    common_responses: dict[int | str, dict[str, Any]] = {
        404: {"model": ApiErrorResponse},
        409: {"model": ApiErrorResponse},
        503: {"model": ApiErrorResponse},
    }
    router.add_api_route(
        "/operations/documents/boundary",
        boundary,
        methods=["GET"],
        response_model=DocumentOperationsBoundary,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/operations/documents",
        documents,
        methods=["GET"],
        response_model=DocumentInventoryList,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/operations/documents/{document_id}",
        document_detail,
        methods=["GET"],
        response_model=DocumentInventoryDetail,
        responses=common_responses,
    )
    router.add_api_route(
        "/operations/history",
        history,
        methods=["GET"],
        response_model=DocumentOperationList,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/operations/documents/{document_id}/actions",
        create_operation,
        methods=["POST"],
        response_model=DocumentOperationDetail,
        responses={
            **common_responses,
            403: {"model": ApiErrorResponse},
            422: {"model": ApiErrorResponse},
        },
    )
    return router


def _execute[DetailT](operation: Callable[[], DetailT]) -> DetailT:
    try:
        return operation()
    except DocumentOperationsDocumentNotFound as error:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "document_operation_document_not_found",
                "message": "目标文档不属于冻结的最终语料。",
            },
        ) from error
    except DocumentOperationConflict as error:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "document_operation_idempotency_conflict",
                "message": "Idempotency Key 已绑定到不同的文档操作。",
            },
        ) from error
    except DocumentOperationsMutationDenied as error:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "document_operations_environment_denied",
                "message": "当前环境不允许创建开发运维操作。",
            },
        ) from error
    except DocumentOperationsArtifactError as error:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "document_operations_artifact_unavailable",
                "message": "最终语料或派生制品当前不可用或无法验证。",
            },
        ) from error
    except (LookupError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "document_operation_invalid",
                "message": "文档操作参数或状态转换不满足固定边界。",
            },
        ) from error
