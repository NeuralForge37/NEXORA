"""SQLAlchemy models for Module 26 (AI Adoption & Training)."""

from __future__ import annotations

from datetime import datetime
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

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TrainingModule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped AI adoption and security training curriculum module."""

    __tablename__ = "training_modules"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_training_modules_org_slug"),
        Index("ix_training_modules_org_id", "organization_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="AI Governance")
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="FOUNDATION")
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_takeaways_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class AdoptionProgress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-user, per-module completion and adoption tracking record."""

    __tablename__ = "adoption_progress"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "user_id",
            "module_id",
            name="uq_adoption_progress_org_user_module",
        ),
        Index("ix_adoption_progress_org_dept", "organization_id", "department"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    module_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("training_modules.id", ondelete="CASCADE"), nullable=False
    )
    department: Mapped[str] = mapped_column(String(80), nullable=False, default="General")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="IN_PROGRESS")
    score_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
