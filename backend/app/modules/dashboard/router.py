"""API router for Module 1 (Executive Dashboard)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.dashboard.service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["Executive Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DASHBOARD_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
):
    summary = await DashboardService.get_summary(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        date_from=date_from,
        date_to=date_to,
        telemetry_collector=getattr(request.app.state, "telemetry_collector", None),
    )
    return build_envelope(
        summary,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
