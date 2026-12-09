"""SQLAlchemy models for Module 24 (Documentation & Onboarding)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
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

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class OnboardingChecklistItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Persistent organization-scoped onboarding checklist step."""

    __tablename__ = "onboarding_checklists"
    __table_args__ = (
        UniqueConstraint("organization_id", "step_key", name="uq_onboarding_org_step"),
        Index("ix_onboarding_org_order", "organization_id", "sort_order"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    step_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="Setup")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    route_path: Mapped[str] = mapped_column(String(120), nullable=False, default="/dashboard")
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completed_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
