"""SQLAlchemy 2.x models for Module 10 (Workflow Automation Center & Runs)."""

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


class WorkflowStatus(StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    DISABLED = "DISABLED"
    ARCHIVED = "ARCHIVED"


class WorkflowTriggerType(StrEnum):
    MANUAL = "MANUAL"
    INBOUND_WEBHOOK = "INBOUND_WEBHOOK"
    INTERNAL_EVENT = "INTERNAL_EVENT"
    SCHEDULED = "SCHEDULED"
    EXTERNAL_INTEGRATION = "EXTERNAL_INTEGRATION"


class WorkflowRunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    RETRY_PENDING = "RETRY_PENDING"
    BLOCKED = "BLOCKED"


class WorkflowStepStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    SKIPPED_BRANCH = "SKIPPED_BRANCH"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    BLOCKED = "BLOCKED"
    CANCELLED = "CANCELLED"


class AutomationWorkflow(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization- and workspace-scoped workflow container with version & environment state."""

    __tablename__ = "automation_workflows"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_auto_workflows_org_slug"),
        Index("ix_auto_workflows_org_ws_status", "organization_id", "workspace_id", "status"),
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
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WorkflowStatus.DRAFT.value
    )
    latest_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AutomationWorkflowVersion(Base, UUIDPrimaryKeyMixin):
    """Immutable-once-published workflow definition snapshot."""

    __tablename__ = "automation_workflow_versions"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id", "version_number", name="uq_auto_wf_versions_wf_num"
        ),
        Index("ix_auto_wf_versions_org_wf", "organization_id", "workflow_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("automation_workflows.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=WorkflowStatus.DRAFT.value
    )
    trigger_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    changelog: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AutomationWorkflowRun(Base, UUIDPrimaryKeyMixin):
    """Recorded execution of a specific workflow version with correlation & audit context."""

    __tablename__ = "automation_workflow_runs"
    __table_args__ = (
        Index("ix_auto_wf_runs_org_created", "organization_id", "created_at"),
        Index("ix_auto_wf_runs_org_wf", "organization_id", "workflow_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("automation_workflows.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    input_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    nesting_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AutomationWorkflowStepRun(Base, UUIDPrimaryKeyMixin):
    """Per-step execution trace with redacted input/output metadata."""

    __tablename__ = "automation_workflow_step_runs"
    __table_args__ = (
        Index("ix_auto_wf_steps_org_run", "organization_id", "run_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("automation_workflow_runs.id", ondelete="CASCADE"), nullable=False
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    step_id: Mapped[str] = mapped_column(String(80), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_class: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    approval_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AutomationWorkflowApproval(Base, UUIDPrimaryKeyMixin):
    """Single-use, argument-hashed, workflow-version-bound human approval record."""

    __tablename__ = "automation_workflow_approvals"
    __table_args__ = (
        Index("ix_auto_wf_approvals_org_status", "organization_id", "status", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    workflow_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("automation_workflows.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("automation_workflow_runs.id", ondelete="CASCADE"), nullable=False
    )
    step_id: Mapped[str] = mapped_column(String(80), nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments_preview_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    requested_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
