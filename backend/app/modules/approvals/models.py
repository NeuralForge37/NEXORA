"""SQLAlchemy 2.x models for Module 16 (Unified Human Approval Center)."""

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


class ApprovalSourceModule(StrEnum):
    MCP_GATEWAY = "mcp_gateway"
    WORKFLOWS = "workflows"
    WHATSAPP = "whatsapp"
    VOICE = "voice"
    MANUAL_HIGH_RISK = "manual_high_risk"


class ApprovalRiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class UnifiedApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    CONSUMED = "CONSUMED"


class ApprovalExecutionStatus(StrEnum):
    NONE = "NONE"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"


class UnifiedApprovalRequest(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Centralized, payload-bound, single-use human approval record across all modules."""

    __tablename__ = "unified_approval_requests"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_unified_approval_org_idemp"),
        Index("ix_unified_approvals_org_status", "organization_id", "status", "created_at"),
        Index(
            "ix_unified_approvals_org_source",
            "organization_id",
            "source_module",
            "source_entity_id",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    source_module: Mapped[str] = mapped_column(String(40), nullable=False)
    source_entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    source_entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ApprovalRiskLevel.HIGH.value
    )
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_preview_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=UnifiedApprovalStatus.PENDING.value
    )
    requested_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    assigned_approver_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    prevent_self_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    decided_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_to_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    escalation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ApprovalExecutionStatus.NONE.value
    )
    execution_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)


class UnifiedApprovalEvent(Base, UUIDPrimaryKeyMixin):
    """Immutable event timeline for every state change on a unified approval."""

    __tablename__ = "unified_approval_events"
    __table_args__ = (
        Index(
            "ix_unified_approval_events_org_appr",
            "organization_id",
            "approval_id",
            "created_at",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    approval_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("unified_approval_requests.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
