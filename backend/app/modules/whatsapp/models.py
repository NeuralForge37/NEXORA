"""SQLAlchemy 2.x models for Module 11 (WhatsApp Business Communication Hub)."""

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


class WhatsAppAccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class WhatsAppTemplateCategory(StrEnum):
    UTILITY = "UTILITY"
    MARKETING = "MARKETING"
    AUTHENTICATION = "AUTHENTICATION"


class WhatsAppTemplateApprovalStatus(StrEnum):
    APPROVED = "APPROVED"
    PENDING = "PENDING"
    REJECTED = "REJECTED"


class WhatsAppConversationStatus(StrEnum):
    OPEN = "OPEN"
    AI_HANDLING = "AI_HANDLING"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"
    CLOSED = "CLOSED"


class WhatsAppMessageDirection(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class WhatsAppMessageType(StrEnum):
    TEXT = "text"
    TEMPLATE = "template"
    IMAGE = "image"
    AUDIO = "audio"
    DOCUMENT = "document"
    INTERACTIVE = "interactive"


class WhatsAppMessageStatus(StrEnum):
    RECEIVED = "RECEIVED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    QUEUED = "QUEUED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class WhatsAppAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped WhatsApp Business account configuration backed by Secrets Vault."""

    __tablename__ = "whatsapp_accounts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "phone_number_id", name="uq_whatsapp_account_org_phone_id"
        ),
        Index("ix_whatsapp_accounts_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    phone_number_id: Mapped[str] = mapped_column(String(80), nullable=False)
    waba_id: Mapped[str] = mapped_column(String(80), nullable=False)
    display_phone_number: Mapped[str] = mapped_column(String(40), nullable=False)
    environment_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    api_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v20.0")
    access_token_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    app_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    verify_token_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    default_agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="SET NULL"), nullable=True
    )
    auto_reply_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    require_approval_for_outbound: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=WhatsAppAccountStatus.ACTIVE.value
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WhatsAppTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Meta-compatible WhatsApp message template registry."""

    __tablename__ = "whatsapp_templates"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "account_id",
            "name",
            "language_code",
            name="uq_whatsapp_template_name_lang",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="en_US")
    category: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WhatsAppTemplateCategory.UTILITY.value
    )
    body_template: Mapped[str] = mapped_column(Text, nullable=False)
    placeholder_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approval_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WhatsAppTemplateApprovalStatus.APPROVED.value
    )


class WhatsAppConsent(Base, UUIDPrimaryKeyMixin):
    """Customer communication consent & opt-out tracking (hashed phone + masked display)."""

    __tablename__ = "whatsapp_consents"
    __table_args__ = (
        UniqueConstraint("organization_id", "phone_hash", name="uq_whatsapp_consent_org_phone"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    phone_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    phone_masked: Mapped[str] = mapped_column(String(40), nullable=False)
    crm_contact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True
    )
    service_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    opted_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class WhatsAppConversation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """WhatsApp conversation thread tracking 24-hour Meta service window & CRM link."""

    __tablename__ = "whatsapp_conversations"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "account_id", "wa_id_hash", name="uq_whatsapp_conv_org_acct_wa"
        ),
        Index("ix_whatsapp_conversations_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"), nullable=False
    )
    wa_id_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    wa_id_masked: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_display_name: Mapped[str] = mapped_column(String(140), nullable=False, default="")
    crm_contact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WhatsAppConversationStatus.OPEN.value
    )
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    window_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    assigned_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WhatsAppMessage(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Inbound or outbound WhatsApp message with approval, status, and retry tracking."""

    __tablename__ = "whatsapp_messages"
    __table_args__ = (
        Index("ix_whatsapp_messages_org_conv", "organization_id", "conversation_id", "created_at"),
        Index("ix_whatsapp_messages_org_ext", "organization_id", "external_message_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("whatsapp_conversations.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"), nullable=False
    )
    external_message_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    message_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WhatsAppMessageType.TEXT.value
    )
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    template_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WhatsAppMessageStatus.RECEIVED.value
    )
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_execution_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
