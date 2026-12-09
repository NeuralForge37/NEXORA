"""SQLAlchemy models for Telegram Bot, Gmail Workspace, and Unified Omnichannel Inbox."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ChannelType(StrEnum):
    WHATSAPP = "WHATSAPP"
    TELEGRAM = "TELEGRAM"
    GMAIL = "GMAIL"
    WEB_CHAT = "WEB_CHAT"


class ChannelConnectionStatus(StrEnum):
    NOT_CONNECTED = "NOT_CONNECTED"
    SIMULATION = "SIMULATION"
    CONNECTED = "CONNECTED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    ERROR = "ERROR"


class InboxStatus(StrEnum):
    OPEN = "OPEN"
    AI_HANDLED = "AI_HANDLED"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"
    RESOLVED = "RESOLVED"


class TelegramBotConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant-scoped Telegram Bot connection backed by AES-256-GCM Vault."""

    __tablename__ = "telegram_bot_connections"
    __table_args__ = (Index("ix_tg_bot_org_status", "organization_id", "connection_status"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    bot_username: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bot_token_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    masked_token_preview: Mapped[str] = mapped_column(String(64), nullable=False, default="***")
    webhook_secret_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    default_agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    connection_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ChannelConnectionStatus.SIMULATION.value
    )
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class GmailConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant-scoped Gmail / Google Workspace OAuth connection backed by AES-256-GCM Vault."""

    __tablename__ = "gmail_connections"
    __table_args__ = (Index("ix_gmail_org_status", "organization_id", "connection_status"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    account_email: Mapped[str] = mapped_column(String(255), nullable=False)
    access_token_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    refresh_token_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    scopes: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose",
    )
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    require_approval_to_send: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    default_agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    connection_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ChannelConnectionStatus.SIMULATION.value
    )
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class InboxConversation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Unified omnichannel conversation thread scoped strictly to an organization."""

    __tablename__ = "inbox_conversations"
    __table_args__ = (
        Index("ix_inbox_conv_org_channel", "organization_id", "channel", "status"),
        Index("ix_inbox_conv_ext", "organization_id", "channel", "external_thread_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    channel_connection_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    external_thread_id: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False, default="Customer")
    customer_handle_masked: Mapped[str] = mapped_column(String(160), nullable=False, default="***")
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=InboxStatus.OPEN.value)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM")
    assigned_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    crm_contact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    labels_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_suggested_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class InboxMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Individual redacted message inside a Unified Inbox conversation."""

    __tablename__ = "inbox_messages"
    __table_args__ = (Index("ix_inbox_msg_conv_created", "conversation_id", "created_at"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("inbox_conversations.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # INBOUND / OUTBOUND / NOTE
    sender_type: Mapped[str] = mapped_column(String(24), nullable=False)  # CUSTOMER / AI_AGENT / HUMAN_OPERATOR / SYSTEM
    content_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    external_message_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False, default="NONE")
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="RECEIVED")
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    agent_execution_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
