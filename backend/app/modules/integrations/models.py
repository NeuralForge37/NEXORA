"""SQLAlchemy 2.x models for Module 13 (API Connectors, Webhooks & Idempotency)."""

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


class ConnectorAuthType(StrEnum):
    NONE = "NONE"
    API_KEY_VAULT = "API_KEY_VAULT"
    BEARER_VAULT = "BEARER_VAULT"


class ConnectorStatus(StrEnum):
    ENABLED = "ENABLED"
    DISABLED = "DISABLED"


class WebhookDirection(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"


class WebhookDeliveryStatus(StrEnum):
    RECEIVED = "RECEIVED"
    DUPLICATE = "DUPLICATE"
    REJECTED = "REJECTED"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    RETRY_PENDING = "RETRY_PENDING"


class IdempotencyStatus(StrEnum):
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class APIConnector(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization- and workspace-scoped authorized outbound REST API connector."""

    __tablename__ = "api_connectors"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_api_connectors_org_slug"),
        Index("ix_api_connectors_org_ws_status", "organization_id", "workspace_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    auth_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ConnectorAuthType.NONE.value
    )
    auth_header_name: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Authorization"
    )
    vault_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    allowed_methods_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    allowed_endpoint_patterns_json: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="LOCAL")
    trusted_local_infra: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    max_response_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=65536)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ConnectorStatus.ENABLED.value
    )
    health_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WebhookEndpoint(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Registered inbound or outbound HMAC-SHA256 signed webhook endpoint."""

    __tablename__ = "webhook_endpoints"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_webhook_endpoints_org_slug"),
        Index("ix_webhook_endpoints_org_dir", "organization_id", "direction"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    target_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    trusted_local_infra: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vault_secret_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="RESTRICT"), nullable=False
    )
    allowed_events_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    target_workflow_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="LOCAL")
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class WebhookDelivery(Base, UUIDPrimaryKeyMixin):
    """Auditable delivery record for inbound & outbound webhook events (no raw secrets)."""

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        Index("ix_webhook_deliveries_org_created", "organization_id", "created_at"),
        Index("ix_webhook_deliveries_wh_idem", "webhook_id", "idempotency_key"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    webhook_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_summary_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    workflow_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IdempotencyRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped idempotency ledger preventing duplicate side effects."""

    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "source",
            "idempotency_key",
            name="uq_idempotency_org_source_key",
        ),
        Index("ix_idempotency_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=IdempotencyStatus.PROCESSING.value
    )
    result_ref_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
