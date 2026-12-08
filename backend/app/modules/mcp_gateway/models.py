"""SQLAlchemy 2.x models for Module 9 (MCP Gateway, Tool Governance & Exposure Policies)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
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

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class MCPTransportType(StrEnum):
    STREAMABLE_HTTP = "STREAMABLE_HTTP"
    STDIO = "STDIO"
    LOCAL_IN_MEMORY_TEST = "LOCAL_IN_MEMORY_TEST"


class MCPEnvironmentMode(StrEnum):
    SIMULATION = "SIMULATION"
    LOCAL = "LOCAL"
    SANDBOX = "SANDBOX"
    LIVE = "LIVE"


class MCPServerStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    DEGRADED = "DEGRADED"
    DISABLED = "DISABLED"
    FAILED = "FAILED"


class MCPApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class MCPTrustClassification(StrEnum):
    UNTRUSTED = "UNTRUSTED"
    LOCAL_TEST = "LOCAL_TEST"
    INTERNAL_TRUSTED = "INTERNAL_TRUSTED"
    EXTERNAL_REVIEWED = "EXTERNAL_REVIEWED"


class MCPHealthStatus(StrEnum):
    UNKNOWN = "UNKNOWN"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNHEALTHY = "UNHEALTHY"


class ToolRiskClass(StrEnum):
    READ_ONLY = "READ_ONLY"
    LOW_RISK_WRITE = "LOW_RISK_WRITE"
    SENSITIVE_WRITE = "SENSITIVE_WRITE"
    DESTRUCTIVE = "DESTRUCTIVE"
    EXTERNAL_COMMUNICATION = "EXTERNAL_COMMUNICATION"
    FINANCIAL_OR_HIGH_IMPACT = "FINANCIAL_OR_HIGH_IMPACT"


class PolicyDecision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


class ApprovalRequestStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CONSUMED = "CONSUMED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class MCPExecutionStatus(StrEnum):
    COMPLETED = "COMPLETED"
    DENIED = "DENIED"
    BLOCKED_APPROVAL_REQUIRED = "BLOCKED_APPROVAL_REQUIRED"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"
    CANCELLED = "CANCELLED"


class MCPServerRegistration(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization- and workspace-scoped MCP server registration with trust lifecycle."""

    __tablename__ = "mcp_servers"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_mcp_servers_org_slug"),
        Index("ix_mcp_servers_org_ws_status", "organization_id", "workspace_id", "status"),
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
    transport_type: Mapped[str] = mapped_column(String(32), nullable=False)
    environment_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default=MCPEnvironmentMode.LOCAL.value
    )
    connection_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    vault_secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=MCPServerStatus.DRAFT.value
    )
    approval_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=MCPApprovalStatus.PENDING.value
    )
    trust_classification: Mapped[str] = mapped_column(
        String(32), nullable=False, default=MCPTrustClassification.UNTRUSTED.value
    )
    health_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=MCPHealthStatus.UNKNOWN.value
    )
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    discovered_resources_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    discovered_prompts_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    last_connected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class MCPDiscoveredTool(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Discovered MCP tool stored with stable namespaced ID, schema fingerprint & risk policy."""

    __tablename__ = "mcp_discovered_tools"
    __table_args__ = (
        UniqueConstraint("organization_id", "namespaced_name", name="uq_mcp_tools_org_ns_name"),
        Index("ix_mcp_tools_org_server", "organization_id", "server_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    server_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False
    )
    namespaced_name: Mapped[str] = mapped_column(String(220), nullable=False)
    raw_tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_has_injection_signal: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    input_schema_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    schema_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_schema_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revalidation_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    risk_class: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ToolRiskClass.SENSITIVE_WRITE.value
    )
    required_permission: Mapped[str] = mapped_column(
        String(64), nullable=False, default="mcp:tools:execute"
    )
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class MCPApprovalRequest(Base, UUIDPrimaryKeyMixin):
    """Single-use, argument- and schema-bound human approval record for consequential MCP tools."""

    __tablename__ = "mcp_approval_requests"
    __table_args__ = (
        Index("ix_mcp_approvals_org_status", "organization_id", "status", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    server_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False
    )
    tool_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mcp_discovered_tools.id", ondelete="CASCADE"), nullable=False
    )
    requested_by: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    action_summary: Mapped[str] = mapped_column(Text, nullable=False)
    arguments_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    arguments_preview_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ApprovalRequestStatus.PENDING.value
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


class MCPExecutionRecord(Base, UUIDPrimaryKeyMixin):
    """Structured execution and policy trace for every authorized or blocked MCP invocation."""

    __tablename__ = "mcp_executions"
    __table_args__ = (
        Index("ix_mcp_executions_org_created", "organization_id", "created_at"),
        Index("ix_mcp_executions_org_server", "organization_id", "server_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    server_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mcp_servers.id", ondelete="CASCADE"), nullable=False
    )
    tool_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mcp_discovered_tools.id", ondelete="SET NULL"), nullable=True
    )
    namespaced_tool_name: Mapped[str] = mapped_column(String(220), nullable=False)
    caller_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="SET NULL"), nullable=True
    )
    approval_request_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mcp_approval_requests.id", ondelete="SET NULL"), nullable=True
    )
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    environment_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    policy_decision: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    arguments_summary_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    result_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MCPExposurePolicy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Explicit allowlist controlling which NEXORA read-only capabilities are exposed via MCP."""

    __tablename__ = "mcp_exposure_policies"
    __table_args__ = (
        UniqueConstraint("organization_id", "capability_key", name="uq_mcp_exposure_org_cap"),
        Index("ix_mcp_exposure_org", "organization_id", "is_enabled"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    capability_key: Mapped[str] = mapped_column(String(80), nullable=False)
    exposed_tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    risk_class: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ToolRiskClass.READ_ONLY.value
    )
    required_permission: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    exposure_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="LOCAL_ONLY")
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
