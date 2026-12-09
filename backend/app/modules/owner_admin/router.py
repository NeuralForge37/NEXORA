"""API router for Protected Platform Owner Analytics Dashboard."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.i18n import resolve_lang
from app.core.rbac import AuthContext, get_db, require_platform_owner
from app.core.schemas import build_envelope
from app.modules.owner_admin.service import OwnerAnalyticsService

router = APIRouter(prefix="/owner", tags=["Platform Owner Admin"])


@router.get("/analytics")
async def get_owner_platform_analytics(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_platform_owner())],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    settings = request.app.state.settings
    db_ok = await request.app.state.db_manager.check_connectivity()
    limiter = request.app.state.rate_limiter
    rl_ok = await limiter.ping() if hasattr(limiter, "ping") else True
    data = await OwnerAnalyticsService.get_analytics(
        db,
        ctx=ctx,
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
