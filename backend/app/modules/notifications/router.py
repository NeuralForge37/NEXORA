"""FastAPI router for Module 20 (Omnichannel Notification Center)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.notifications.schemas import (
    NotificationDispatchRequest,
    NotificationPreferenceUpdateRequest,
)
from app.modules.notifications.service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notification Center"])


@router.get("")
async def list_notifications(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
):
    data = await NotificationService.list_notifications(
        db, ctx=ctx, unread_only=unread_only, limit=limit
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/dispatch", status_code=status.HTTP_201_CREATED)
async def dispatch_notification(
    request: Request,
    payload: NotificationDispatchRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await NotificationService.emit_notification(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await NotificationService.mark_read(
        db,
        ctx=ctx,
        notification_id=notification_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/read-all")
async def mark_all_notifications_read(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    updated = await NotificationService.mark_all_read(
        db,
        ctx=ctx,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        {"updated_count": updated},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/preferences")
async def get_notification_preferences(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await NotificationService.get_preferences_response(db, ctx=ctx)
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.put("/preferences")
async def update_notification_preferences(
    request: Request,
    payload: NotificationPreferenceUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await NotificationService.update_preferences(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/deliveries")
async def list_notification_deliveries(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
):
    rows = await NotificationService.list_deliveries(
        db, ctx=ctx, status_filter=status_filter, limit=limit
    )
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/deliveries/{delivery_id}/retry")
async def retry_notification_delivery(
    delivery_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
    email_override: str | None = Query(default=None),
):
    data = await NotificationService.retry_delivery(
        db,
        ctx=ctx,
        delivery_id=delivery_id,
        settings=request.app.state.settings,
        email_override=email_override,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
