"""FastAPI router for Module 28 (NEXORA AI Reliability Lab RL-1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.reliability_lab.schemas import (
    ReliabilityCompareRequest,
    ReliabilityRunCreateRequest,
    ReliabilitySuiteCreateRequest,
)
from app.modules.reliability_lab.service import ReliabilityLabService

router = APIRouter(prefix="/reliability-lab", tags=["NEXORA AI Reliability Lab"])


@router.get("/suites")
async def list_reliability_suites(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await ReliabilityLabService.list_suites(db, ctx=ctx)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.post("/suites", status_code=status.HTTP_201_CREATED)
async def create_reliability_suite(
    request: Request,
    payload: ReliabilitySuiteCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityLabService.create_suite(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/runs")
async def list_reliability_runs(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=30, ge=1, le=100),
):
    rows = await ReliabilityLabService.list_runs(db, ctx=ctx, limit=limit)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def execute_reliability_run(
    request: Request,
    payload: ReliabilityRunCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityLabService.execute_run(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.get("/runs/{run_id}")
async def get_reliability_run(
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityLabService.get_run(db, ctx=ctx, run_id=run_id)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.get("/runs/{run_id}/report")
async def get_reliability_report(
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityLabService.get_report(db, ctx=ctx, run_id=run_id)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.post("/compare")
async def compare_reliability_runs(
    payload: ReliabilityCompareRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    diff = await ReliabilityLabService.compare_runs(db, ctx=ctx, payload=payload)
    return build_envelope(
        diff,
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/trends")
async def get_reliability_trends(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    suite_slug: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=50),
):
    data = await ReliabilityLabService.get_trends(
        db, ctx=ctx, suite_slug=suite_slug, limit=limit
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/release-gate")
async def get_reliability_release_gate(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_LAB_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await ReliabilityLabService.get_release_gate_summary(
        db, ctx=ctx, settings=request.app.state.settings
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )
