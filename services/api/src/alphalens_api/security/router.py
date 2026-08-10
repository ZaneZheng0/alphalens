"""FastAPI routes for the local Guest/Admin session boundary."""

from fastapi import APIRouter, HTTPException, Request, Response

from alphalens_api.errors import ApiErrorResponse
from alphalens_api.security.schemas import AdminSessionRequest, SessionDetail
from alphalens_api.security.sessions import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    LocalSessionService,
    ResolvedSession,
)


def create_security_router(
    service: LocalSessionService,
    *,
    secure_cookies: bool,
    cookie_path: str,
) -> APIRouter:
    router = APIRouter(tags=["security"])

    def current_session(request: Request) -> SessionDetail:
        return _detail(service.resolve(request.cookies.get(SESSION_COOKIE_NAME)))

    def create_admin_session(
        payload: AdminSessionRequest,
        response: Response,
    ) -> SessionDetail:
        if not service.admin_enabled:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "local_admin_disabled",
                    "message": "本地 Admin 会话未配置。",
                },
            )
        issued = service.issue_admin_session(payload.password)
        if issued is None:
            raise HTTPException(
                status_code=401,
                detail={
                    "code": "local_admin_credentials_invalid",
                    "message": "本地 Admin 凭据无效。",
                },
            )
        response.set_cookie(
            SESSION_COOKIE_NAME,
            issued.cookie_value,
            max_age=issued.max_age_seconds,
            expires=issued.expires_at,
            path=cookie_path,
            secure=secure_cookies,
            httponly=True,
            samesite="strict",
        )
        response.set_cookie(
            CSRF_COOKIE_NAME,
            issued.csrf_token,
            max_age=issued.max_age_seconds,
            expires=issued.expires_at,
            path=cookie_path,
            secure=secure_cookies,
            httponly=False,
            samesite="strict",
        )
        return SessionDetail(
            role="admin",
            authenticated=True,
            expires_at=issued.expires_at,
            csrf_token=issued.csrf_token,
            debug_eval_access=True,
            operations_access=True,
            session_persistence="stateless_signed_cookie",
        )

    def delete_session(request: Request, response: Response) -> SessionDetail:
        session = service.resolve(request.cookies.get(SESSION_COOKIE_NAME))
        if not service.csrf_valid(
            session,
            cookie_token=request.cookies.get(CSRF_COOKIE_NAME),
            header_token=request.headers.get(CSRF_HEADER_NAME),
        ):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "csrf_validation_failed",
                    "message": "Admin 变更请求缺少有效 CSRF 证明。",
                },
            )
        response.delete_cookie(SESSION_COOKIE_NAME, path=cookie_path)
        response.delete_cookie(CSRF_COOKIE_NAME, path=cookie_path)
        return _detail(ResolvedSession(role="guest", expires_at=None, csrf_sha256=None))

    router.add_api_route(
        "/auth/session",
        current_session,
        methods=["GET"],
        response_model=SessionDetail,
    )
    router.add_api_route(
        "/auth/admin-session",
        create_admin_session,
        methods=["POST"],
        response_model=SessionDetail,
        responses={401: {"model": ApiErrorResponse}, 503: {"model": ApiErrorResponse}},
    )
    router.add_api_route(
        "/auth/session",
        delete_session,
        methods=["DELETE"],
        response_model=SessionDetail,
        responses={403: {"model": ApiErrorResponse}},
    )
    return router


def require_admin_session(request: Request, service: LocalSessionService) -> ResolvedSession:
    session = service.resolve(request.cookies.get(SESSION_COOKIE_NAME))
    if not session.authenticated:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "admin_session_required",
                "message": "该 Debug、Eval 或 Operations 能力仅对本地 Admin 开放。",
            },
        )
    return session


def require_admin_csrf(request: Request, service: LocalSessionService) -> ResolvedSession:
    session = require_admin_session(request, service)
    if not service.csrf_valid(
        session,
        cookie_token=request.cookies.get(CSRF_COOKIE_NAME),
        header_token=request.headers.get(CSRF_HEADER_NAME),
    ):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "csrf_validation_failed",
                "message": "Admin 变更请求缺少有效 CSRF 证明。",
            },
        )
    return session


def _detail(session: ResolvedSession) -> SessionDetail:
    return SessionDetail(
        role=session.role,
        authenticated=session.authenticated,
        expires_at=session.expires_at,
        csrf_token=None,
        debug_eval_access=session.authenticated,
        operations_access=session.authenticated,
        session_persistence="stateless_signed_cookie",
    )
