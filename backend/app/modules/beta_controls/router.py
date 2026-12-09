"""API router for user-visible usage quotas and Owner-only Free Beta capacity configuration."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import (
    AuthContext,
    get_current_context,
    get_db,
    require_platform_owner,
)
from app.core.schemas import build_envelope
from app.modules.beta_controls.schemas import BetaLimitsUpdateRequest
from app.modules.beta_controls.service import BetaControlsService

usage_router = APIRouter(prefix="/usage", tags=["Beta Usage & Quotas"])
owner_limits_router = APIRouter(prefix="/owner", tags=["Platform Owner Admin"])


@usage_router.get("/me")
async def get_my_usage_summary(
    request: Request,
    ctx: Annotated[AuthContext, Depends(get_current_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    summary = await BetaControlsService.get_user_usage_summary(
        db, ctx=ctx, settings=request.app.state.settings
    )
    return build_envelope(
        summary.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@owner_limits_router.get("/beta-limits")
async def get_owner_beta_limits(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_platform_owner())],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    limits = await BetaControlsService.get_limits_response(db)
    return build_envelope(
        limits.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@owner_limits_router.put("/beta-limits")
async def update_owner_beta_limits(
    request: Request,
    payload: BetaLimitsUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_platform_owner())],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    limits = await BetaControlsService.update_limits(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        limits.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
