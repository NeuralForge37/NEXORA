"""Free Beta foundation: Google OAuth PKCE states, user tiers, BYOK, beta quotas, support reports."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010_free_beta_foundation"
down_revision = "0009_gap_closure_m23_m24_m26"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("account_tier", sa.String(length=24), nullable=False, server_default="STANDARD")
        )
        batch_op.add_column(
            sa.Column("auth_provider", sa.String(length=24), nullable=False, server_default="password")
        )
        batch_op.add_column(sa.Column("google_sub", sa.String(length=255), nullable=True))
        batch_op.add_column(
            sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index("ix_users_google_sub", ["google_sub"], unique=True)

    op.create_table(
        "oauth_login_states",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.String(length=512), nullable=False),
        sa.Column("return_to", sa.String(length=255), nullable=False),
        sa.Column("initiator_ip", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_oauth_login_states_state_hash", "oauth_login_states", ["state_hash"], unique=True)
    op.create_index("ix_oauth_states_expires", "oauth_login_states", ["expires_at"])

    op.create_table(
        "ai_provider_credentials",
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
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column(
            "vault_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("masked_preview", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_status", sa.String(length=32), nullable=True),
        sa.Column("last_test_message", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_provider_credentials_org_id", "ai_provider_credentials", ["organization_id"])
    op.create_index(
        "ix_byok_org_provider_status",
        "ai_provider_credentials",
        ["organization_id", "provider", "status"],
    )

    op.create_table(
        "beta_capacity_config",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("beta_signups_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("max_beta_users", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("max_beta_organizations", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("user_daily_agent_runs", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("org_daily_agent_runs", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("user_daily_workflow_runs", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("org_daily_workflow_runs", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("user_daily_ai_requests", sa.Integer(), nullable=False, server_default="40"),
        sa.Column("max_concurrent_executions", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("max_execution_seconds", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("max_upload_bytes", sa.Integer(), nullable=False, server_default="524288"),
        sa.Column("max_workflow_steps", sa.Integer(), nullable=False, server_default="25"),
        sa.Column(
            "updated_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "beta_usage_counters",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("metric_key", sa.String(length=40), nullable=False),
        sa.Column("usage_date", sa.String(length=16), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            "metric_key",
            "usage_date",
            name="uq_beta_usage_org_user_metric_day",
        ),
    )
    op.create_index(
        "ix_beta_usage_org_metric_day",
        "beta_usage_counters",
        ["organization_id", "metric_key", "usage_date"],
    )

    op.create_table(
        "support_reports",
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
            "reporter_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reporter_email", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("execution_reference_id", sa.String(length=64), nullable=True),
        sa.Column("safe_diagnostics_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column(
            "resolved_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_support_reports_org_status", "support_reports", ["organization_id", "status"])
    op.create_index(
        "ix_support_reports_status_created", "support_reports", ["status", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_support_reports_status_created", table_name="support_reports")
    op.drop_index("ix_support_reports_org_status", table_name="support_reports")
    op.drop_table("support_reports")

    op.drop_index("ix_beta_usage_org_metric_day", table_name="beta_usage_counters")
    op.drop_table("beta_usage_counters")

    op.drop_table("beta_capacity_config")

    op.drop_index("ix_byok_org_provider_status", table_name="ai_provider_credentials")
    op.drop_index("ix_ai_provider_credentials_org_id", table_name="ai_provider_credentials")
    op.drop_table("ai_provider_credentials")

    op.drop_index("ix_oauth_states_expires", table_name="oauth_login_states")
    op.drop_index("ix_oauth_login_states_state_hash", table_name="oauth_login_states")
    op.drop_table("oauth_login_states")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index("ix_users_google_sub")
        batch_op.drop_column("last_active_at")
        batch_op.drop_column("email_verified")
        batch_op.drop_column("google_sub")
        batch_op.drop_column("auth_provider")
        batch_op.drop_column("account_tier")
