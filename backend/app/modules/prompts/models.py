"""SQLAlchemy 2.x models for Module 7 (Prompt Engineering Studio)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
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


class PromptVersionStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class PromptTemplate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped prompt template container with version metadata."""

    __tablename__ = "prompt_templates"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_prompt_templates_org_slug"),
        Index("ix_prompt_templates_org_cat", "organization_id", "category"),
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
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    tags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    latest_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class PromptVersion(Base, UUIDPrimaryKeyMixin):
    """Immutable-once-published versioned prompt definition."""

    __tablename__ = "prompt_versions"
    __table_args__ = (
        UniqueConstraint(
            "template_id", "version_number", name="uq_prompt_versions_template_num"
        ),
        Index("ix_prompt_versions_org_tpl", "organization_id", "template_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    template_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("prompt_templates.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PromptVersionStatus.DRAFT.value
    )
    template_text: Mapped[str] = mapped_column(Text, nullable=False)
    variables_schema_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    changelog: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
