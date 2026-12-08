"""SQLAlchemy 2.x models for Module 19 (Data Import & Export Jobs)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow


class ImportEntityType(StrEnum):
    CRM_COMPANIES = "crm_companies"
    CRM_CONTACTS = "crm_contacts"
    CRM_LEADS = "crm_leads"
    OPS_TASKS = "ops_tasks"


class ExportEntityType(StrEnum):
    CRM_COMPANIES = "crm_companies"
    CRM_CONTACTS = "crm_contacts"
    CRM_LEADS = "crm_leads"
    CRM_OPPORTUNITIES = "crm_opportunities"
    OPS_TASKS = "ops_tasks"


class DuplicateStrategy(StrEnum):
    SKIP = "SKIP"
    ERROR = "ERROR"


class ImportJobStatus(StrEnum):
    PREVIEWED = "PREVIEWED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"


class DataImportJob(Base, UUIDPrimaryKeyMixin):
    """Tracks CSV import attempts, validation summaries, and rollback outcomes."""

    __tablename__ = "data_import_jobs"
    __table_args__ = (
        Index("ix_data_import_jobs_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    filename: Mapped[str] = mapped_column(String(180), nullable=False)
    duplicate_strategy: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DuplicateStrategy.SKIP.value
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DataExportJob(Base, UUIDPrimaryKeyMixin):
    """Tracks authorized data exports for auditability."""

    __tablename__ = "data_export_jobs"
    __table_args__ = (
        Index("ix_data_export_jobs_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
