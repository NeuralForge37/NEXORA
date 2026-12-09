"""SQLAlchemy models for Free Beta capacity configuration and atomic daily usage counters."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow


class BetaCapacityConfig(Base):
    """Owner-controlled Free Beta capacity and resource limit settings (singleton row)."""

    __tablename__ = "beta_capacity_config"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default="default")
    beta_signups_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_beta_users: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    max_beta_organizations: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    user_daily_agent_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    org_daily_agent_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    user_daily_workflow_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    org_daily_workflow_runs: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    user_daily_ai_requests: Mapped[int] = mapped_column(Integer, nullable=False, default=40)
    max_concurrent_executions: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    max_execution_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    max_upload_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=524288)
    max_workflow_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class BetaUsageCounter(Base, UUIDPrimaryKeyMixin):
    """Atomic per-user, per-organization daily usage counter for beta quota enforcement."""

    __tablename__ = "beta_usage_counters"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "user_id",
            "metric_key",
            "usage_date",
            name="uq_beta_usage_org_user_metric_day",
        ),
        Index("ix_beta_usage_org_metric_day", "organization_id", "metric_key", "usage_date"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    metric_key: Mapped[str] = mapped_column(String(40), nullable=False)
    usage_date: Mapped[str] = mapped_column(String(16), nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
