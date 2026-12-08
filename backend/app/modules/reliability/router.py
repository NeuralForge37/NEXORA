"""FastAPI router for Module 17 (Reliability & Error Handling)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.reliability.schemas import (
    DLQDiscardRequest,
    DLQRetryRequest,
    ReliabilitySimulatePolicyRequest,
)
from app.modules.reliability.service import ReliabilityService

router = APIRouter(prefix="/reliability", tags=["Reliability & Error Handling"])


@router.get("/overview")
async def get_reliability_overview(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await ReliabilityService.get_overview(db, ctx=ctx)
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/errors")
async def list_reliability_errors(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    dependency_key: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
):
    rows = await ReliabilityService.list_errors(
        db, ctx=ctx, dependency_key=dependency_key, limit=limit
    )
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/circuit-breakers")
async def list_circuit_breakers(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await ReliabilityService.list_circuit_breakers(db, ctx=ctx)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/circuit-breakers/{dependency_key}/reset")
async def reset_circuit_breaker(
    dependency_key: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityService.reset_circuit_breaker(
        db, ctx=ctx, dependency_key=dependency_key, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/dlq")
async def list_dlq_jobs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
):
    rows = await ReliabilityService.list_dlq(
        db, ctx=ctx, status_filter=status_filter, limit=limit
    )
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/dlq/{job_id}/retry")
async def retry_dlq_job(
    job_id: str,
    request: Request,
    payload: DLQRetryRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityService.retry_dlq_job(
        db, ctx=ctx, job_id=job_id, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/dlq/{job_id}/discard")
async def discard_dlq_job(
    job_id: str,
    request: Request,
    payload: DLQDiscardRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ReliabilityService.discard_dlq_job(
        db, ctx=ctx, job_id=job_id, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/simulate-policy")
async def simulate_reliability_policy(
    request: Request,
    payload: ReliabilitySimulatePolicyRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RELIABILITY_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await ReliabilityService.simulate_policy(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )
