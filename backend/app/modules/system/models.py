"""SQLAlchemy models for Module 23 (Deployment & Environment Management — Feature Flags)."""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class FeatureFlag(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped feature flag controlled by system administrators."""

    __tablename__ = "feature_flags"
    __table_args__ = (
        UniqueConstraint("organization_id", "flag_key", name="uq_feature_flags_org_key"),
        Index("ix_feature_flags_org_id", "organization_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    flag_key: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    environment_scope: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL")
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
