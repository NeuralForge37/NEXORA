"""Pydantic schemas for Module 20 (Omnichannel Notification Center)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.modules.notifications.models import NotificationChannel, NotificationSeverity


class NotificationDeliveryResponse(BaseModel):
    id: str
    organization_id: str
    notification_id: str
    channel: str
    target_address: str
    execution_mode: str
    status: str
    attempt_count: int
    max_attempts: int
    last_error: str | None
    provider_message_id: str | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime


class NotificationResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    recipient_user_id: str
    category: str
    severity: str
    title: str
    body: str
    source_module: str
    source_entity_type: str | None
    source_entity_id: str | None
    metadata_json: dict[str, Any]
    is_read: bool
    read_at: datetime | None
    created_at: datetime
    deliveries: list[NotificationDeliveryResponse] = Field(default_factory=list)


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    unread_count: int
    total: int


class NotificationDispatchRequest(BaseModel):
    recipient_user_id: str | None = Field(default=None, max_length=36)
    workspace_id: str | None = Field(default=None, max_length=36)
    category: str = Field(default="SYSTEM", min_length=2, max_length=48)
    severity: NotificationSeverity = NotificationSeverity.INFO
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(default="", max_length=4000)
    channels: list[NotificationChannel] = Field(
        default_factory=lambda: [NotificationChannel.IN_APP]
    )
    source_module: str = Field(default="notifications", max_length=48)
    source_entity_type: str | None = Field(default=None, max_length=48)
    source_entity_id: str | None = Field(default=None, max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)
    whatsapp_account_id: str | None = Field(default=None, max_length=36)
    whatsapp_recipient_phone: str | None = Field(default=None, max_length=40)
    email_override: str | None = Field(default=None, max_length=255)
    webhook_endpoint_id: str | None = Field(default=None, max_length=36)


class NotificationPreferenceResponse(BaseModel):
    id: str
    organization_id: str
    user_id: str
    in_app_enabled: bool
    webhook_enabled: bool
    email_enabled: bool
    whatsapp_enabled: bool
    voice_alerts_enabled: bool
    webhook_endpoint_id: str | None
    email_address: str | None
    whatsapp_phone_masked: str | None
    muted_categories: list[str]
    updated_at: datetime


class NotificationPreferenceUpdateRequest(BaseModel):
    in_app_enabled: bool | None = None
    webhook_enabled: bool | None = None
    email_enabled: bool | None = None
    whatsapp_enabled: bool | None = None
    voice_alerts_enabled: bool | None = None
    webhook_endpoint_id: str | None = Field(default=None, max_length=36)
    email_address: str | None = Field(default=None, max_length=255)
    whatsapp_phone: str | None = Field(default=None, max_length=40)
    muted_categories: list[str] | None = None
