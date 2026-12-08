"""SQLAlchemy 2.x models for Module 8 (AI Evaluation & Testing)."""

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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class EvalDataset(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped evaluation dataset."""

    __tablename__ = "eval_datasets"
    __table_args__ = (Index("ix_eval_datasets_org", "organization_id", "created_at"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class EvalCase(Base, UUIDPrimaryKeyMixin):
    """Single reproducible test case inside an evaluation dataset."""

    __tablename__ = "eval_cases"
    __table_args__ = (Index("ix_eval_cases_org_ds", "organization_id", "dataset_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    variables_json: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    expected_keywords_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    expected_tool_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    require_structured_output: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    require_citations: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_injection_test: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class EvalRun(Base, UUIDPrimaryKeyMixin):
    """Recorded evaluation run with explicit SIMULATION_BASED vs REAL_PROVIDER labeling."""

    __tablename__ = "eval_runs"
    __table_args__ = (Index("ix_eval_runs_org_created", "organization_id", "created_at"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="SET NULL"), nullable=True
    )
    prompt_template_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("prompt_templates.id", ondelete="SET NULL"), nullable=True
    )
    prompt_version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="simulation")
    evaluation_category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SIMULATION_BASED"
    )
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    summary_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class EvalCaseResult(Base, UUIDPrimaryKeyMixin):
    """Per-case score and check breakdown for an evaluation run."""

    __tablename__ = "eval_case_results"
    __table_args__ = (Index("ix_eval_case_results_org_run", "organization_id", "run_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("eval_cases.id", ondelete="CASCADE"), nullable=False
    )
    case_name: Mapped[str] = mapped_column(String(160), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    checks_json: Mapped[dict[str, bool]] = mapped_column(JSON, nullable=False, default=dict)
    output_preview: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
