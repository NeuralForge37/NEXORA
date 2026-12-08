"""API routers for Module 14 (Authentication, RBAC, and Organization Members)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    OrgMemberCreateRequest,
    OrgMemberUpdateRequest,
    RefreshRequest,
    RegisterRequest,
)
from app.modules.auth.service import AuthService

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
org_router = APIRouter(prefix="/organizations", tags=["Organizations"])
rbac_router = APIRouter(prefix="/rbac", tags=["RBAC"])


@auth_router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_auth_rate_limit("auth_register"))],
)
async def register_user(
    request: Request,
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    result = await AuthService.register(db, settings=settings, payload=payload, request_id=req_id)
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/login",
    dependencies=[Depends(apply_auth_rate_limit("auth_login"))],
)
async def login_user(
    request: Request,
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    result = await AuthService.login(db, settings=settings, payload=payload, request_id=req_id)
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post(
    "/refresh",
    dependencies=[Depends(apply_auth_rate_limit("auth_refresh"))],
)
async def refresh_session(
    request: Request,
    payload: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    tokens = await AuthService.refresh(
        db, settings=settings, raw_refresh_token=payload.refresh_token, request_id=req_id
    )
    return build_envelope(
        tokens.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@auth_router.post("/logout")
async def logout_session(
    request: Request,
    payload: LogoutRequest,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    settings = request.app.state.settings
    result = await AuthService.logout(
        db,
        ctx=ctx,
        raw_refresh_token=payload.refresh_token,
        execution_mode=settings.default_execution_mode,
    )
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
    me = await AuthService.get_me(db, ctx=ctx)
    return build_envelope(
        me.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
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
