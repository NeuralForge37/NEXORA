"""Stage 9: Reliability & Error Handling, Monitoring & Observability, AI Reliability Lab RL-2.

Revision ID: 0008_stage9_reliability_observability_rl2
Revises: 0007_stage8_approvals_security_reliability
Create Date: 2026-12-08 17:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_stage9_reliability_observability_rl2"
down_revision = "0007_stage8_approvals_security_reliability"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Module 17: Reliability & Error Handling
    # ------------------------------------------------------------------
    op.create_table(
        "reliability_error_events",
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
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("source_module", sa.String(length=48), nullable=False),
        sa.Column("operation_name", sa.String(length=120), nullable=False),
        sa.Column("dependency_key", sa.String(length=120), nullable=False),
        sa.Column("error_category", sa.String(length=40), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("retryable", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message_redacted", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_reliability_errors_org_created",
        "reliability_error_events",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_reliability_errors_org_dep",
        "reliability_error_events",
        ["organization_id", "dependency_key"],
    )

    op.create_table(
        "dead_letter_jobs",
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
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("source_module", sa.String(length=48), nullable=False),
        sa.Column("operation_name", sa.String(length=120), nullable=False),
        sa.Column("dependency_key", sa.String(length=120), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("is_idempotent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("payload_redacted_json", sa.JSON(), nullable=False),
        sa.Column("error_category", sa.String(length=40), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_retried_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "resolved_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_dlq_org_idemp"),
    )
    op.create_index("ix_dlq_org_status", "dead_letter_jobs", ["organization_id", "status"])

    op.create_table(
        "circuit_breaker_states",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("dependency_key", sa.String(length=120), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False, server_default="CLOSED"),
        sa.Column("failure_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failure_threshold", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("recovery_timeout_seconds", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "dependency_key", name="uq_cb_org_dep"),
    )

    # ------------------------------------------------------------------
    # Module 21 & 28 RL-2: Model Pricing Registry & RL-2 Run Metrics
    # ------------------------------------------------------------------
    op.create_table(
        "reliability_lab_model_pricing",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider_key", sa.String(length=48), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("pricing_version", sa.String(length=40), nullable=False),
        sa.Column("input_cost_per_1k_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("output_cost_per_1k_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="USD"),
        sa.Column("source_note", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "provider_key",
            "model_name",
            "pricing_version",
            name="uq_rl_pricing_org_model_ver",
        ),
    )

    with op.batch_alter_table("reliability_runs") as batch_op:
        batch_op.add_column(sa.Column("metrics_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("reliability_runs") as batch_op:
        batch_op.drop_column("metrics_json")

    op.drop_table("reliability_lab_model_pricing")
    op.drop_table("circuit_breaker_states")
    op.drop_index("ix_dlq_org_status", table_name="dead_letter_jobs")
    op.drop_table("dead_letter_jobs")
    op.drop_index("ix_reliability_errors_org_dep", table_name="reliability_error_events")
    op.drop_index("ix_reliability_errors_org_created", table_name="reliability_error_events")
    op.drop_table("reliability_error_events")
