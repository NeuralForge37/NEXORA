"""SQLAlchemy 2.x models for Module 3 (Business Operations Management)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ProjectStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ON_HOLD = "ON_HOLD"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class TaskStatus(StrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    IN_REVIEW = "IN_REVIEW"
    BLOCKED = "BLOCKED"
    DONE = "DONE"
    CANCELLED = "CANCELLED"


class TaskPriority(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


DEFAULT_TASK_TRANSITIONS: dict[str, list[str]] = {
    TaskStatus.TODO.value: [
        TaskStatus.IN_PROGRESS.value,
        TaskStatus.BLOCKED.value,
        TaskStatus.CANCELLED.value,
    ],
    TaskStatus.IN_PROGRESS.value: [
        TaskStatus.IN_REVIEW.value,
        TaskStatus.BLOCKED.value,
        TaskStatus.DONE.value,
        TaskStatus.CANCELLED.value,
    ],
    TaskStatus.IN_REVIEW.value: [
        TaskStatus.IN_PROGRESS.value,
        TaskStatus.DONE.value,
        TaskStatus.BLOCKED.value,
    ],
    TaskStatus.BLOCKED.value: [
        TaskStatus.IN_PROGRESS.value,
        TaskStatus.CANCELLED.value,
    ],
    TaskStatus.DONE.value: [TaskStatus.IN_PROGRESS.value],
    TaskStatus.CANCELLED.value: [],
}


class OpsWorkflow(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operational workflow defining controlled task statuses and allowed transitions."""

    __tablename__ = "ops_workflows"
    __table_args__ = (Index("ix_ops_workflows_org_ws", "organization_id", "workspace_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    statuses_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    transitions_json: Mapped[dict[str, list[str]]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class OpsProject(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operational project grouping tasks inside an organization/workspace."""

    __tablename__ = "ops_projects"
    __table_args__ = (Index("ix_ops_projects_org_ws", "organization_id", "workspace_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    workflow_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ops_workflows.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ProjectStatus.ACTIVE.value
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class OpsTask(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operational task or subtask with controlled workflow transitions and due dates."""

    __tablename__ = "ops_tasks"
    __table_args__ = (
        Index("ix_ops_tasks_org_status", "organization_id", "status"),
        Index("ix_ops_tasks_org_assignee", "organization_id", "assignee_user_id"),
        Index("ix_ops_tasks_org_due", "organization_id", "due_at"),
        Index("ix_ops_tasks_org_ws", "organization_id", "workspace_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ops_projects.id", ondelete="SET NULL"), nullable=True
    )
    parent_task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ops_tasks.id", ondelete="SET NULL"), nullable=True
    )
    workflow_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ops_workflows.id", ondelete="SET NULL"), nullable=True
    )
    related_entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    related_entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=TaskStatus.TODO.value)
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TaskPriority.MEDIUM.value
    )
    assignee_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reporter_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OpsTaskComment(Base, UUIDPrimaryKeyMixin):
    """Comment thread entry on an operational task."""

    __tablename__ = "ops_task_comments"
    __table_args__ = (Index("ix_ops_task_comments_org_task", "organization_id", "task_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ops_tasks.id", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class OpsTaskActivity(Base, UUIDPrimaryKeyMixin):
    """Status transition and assignment history for operational tasks."""

    __tablename__ = "ops_task_activities"
    __table_args__ = (
        Index("ix_ops_task_activities_org_task", "organization_id", "task_id"),
        Index("ix_ops_task_activities_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ops_tasks.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    summary: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class OpsNotificationEvent(Base, UUIDPrimaryKeyMixin):
    """Extensible internal notification hook record (never fakes external delivery)."""

    __tablename__ = "ops_notification_events"
    __table_args__ = (
        Index("ix_ops_notifications_org_recipient", "organization_id", "recipient_user_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ops_tasks.id", ondelete="CASCADE"), nullable=False
    )
    recipient_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(String(300), nullable=False)
    delivery_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SIMULATION_INTERNAL"
    )
    external_delivered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
