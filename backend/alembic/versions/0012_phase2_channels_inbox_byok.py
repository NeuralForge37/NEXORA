"""Phase 2: BYOK custom base_url + Telegram Bot, Gmail Workspace & Unified Inbox tables."""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0012_phase2_channels_inbox_byok"
down_revision = "0011_competitive_gap_closure"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("ai_provider_credentials") as batch_op:
        batch_op.add_column(sa.Column("base_url", sa.String(length=500), nullable=True))

    op.create_table(
        "telegram_bot_connections",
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
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("bot_username", sa.String(length=120), nullable=True),
        sa.Column(
            "bot_token_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("masked_token_preview", sa.String(length=64), nullable=False, server_default="***"),
        sa.Column("webhook_secret_hash", sa.String(length=128), nullable=False),
        sa.Column("default_agent_id", sa.String(length=36), nullable=True),
        sa.Column("auto_reply_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("environment_mode", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("connection_status", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_tg_bot_org_status", "telegram_bot_connections", ["organization_id", "connection_status"]
    )

    op.create_table(
        "gmail_connections",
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
        sa.Column("account_email", sa.String(length=255), nullable=False),
        sa.Column(
            "access_token_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "refresh_token_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scopes", sa.String(length=500), nullable=False),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("require_approval_to_send", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("default_agent_id", sa.String(length=36), nullable=True),
        sa.Column("environment_mode", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("connection_status", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_gmail_org_status", "gmail_connections", ["organization_id", "connection_status"]
    )

    op.create_table(
        "inbox_conversations",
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
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("channel_connection_id", sa.String(length=36), nullable=True),
        sa.Column("external_thread_id", sa.String(length=160), nullable=False),
        sa.Column("customer_name", sa.String(length=160), nullable=False, server_default="Customer"),
        sa.Column("customer_handle_masked", sa.String(length=160), nullable=False, server_default="***"),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="OPEN"),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="MEDIUM"),
        sa.Column(
            "assigned_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("crm_contact_id", sa.String(length=36), nullable=True),
        sa.Column("labels_json", sa.JSON(), nullable=False),
        sa.Column("ai_summary", sa.Text(), nullable=True),
        sa.Column("ai_suggested_reply", sa.Text(), nullable=True),
        sa.Column("auto_reply_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("environment_mode", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_inbox_conv_org_channel", "inbox_conversations", ["organization_id", "channel", "status"]
    )
    op.create_index(
        "ix_inbox_conv_ext",
        "inbox_conversations",
        ["organization_id", "channel", "external_thread_id"],
    )

    op.create_table(
        "inbox_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            sa.String(length=36),
            sa.ForeignKey("inbox_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("sender_type", sa.String(length=24), nullable=False),
        sa.Column("content_redacted", sa.Text(), nullable=False),
        sa.Column("external_message_id", sa.String(length=160), nullable=True),
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="NONE"),
        sa.Column("delivery_status", sa.String(length=24), nullable=False, server_default="RECEIVED"),
        sa.Column("execution_mode", sa.String(length=24), nullable=False, server_default="SIMULATION"),
        sa.Column("agent_execution_id", sa.String(length=36), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_inbox_msg_conv_created", "inbox_messages", ["conversation_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_inbox_msg_conv_created", table_name="inbox_messages")
    op.drop_table("inbox_messages")
    op.drop_index("ix_inbox_conv_ext", table_name="inbox_conversations")
    op.drop_index("ix_inbox_conv_org_channel", table_name="inbox_conversations")
    op.drop_table("inbox_conversations")
    op.drop_index("ix_gmail_org_status", table_name="gmail_connections")
    op.drop_table("gmail_connections")
    op.drop_index("ix_tg_bot_org_status", table_name="telegram_bot_connections")
    op.drop_table("telegram_bot_connections")
    with op.batch_alter_table("ai_provider_credentials") as batch_op:
        batch_op.drop_column("base_url")
