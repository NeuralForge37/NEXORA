"""Competitive gap closure: tenant-scoped persistent agent conversation memory tables."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0011_competitive_gap_closure"
down_revision = "0010_free_beta_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_memory_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workspace_id",
            sa.String(length=36),
            sa.ForeignKey("workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "agent_id",
            sa.String(length=36),
            sa.ForeignKey("ai_agents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("session_key", sa.String(length=80), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "agent_id",
            "session_key",
            name="uq_agent_memory_org_agent_session",
        ),
    )
    op.create_index(
        "ix_agent_memory_sessions_org_agent",
        "agent_memory_sessions",
        ["organization_id", "agent_id"],
    )

    op.create_table(
        "agent_memory_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("agent_memory_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "execution_id",
            sa.String(length=36),
            sa.ForeignKey("agent_executions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("content_redacted", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_agent_memory_msgs_org_session_created",
        "agent_memory_messages",
        ["organization_id", "session_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_agent_memory_msgs_org_session_created", table_name="agent_memory_messages")
    op.drop_table("agent_memory_messages")
    op.drop_index("ix_agent_memory_sessions_org_agent", table_name="agent_memory_sessions")
    op.drop_table("agent_memory_sessions")
