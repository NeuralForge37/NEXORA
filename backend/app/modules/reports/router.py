"""API router for Module 25 (Business Reporting & Analytics)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.reports.service import ReportingService, ReportKey

router = APIRouter(prefix="/reports", tags=["Business Reporting & Analytics"])


@router.get("/{report_key}")
async def get_business_report(
    request: Request,
    report_key: ReportKey,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.REPORTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
):
    report = await ReportingService.generate_report(
        db,
        report_key=report_key,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        date_from=date_from,
        date_to=date_to,
    )
    return build_envelope(
        report,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{report_key}/export")
async def export_business_report_csv(
    request: Request,
    report_key: ReportKey,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.REPORTS_EXPORT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
):
    filename, csv_text = await ReportingService.export_report_csv(
        db,
        ctx=ctx,
        report_key=report_key,
        workspace_id=workspace_id,
        date_from=date_from,
        date_to=date_to,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Request-ID": ctx.request_id,
        },
    )
