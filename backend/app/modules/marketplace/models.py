"""SQLAlchemy 2.x model for Module 27 (Automation Platform Provider Connections)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AutomationProviderConnection(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped connection to n8n, Make, or Zapier with approval & mode separation."""

    __tablename__ = "automation_provider_connections"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_auto_provider_org_slug"),
        Index("ix_auto_provider_org_key", "organization_id", "provider_key"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    provider_key: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    vault_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    last_health_status: Mapped[str] = mapped_column(String(24), nullable=False, default="UNKNOWN")
    last_error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
