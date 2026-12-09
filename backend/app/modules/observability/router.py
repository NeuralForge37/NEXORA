"""FastAPI router for Module 21 (Monitoring & Observability)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.observability.schemas import ModelPricingCreateRequest
from app.modules.observability.service import ObservabilityService

router = APIRouter(prefix="/observability", tags=["Monitoring & Observability"])


@router.get("/summary")
async def get_observability_summary(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    window_hours: int = Query(default=24, ge=1, le=720),
):
    data = await ObservabilityService.get_summary(
        db,
        organization_id=ctx.organization_id,
        collector=getattr(request.app.state, "telemetry_collector", None),
        window_hours=window_hours,
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/endpoints")
async def get_endpoint_observability(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ))],
    window_hours: int = Query(default=24, ge=1, le=720),
):
    data = ObservabilityService.get_endpoint_metrics(
        collector=getattr(request.app.state, "telemetry_collector", None),
        organization_id=ctx.organization_id,
        window_hours=window_hours,
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/ai-usage")
async def get_ai_usage_metrics(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    window_hours: int = Query(default=24, ge=1, le=720),
):
    data = await ObservabilityService.get_ai_usage(
        db, organization_id=ctx.organization_id, window_hours=window_hours
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/pricing")
async def list_model_pricing(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await ObservabilityService.list_pricing(db, organization_id=ctx.organization_id)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/pricing", status_code=status.HTTP_201_CREATED)
async def create_model_pricing(
    request: Request,
    payload: ModelPricingCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await ObservabilityService.upsert_pricing(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/traces/otel")
async def export_otel_traces(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OBSERVABILITY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    window_hours: int = Query(default=24, ge=1, le=720),
    limit: int = Query(default=50, ge=1, le=200),
):
    data = await ObservabilityService.export_otel_traces(
        db,
        organization_id=ctx.organization_id,
        service_version=request.app.state.settings.app_version,
        window_hours=window_hours,
        limit=limit,
    )
    return build_envelope(
        data,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
