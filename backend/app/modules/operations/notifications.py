"""Extensible operational notification interface (honest internal recording, no fake external sends)."""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid
from app.modules.operations.models import OpsNotificationEvent


class NotificationDispatcher(Protocol):
    """Protocol for dispatching task assignment & status notifications."""

    async def dispatch(
        self,
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None,
        task_id: str,
        recipient_user_id: str | None,
        event_type: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> OpsNotificationEvent: ...


class InternalSimulationNotificationDispatcher:
    """Persists internal notification events without claiming external email/SMS delivery."""

    async def dispatch(
        self,
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None,
        task_id: str,
        recipient_user_id: str | None,
        event_type: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> OpsNotificationEvent:
        event = OpsNotificationEvent(
            id=new_uuid(),
            organization_id=organization_id,
            workspace_id=workspace_id,
            task_id=task_id,
            recipient_user_id=recipient_user_id,
            event_type=event_type,
            message=message,
            delivery_mode="SIMULATION_INTERNAL",
            external_delivered=False,
            metadata_json=metadata or {},
        )
        db.add(event)
        return event


default_notification_dispatcher = InternalSimulationNotificationDispatcher()
