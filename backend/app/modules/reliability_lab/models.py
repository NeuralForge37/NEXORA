"""SQLAlchemy 2.x models for Module 28 (NEXORA AI Reliability Lab RL-1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ReliabilitySuite(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped built-in or custom declarative reliability evaluation suite."""

    __tablename__ = "reliability_suites"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_reliability_suite_org_slug"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, default="COMPOSITE")
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cases_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    thresholds_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ReliabilityRun(Base, UUIDPrimaryKeyMixin):
    """Historical record of an AI Reliability Lab evaluation execution."""

    __tablename__ = "reliability_runs"
    __table_args__ = (Index("ix_reliability_runs_org_started", "organization_id", "started_at"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    suite_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("reliability_suites.id", ondelete="SET NULL"), nullable=True
    )
    suite_slug: Mapped[str] = mapped_column(String(100), nullable=False)
    suite_name: Mapped[str] = mapped_column(String(160), nullable=False)
    target_ref: Mapped[str] = mapped_column(String(140), nullable=False, default="nexora-sim-core")
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    provider_label: Mapped[str] = mapped_column(
        String(64), nullable=False, default="SIMULATION_BASED"
    )
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dataset_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    release_gate_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    severity_counts_json: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False, default=dict)
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True, default=dict)
    triggered_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ReliabilityCaseResult(Base, UUIDPrimaryKeyMixin):
    """Per-case scored outcome and redacted evidence inside a ReliabilityRun."""

    __tablename__ = "reliability_case_results"
    __table_args__ = (Index("ix_reliability_case_results_org_run", "organization_id", "run_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reliability_runs.id", ondelete="CASCADE"), nullable=False
    )
    case_key: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    remediation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ReliabilityReport(Base, UUIDPrimaryKeyMixin):
    """Persisted, redacted, SHA-256 hashed evaluation report artifact."""

    __tablename__ = "reliability_reports"
    __table_args__ = (
        UniqueConstraint("organization_id", "run_id", name="uq_reliability_report_org_run"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reliability_runs.id", ondelete="CASCADE"), nullable=False
    )
    report_format: Mapped[str] = mapped_column(
        String(32), nullable=False, default="JSON_AND_MARKDOWN"
    )
    report_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    markdown_body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
