"""API routers for Module 14 (Authentication, RBAC, and Organization Members)."""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.logging import request_id_ctx
from app.core.rate_limit import apply_auth_rate_limit
from app.core.rbac import (
    AuthContext,
    Permission,
    get_current_context,
    get_db,
    require_permission,
)
from app.core.schemas import build_envelope
from app.modules.auth.google_oauth import GoogleOAuthService
from app.modules.auth.schemas import (
    GoogleOAuthCallbackRequest,
    GoogleOAuthStartRequest,
    LoginRequest,
    OrgMemberCreateRequest,
    OrgMemberUpdateRequest,
    PasswordResetConfirmPayload,
    PasswordResetRequestPayload,
    RegisterRequest,
)
from app.modules.auth.service import AuthService

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
org_router = APIRouter(prefix="/organizations", tags=["Organizations"])
rbac_router = APIRouter(prefix="/rbac", tags=["RBAC"])

REFRESH_COOKIE_NAME = "nexora_refresh_token"  # nosec B105


def _cookie_secure_flag(request: Request) -> bool:
    settings = request.app.state.settings
    return bool(
        settings.cookie_secure
        or settings.app_env == "production"
        or request.url.scheme == "https"
    )


def _set_refresh_cookie(response: Response, *, refresh_token: str, request: Request) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=_cookie_secure_flag(request),
        samesite=settings.cookie_samesite,
        path="/api/v1/auth",
        max_age=settings.jwt_refresh_token_expire_days * 86400,
    )


def _clear_refresh_cookie(response: Response, *, request: Request) -> None:
    settings = request.app.state.settings
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        httponly=True,
        secure=_cookie_secure_flag(request),
        samesite=settings.cookie_samesite,
        path="/api/v1/auth",
    )


def _verify_csrf_origin(request: Request) -> None:
    """Defense-in-depth CSRF & Origin validation for cookie-authenticated auth mutations."""
    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise ForbiddenError("Cross-site cookie authentication request rejected.")

    settings = request.app.state.settings
    allowed_origins = {o.rstrip("/").lower() for o in settings.all_allowed_origins if o}
    if request.url.scheme and request.url.netloc:
        allowed_origins.add(f"{request.url.scheme}://{request.url.netloc}".lower())

    origin_hdr = (request.headers.get("origin") or "").strip()
    if origin_hdr:
        if origin_hdr.rstrip("/").lower() not in allowed_origins:
            raise ForbiddenError("Origin header is not permitted for cookie-based auth.")
        return

    referer_hdr = (request.headers.get("referer") or "").strip()
    if referer_hdr:
        parsed = urlparse(referer_hdr)
        if parsed.scheme and parsed.netloc:
            ref_origin = f"{parsed.scheme}://{parsed.netloc}".lower()
            if ref_origin not in allowed_origins:
                raise ForbiddenError("Referer origin is not permitted for cookie-based auth.")


def _sanitize_auth_body(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure raw refresh_token is NEVER exposed in JSON responses (strictly HttpOnly cookie)."""
    sanitized = dict(data)
    if "refresh_token" in sanitized:
        sanitized.pop("refresh_token", None)
    if isinstance(sanitized.get("tokens"), dict):
        tokens_copy = dict(sanitized["tokens"])
        tokens_copy.pop("refresh_token", None)
        sanitized["tokens"] = tokens_copy
    return sanitized


@auth_router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_auth_rate_limit("auth_register"))],
)
async def register_user(
    request: Request,
    response: Response,
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    result = await AuthService.register(db, settings=settings, payload=payload, request_id=req_id)
    _set_refresh_cookie(response, refresh_token=result.tokens.refresh_token, request=request)
    return build_envelope(
        _sanitize_auth_body(result.model_dump(mode="json")),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/login",
    dependencies=[Depends(apply_auth_rate_limit("auth_login"))],
)
async def login_user(
    request: Request,
    response: Response,
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    result = await AuthService.login(db, settings=settings, payload=payload, request_id=req_id)
    _set_refresh_cookie(response, refresh_token=result.tokens.refresh_token, request=request)
    return build_envelope(
        _sanitize_auth_body(result.model_dump(mode="json")),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/refresh",
    dependencies=[Depends(apply_auth_rate_limit("auth_refresh"))],
)
async def refresh_session(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    _verify_csrf_origin(request)
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise UnauthorizedError("Missing HttpOnly refresh token cookie.")
    tokens = await AuthService.refresh(
        db, settings=settings, raw_refresh_token=raw_refresh, request_id=req_id
    )
    _set_refresh_cookie(response, refresh_token=tokens.refresh_token, request=request)
    return build_envelope(
        _sanitize_auth_body(tokens.model_dump(mode="json")),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post("/logout")
async def logout_session(
    request: Request,
    response: Response,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    _verify_csrf_origin(request)
    settings = request.app.state.settings
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    result = await AuthService.logout(
        db,
        ctx=ctx,
        raw_refresh_token=raw_refresh,
        execution_mode=settings.default_execution_mode,
    )
    _clear_refresh_cookie(response, request=request)
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.get("/me")
async def get_current_user_profile(
    request: Request,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    me = await AuthService.get_me(db, ctx=ctx, settings=request.app.state.settings)
    return build_envelope(
        me.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@auth_router.get("/password-reset/status")
async def get_password_reset_status(request: Request):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    status_resp = AuthService.get_password_reset_status(settings)
    return build_envelope(
        status_resp.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/password-reset/request",
    dependencies=[Depends(apply_auth_rate_limit("auth_password_reset_request"))],
)
async def request_password_reset(
    request: Request,
    payload: PasswordResetRequestPayload,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    initiator_ip = request.client.host if request.client else None
    result = await AuthService.request_password_reset(
        db,
        settings=settings,
        payload=payload,
        request_id=req_id,
        requested_ip=initiator_ip,
    )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/password-reset/confirm",
    dependencies=[Depends(apply_auth_rate_limit("auth_password_reset_confirm"))],
)
async def confirm_password_reset(
    request: Request,
    payload: PasswordResetConfirmPayload,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    result = await AuthService.confirm_password_reset(
        db,
        settings=settings,
        payload=payload,
        request_id=req_id,
    )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.get("/google/status")
async def google_oauth_status(request: Request):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    status_resp = GoogleOAuthService.get_status(settings)
    return build_envelope(
        status_resp.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/google/start",
    dependencies=[Depends(apply_auth_rate_limit("auth_google_start"))],
)
async def google_oauth_start(
    request: Request,
    payload: GoogleOAuthStartRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    initiator_ip = request.client.host if request.client else "unknown"
    resp = await GoogleOAuthService.start_login(
        db,
        settings=settings,
        cipher=request.app.state.vault_cipher,
        payload=payload,
        initiator_ip=initiator_ip,
    )
    return build_envelope(
        resp.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.get("/google/callback")
async def google_oauth_callback_browser_redirect(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    """Browser GET callback bridge preventing 404 Not Found when Redirect URI targets backend."""
    settings = request.app.state.settings
    frontend_base = settings.frontend_base_url.rstrip("/")
    qs_params: dict[str, str] = {}
    if code:
        qs_params["code"] = code
    if state:
        qs_params["state"] = state
    if error:
        qs_params["error"] = error
    query = f"?{urlencode(qs_params)}" if qs_params else ""
    return RedirectResponse(
        url=f"{frontend_base}/auth/google/callback{query}",
        status_code=status.HTTP_302_FOUND,
    )


@auth_router.post(
    "/google/callback",
    dependencies=[Depends(apply_auth_rate_limit("auth_google_callback"))],
)
async def google_oauth_callback(
    request: Request,
    response: Response,
    payload: GoogleOAuthCallbackRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    verifier = getattr(request.app.state, "google_oauth_verifier", None)
    session, return_to = await GoogleOAuthService.complete_callback(
        db,
        settings=settings,
        cipher=request.app.state.vault_cipher,
        payload=payload,
        request_id=req_id,
        verifier=verifier,
    )
    _set_refresh_cookie(response, refresh_token=session.tokens.refresh_token, request=request)
    data = _sanitize_auth_body(session.model_dump(mode="json"))
    data["return_to"] = return_to
    return build_envelope(
        data,
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/google/link",
    dependencies=[Depends(apply_auth_rate_limit("auth_google_link"))],
)
async def google_oauth_link_account(
    request: Request,
    payload: GoogleOAuthCallbackRequest,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    settings = request.app.state.settings
    verifier = getattr(request.app.state, "google_oauth_verifier", None)
    result = await GoogleOAuthService.link_authenticated_account(
        db,
        ctx=ctx,
        settings=settings,
        cipher=request.app.state.vault_cipher,
        payload=payload,
        verifier=verifier,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=settings.default_execution_mode,
    )


@org_router.get("/members")
async def list_organization_members(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.USERS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    members = await AuthService.list_org_members(db, organization_id=ctx.organization_id)
    return build_envelope(
        [m.model_dump(mode="json") for m in members],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@org_router.post("/members", status_code=status.HTTP_201_CREATED)
async def add_organization_member(
    request: Request,
    payload: OrgMemberCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.USERS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    member = await AuthService.add_org_member(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        member.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@org_router.patch("/members/{user_id}")
async def update_organization_member(
    request: Request,
    user_id: str,
    payload: OrgMemberUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.USERS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    member = await AuthService.update_org_member(
        db,
        ctx=ctx,
        target_user_id=user_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        member.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@rbac_router.get("/roles")
async def list_roles(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RBAC_READ))],
):
    return build_envelope(
        AuthService.list_role_definitions(),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
