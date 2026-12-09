"""SQLAlchemy 2.x models for Module 5 (AI Agent Engine & Multi-Agent Operations)."""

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


class AgentRoleType(StrEnum):
    GENERAL = "GENERAL"
    COORDINATOR = "COORDINATOR"
    SPECIALIST = "SPECIALIST"


class AgentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ExecutionStatus(StrEnum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    BLOCKED_APPROVAL_REQUIRED = "BLOCKED_APPROVAL_REQUIRED"


class AIAgent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization- and workspace-scoped AI agent configuration."""

    __tablename__ = "ai_agents"
    __table_args__ = (
        Index("ix_ai_agents_org_ws_status", "organization_id", "workspace_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    role_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=AgentRoleType.GENERAL.value
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="simulation")
    model_name: Mapped[str] = mapped_column(
        String(80), nullable=False, default="nexora-sim-deterministic-v1"
    )
    prompt_template_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    system_instructions: Mapped[str] = mapped_column(Text, nullable=False, default="")
    allowed_tools_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    max_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    output_schema_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=AgentStatus.ACTIVE.value
    )
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class AgentExecution(Base, UUIDPrimaryKeyMixin):
    """Recorded single-agent execution lifecycle with usage, status, and failure reasons."""

    __tablename__ = "agent_executions"
    __table_args__ = (
        Index("ix_agent_executions_org_created", "organization_id", "created_at"),
        Index("ix_agent_executions_org_agent", "organization_id", "agent_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    output_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    structured_output_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    rounds_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_calls_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentExecutionStep(Base, UUIDPrimaryKeyMixin):
    """Detailed redacted trace step (LLM call, tool invocation, approval gate, or guardrail)."""

    __tablename__ = "agent_execution_steps"
    __table_args__ = (
        Index("ix_agent_steps_org_exec", "organization_id", "execution_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    execution_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_executions.id", ondelete="CASCADE"), nullable=False
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[str] = mapped_column(String(32), nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    input_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class MultiAgentRun(Base, UUIDPrimaryKeyMixin):
    """Controlled coordinator -> bounded specialist multi-agent workflow execution record."""

    __tablename__ = "multi_agent_runs"
    __table_args__ = (
        Index("ix_multi_agent_runs_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    coordinator_agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False
    )
    specialist_agent_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_input: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    delegations_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_delegations: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="SIMULATION")
    final_result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentMemorySession(Base, UUIDPrimaryKeyMixin):
    """Tenant-scoped persistent conversation memory session for an AI agent."""

    __tablename__ = "agent_memory_sessions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "agent_id",
            "session_key",
            name="uq_agent_memory_org_agent_session",
        ),
        Index("ix_agent_memory_sessions_org_agent", "organization_id", "agent_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="CASCADE"), nullable=False
    )
    session_key: Mapped[str] = mapped_column(String(80), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AgentMemoryMessage(Base, UUIDPrimaryKeyMixin):
    """Secret-redacted conversation turn belonging to an AgentMemorySession."""

    __tablename__ = "agent_memory_messages"
    __table_args__ = (
        Index("ix_agent_memory_msgs_org_session_created", "organization_id", "session_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_memory_sessions.id", ondelete="CASCADE"), nullable=False
    )
    execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("agent_executions.id", ondelete="SET NULL"), nullable=True
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
