"""FastAPI router for Module 22 (Security Testing Center)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.security_testing.schemas import SecurityTestRunRequest
from app.modules.security_testing.service import SecurityTestingService

router = APIRouter(prefix="/security-testing", tags=["Security Testing Center"])


@router.get("/categories")
async def list_security_categories(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SECURITY_READ))],
):
    return build_envelope(
        {"items": SecurityTestingService.list_categories()},
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/runs")
async def list_security_runs(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SECURITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=30, ge=1, le=100),
):
    rows = await SecurityTestingService.list_runs(db, ctx=ctx, limit=limit)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def execute_security_run(
    request: Request,
    payload: SecurityTestRunRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SECURITY_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await SecurityTestingService.run_suite(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/runs/{run_id}")
async def get_security_run(
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SECURITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await SecurityTestingService.get_run(db, ctx=ctx, run_id=run_id)
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )
