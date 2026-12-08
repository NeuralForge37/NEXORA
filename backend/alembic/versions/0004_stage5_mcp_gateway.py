"""Stage 5 MCP Gateway: Servers, Discovered Tools, Approvals, Executions, and Exposure Policies.

Revision ID: 0004_stage5_mcp_gateway
Revises: 0003_stage4_ai_core
Create Date: 2026-12-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_stage5_mcp_gateway"
down_revision: str | Sequence[str] | None = "0003_stage4_ai_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mcp_servers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("transport_type", sa.String(length=32), nullable=False),
        sa.Column("environment_mode", sa.String(length=24), nullable=False, server_default="LOCAL"),
        sa.Column("connection_config_json", sa.JSON(), nullable=False),
        sa.Column("vault_secret_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="DRAFT"),
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column(
            "trust_classification", sa.String(length=32), nullable=False, server_default="UNTRUSTED"
        ),
        sa.Column("health_status", sa.String(length=24), nullable=False, server_default="UNKNOWN"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("discovered_resources_json", sa.JSON(), nullable=False),
        sa.Column("discovered_prompts_json", sa.JSON(), nullable=False),
        sa.Column("last_connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_summary", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vault_secret_id"], ["vault_secrets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "slug", name="uq_mcp_servers_org_slug"),
    )
    op.create_index(
        "ix_mcp_servers_org_ws_status",
        "mcp_servers",
        ["organization_id", "workspace_id", "status"],
    )

    op.create_table(
        "mcp_discovered_tools",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("server_id", sa.String(length=36), nullable=False),
        sa.Column("namespaced_name", sa.String(length=220), nullable=False),
        sa.Column("raw_tool_name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "description_has_injection_signal",
            sa.Boolean(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("input_schema_json", sa.JSON(), nullable=False),
        sa.Column("output_metadata_json", sa.JSON(), nullable=False),
        sa.Column("schema_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("approved_schema_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("revalidation_required", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("risk_class", sa.String(length=32), nullable=False, server_default="SENSITIVE_WRITE"),
        sa.Column(
            "required_permission",
            sa.String(length=64),
            nullable=False,
            server_default="mcp:tools:execute",
        ),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("last_discovered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["server_id"], ["mcp_servers.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "namespaced_name", name="uq_mcp_tools_org_ns_name"),
    )
    op.create_index("ix_mcp_tools_org_server", "mcp_discovered_tools", ["organization_id", "server_id"])

    op.create_table(
        "mcp_approval_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("server_id", sa.String(length=36), nullable=False),
        sa.Column("tool_id", sa.String(length=36), nullable=False),
        sa.Column("requested_by", sa.String(length=36), nullable=False),
        sa.Column("action_summary", sa.Text(), nullable=False),
        sa.Column("arguments_sha256", sa.String(length=64), nullable=False),
        sa.Column("schema_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("arguments_preview_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("decided_by", sa.String(length=36), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["server_id"], ["mcp_servers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tool_id"], ["mcp_discovered_tools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_mcp_approvals_org_status",
        "mcp_approval_requests",
        ["organization_id", "status", "created_at"],
    )

    op.create_table(
        "mcp_executions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("server_id", sa.String(length=36), nullable=False),
        sa.Column("tool_id", sa.String(length=36), nullable=True),
        sa.Column("namespaced_tool_name", sa.String(length=220), nullable=False),
        sa.Column("caller_user_id", sa.String(length=36), nullable=True),
        sa.Column("agent_id", sa.String(length=36), nullable=True),
        sa.Column("approval_request_id", sa.String(length=36), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("environment_mode", sa.String(length=24), nullable=False),
        sa.Column("policy_decision", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("arguments_summary_json", sa.JSON(), nullable=False),
        sa.Column("result_summary_json", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["server_id"], ["mcp_servers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tool_id"], ["mcp_discovered_tools.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["caller_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["agent_id"], ["ai_agents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["approval_request_id"], ["mcp_approval_requests.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mcp_executions_org_created", "mcp_executions", ["organization_id", "created_at"])
    op.create_index("ix_mcp_executions_org_server", "mcp_executions", ["organization_id", "server_id"])

    op.create_table(
        "mcp_exposure_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("workspace_id", sa.String(length=36), nullable=True),
        sa.Column("capability_key", sa.String(length=80), nullable=False),
        sa.Column("exposed_tool_name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("risk_class", sa.String(length=32), nullable=False, server_default="READ_ONLY"),
        sa.Column("required_permission", sa.String(length=64), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("exposure_mode", sa.String(length=24), nullable=False, server_default="LOCAL_ONLY"),
        sa.Column("updated_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "capability_key", name="uq_mcp_exposure_org_cap"),
    )
    op.create_index("ix_mcp_exposure_org", "mcp_exposure_policies", ["organization_id", "is_enabled"])


def downgrade() -> None:
    op.drop_index("ix_mcp_exposure_org", table_name="mcp_exposure_policies")
    op.drop_table("mcp_exposure_policies")
    op.drop_index("ix_mcp_executions_org_server", table_name="mcp_executions")
    op.drop_index("ix_mcp_executions_org_created", table_name="mcp_executions")
    op.drop_table("mcp_executions")
    op.drop_index("ix_mcp_approvals_org_status", table_name="mcp_approval_requests")
    op.drop_table("mcp_approval_requests")
    op.drop_index("ix_mcp_tools_org_server", table_name="mcp_discovered_tools")
    op.drop_table("mcp_discovered_tools")
    op.drop_index("ix_mcp_servers_org_ws_status", table_name="mcp_servers")
    op.drop_table("mcp_servers")
