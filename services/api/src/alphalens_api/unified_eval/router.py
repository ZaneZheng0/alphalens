"""Admin-only REST routes for M22 Unified Eval and Bad Case review."""

from collections.abc import Callable
from typing import Annotated, Any

from alphalens_eval import FinalEvalCategory, FinalEvalSplit, FinalExpectedRoute
from fastapi import APIRouter, HTTPException, Query, Request

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.security.router import require_admin_csrf
from alphalens_api.security.sessions import LocalSessionService
from alphalens_api.unified_eval.notes import EvalBadCaseNoteConflict
from alphalens_api.unified_eval.schemas import (
    EvalBadCaseNoteDetail,
    EvalBadCaseNoteRequest,
    PerformanceAcceptanceDetail,
    SecurityAcceptanceDetail,
    UnifiedBadCaseListDetail,
    UnifiedBadCaseNotesDetail,
    UnifiedCaseDetail,
    UnifiedEvalSummaryDetail,
)
from alphalens_api.unified_eval.service import (
    UnifiedEvalArtifactError,
    UnifiedEvalCaseNotBadCase,
    UnifiedEvalCaseNotFound,
    UnifiedEvalPersistenceUnavailable,
    UnifiedEvalRunNotFound,
    UnifiedEvalService,
)


def create_unified_eval_router(
    service: UnifiedEvalService,
    *,
    session_service: LocalSessionService,
) -> APIRouter:
    router = APIRouter(tags=["unified-eval"])

    def summary() -> UnifiedEvalSummaryDetail:
        return _execute(service.get_summary)

    def performance() -> PerformanceAcceptanceDetail:
        return _execute(service.get_performance)

    def security() -> SecurityAcceptanceDetail:
        return _execute(service.get_security)

    def bad_cases(
        run_id: str,
        split: FinalEvalSplit | None = None,
        category: FinalEvalCategory | None = None,
        company_code: Annotated[
            str | None,
            Query(min_length=1, max_length=16),
        ] = None,
        language: Annotated[
            str | None,
            Query(pattern=r"^(en|zh-CN)$"),
        ] = None,
        route: FinalExpectedRoute | None = None,
        failure_code: Annotated[
            str | None,
            Query(min_length=1, max_length=160),
        ] = None,
    ) -> UnifiedBadCaseListDetail:
        return _execute(
            lambda: service.list_bad_cases(
                run_id=run_id,
                split=split,
                category=category,
                company_code=company_code,
                language=language,
                route=route,
                failure_code=failure_code,
            )
        )

    def case_detail(run_id: str, case_id: str) -> UnifiedCaseDetail:
        return _execute(lambda: service.get_case(run_id=run_id, case_id=case_id))

    def notes(run_id: str) -> UnifiedBadCaseNotesDetail:
        return _execute(lambda: service.list_notes(run_id=run_id))

    def upsert_note(
        run_id: str,
        case_id: str,
        payload: EvalBadCaseNoteRequest,
        request: Request,
    ) -> EvalBadCaseNoteDetail:
        require_admin_csrf(request, session_service)
        return _execute(
            lambda: service.upsert_note(
                run_id=run_id,
                case_id=case_id,
                resolution_status=payload.resolution_status,
                note=payload.note,
                expected_row_version=payload.expected_row_version,
            )
        )

    common_responses: dict[int | str, dict[str, Any]] = {
        404: {"model": ApiErrorResponse},
        409: {"model": ApiErrorResponse},
        503: {"model": ApiErrorResponse},
    }
    router.add_api_route(
        "/evaluations/unified/final",
        summary,
        methods=["GET"],
        response_model=UnifiedEvalSummaryDetail,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/evaluations/unified/final/performance",
        performance,
        methods=["GET"],
        response_model=PerformanceAcceptanceDetail,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/evaluations/unified/final/security",
        security,
        methods=["GET"],
        response_model=SecurityAcceptanceDetail,
        responses={503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/evaluations/unified/runs/{run_id}/bad-cases",
        bad_cases,
        methods=["GET"],
        response_model=UnifiedBadCaseListDetail,
        responses=common_responses,
    )
    router.add_api_route(
        "/evaluations/unified/runs/{run_id}/cases/{case_id}",
        case_detail,
        methods=["GET"],
        response_model=UnifiedCaseDetail,
        responses=common_responses,
    )
    router.add_api_route(
        "/evaluations/unified/runs/{run_id}/notes",
        notes,
        methods=["GET"],
        response_model=UnifiedBadCaseNotesDetail,
        responses=common_responses,
    )
    router.add_api_route(
        "/evaluations/unified/runs/{run_id}/cases/{case_id}/note",
        upsert_note,
        methods=["PUT"],
        response_model=EvalBadCaseNoteDetail,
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
    except UnifiedEvalArtifactError as error:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "unified_eval_artifact_unavailable",
                "message": "最终统一评测报告当前不可用或无法验证。",
            },
        ) from error
    except UnifiedEvalRunNotFound as error:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "unified_eval_run_not_found",
                "message": "未找到对应的不可变统一评测 Run。",
            },
        ) from error
    except UnifiedEvalCaseNotFound as error:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "unified_eval_case_not_found",
                "message": "统一评测 Case 不存在。",
            },
        ) from error
    except UnifiedEvalCaseNotBadCase as error:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "unified_eval_case_not_bad_case",
                "message": "只有冻结报告中的 Bad Case 可以保存评审备注。",
            },
        ) from error
    except EvalBadCaseNoteConflict as error:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "bad_case_note_version_conflict",
                "message": "Bad Case 备注已被其他更新修改。请刷新后重试。",
            },
        ) from error
    except UnifiedEvalPersistenceUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "bad_case_note_storage_unavailable",
                "message": "Bad Case 备注存储当前不可用。",
            },
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "bad_case_note_invalid",
                "message": "Bad Case 备注不满足长度或状态边界。",
            },
        ) from error
