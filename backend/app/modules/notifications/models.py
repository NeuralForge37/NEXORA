"""SQLAlchemy 2.x models for Module 20 (Omnichannel Notification Center)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class NotificationChannel(StrEnum):
    IN_APP = "IN_APP"
    WEBHOOK = "WEBHOOK"
    EMAIL = "EMAIL"
    WHATSAPP = "WHATSAPP"
    VOICE_ALERT = "VOICE_ALERT"


class NotificationSeverity(StrEnum):
    INFO = "INFO"
    WARNING = "WARNING"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class NotificationDeliveryStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class Notification(Base, UUIDPrimaryKeyMixin):
    """Organization- and user-scoped in-app notification record."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_org_recipient_read", "organization_id", "recipient_user_id", "is_read"),
        Index("ix_notifications_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    recipient_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="SYSTEM")
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default=NotificationSeverity.INFO.value
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_module: Mapped[str] = mapped_column(String(48), nullable=False, default="system")
    source_entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    source_entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class NotificationDelivery(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-channel delivery attempt, retry, and status record."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        Index("ix_notification_deliveries_org_notif", "organization_id", "notification_id"),
        Index("ix_notification_deliveries_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    notification_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    target_address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=NotificationDeliveryStatus.PENDING.value
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationPreference(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-user notification channel opt-in/opt-out and muted categories."""

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_notification_pref_org_user"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    webhook_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    voice_alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    webhook_endpoint_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("webhook_endpoints.id", ondelete="SET NULL"), nullable=True
    )
    email_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    whatsapp_phone_masked: Mapped[str | None] = mapped_column(String(40), nullable=True)
    muted_categories_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
