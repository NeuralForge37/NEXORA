"""API routers for Support & Diagnostics (tenant-scoped + owner triage)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.i18n import resolve_lang
from app.core.rbac import (
    AuthContext,
    Permission,
    get_current_context,
    get_db,
    require_permission,
    require_platform_owner,
)
from app.core.schemas import build_envelope
from app.modules.support.schemas import (
    SupportReportAdminUpdateRequest,
    SupportReportCreateRequest,
)
from app.modules.support.service import SupportService

support_router = APIRouter(prefix="/support", tags=["Support & Diagnostics"])
owner_support_router = APIRouter(prefix="/owner/support", tags=["Platform Owner Admin"])


@support_router.get("/status")
async def get_support_system_status(
    request: Request,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
):
    settings = request.app.state.settings
    db_ok = await request.app.state.db_manager.check_connectivity()
    limiter = request.app.state.rate_limiter
    rl_ok = await limiter.ping() if hasattr(limiter, "ping") else True
    data = SupportService.build_user_status_and_troubleshooting(
        settings=settings,
        db_ok=db_ok,
        rate_limiter_ok=rl_ok,
        lang=resolve_lang(request),
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=settings.default_execution_mode,
    )


@support_router.get("/reports")
async def list_my_org_support_reports(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SUPPORT_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    items = await SupportService.list_org_reports(
        db, organization_id=ctx.organization_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@support_router.post("/reports", status_code=status.HTTP_201_CREATED)
async def submit_support_report(
    request: Request,
    payload: SupportReportCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SUPPORT_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    report = await SupportService.create_report(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        payload=payload,
    )
    return build_envelope(
        report.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@owner_support_router.get("/reports")
async def owner_list_all_support_reports(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_platform_owner())],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    items = await SupportService.list_all_reports_owner(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        status_filter=status_filter,
        limit=limit,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@owner_support_router.patch("/reports/{report_id}")
async def owner_update_support_report(
    request: Request,
    report_id: str,
    payload: SupportReportAdminUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_platform_owner())],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    report = await SupportService.update_report_owner(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        report_id=report_id,
        payload=payload,
    )
    return build_envelope(
        report.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
