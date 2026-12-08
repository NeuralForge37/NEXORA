"""Stage 8: Unified Human Approval Center, Security Testing Center & AI Reliability Lab (RL-1).

Revision ID: 0007_stage8_approvals_security_reliability
Revises: 0006_stage7_communication_hub
Create Date: 2026-12-08 17:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_stage8_approvals_security_reliability"
down_revision = "0006_stage7_communication_hub"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Module 16: Unified Human Approval Center
    # ------------------------------------------------------------------
    op.create_table(
        "unified_approval_requests",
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
        sa.Column("source_module", sa.String(length=40), nullable=False),
        sa.Column("source_entity_type", sa.String(length=48), nullable=False),
        sa.Column("source_entity_id", sa.String(length=64), nullable=False),
        sa.Column("action_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="HIGH"),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("payload_preview_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column(
            "requested_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "assigned_approver_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("prevent_self_approval", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "decided_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "escalated_to_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("escalation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_status", sa.String(length=24), nullable=False, server_default="NONE"),
        sa.Column("execution_error", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_unified_approval_org_idemp",
        ),
    )
    op.create_index(
        "ix_unified_approvals_org_status",
        "unified_approval_requests",
        ["organization_id", "status", "created_at"],
    )
    op.create_index(
        "ix_unified_approvals_org_source",
        "unified_approval_requests",
        ["organization_id", "source_module", "source_entity_id"],
    )

    op.create_table(
        "unified_approval_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "approval_id",
            sa.String(length=36),
            sa.ForeignKey("unified_approval_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_unified_approval_events_org_appr",
        "unified_approval_events",
        ["organization_id", "approval_id", "created_at"],
    )

    # ------------------------------------------------------------------
    # Module 22: Security Testing Center
    # ------------------------------------------------------------------
    op.create_table(
        "security_test_runs",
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
        sa.Column("suite_name", sa.String(length=140), nullable=False),
        sa.Column("execution_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column(
            "triggered_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="COMPLETED"),
        sa.Column("total_checks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("not_tested_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("overall_risk_level", sa.String(length=16), nullable=False, server_default="LOW"),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_security_test_runs_org_started",
        "security_test_runs",
        ["organization_id", "started_at"],
    )

    op.create_table(
        "security_test_results",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "run_id",
            sa.String(length=36),
            sa.ForeignKey("security_test_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("check_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("executed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("remediation", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_security_test_results_org_run",
        "security_test_results",
        ["organization_id", "run_id"],
    )

    # ------------------------------------------------------------------
    # Module 28: NEXORA AI Reliability Lab (RL-1)
    # ------------------------------------------------------------------
    op.create_table(
        "reliability_suites",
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
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("target_type", sa.String(length=32), nullable=False, server_default="COMPOSITE"),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("cases_json", sa.JSON(), nullable=False),
        sa.Column("thresholds_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "slug", name="uq_reliability_suite_org_slug"),
    )

    op.create_table(
        "reliability_runs",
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
            "suite_id",
            sa.String(length=36),
            sa.ForeignKey("reliability_suites.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("suite_slug", sa.String(length=100), nullable=False),
        sa.Column("suite_name", sa.String(length=160), nullable=False),
        sa.Column("target_ref", sa.String(length=140), nullable=False, server_default="nexora-sim-core"),
        sa.Column("execution_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column(
            "provider_label",
            sa.String(length=64),
            nullable=False,
            server_default="SIMULATION_BASED",
        ),
        sa.Column("disclaimer", sa.Text(), nullable=False, server_default=""),
        sa.Column("dataset_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="COMPLETED"),
        sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warning_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("pass_rate", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("release_gate_passed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("severity_counts_json", sa.JSON(), nullable=False),
        sa.Column(
            "triggered_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_reliability_runs_org_started",
        "reliability_runs",
        ["organization_id", "started_at"],
    )

    op.create_table(
        "reliability_case_results",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "run_id",
            sa.String(length=36),
            sa.ForeignKey("reliability_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("case_key", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("evidence_json", sa.JSON(), nullable=False),
        sa.Column("remediation", sa.Text(), nullable=False, server_default=""),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_reliability_case_results_org_run",
        "reliability_case_results",
        ["organization_id", "run_id"],
    )

    op.create_table(
        "reliability_reports",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "run_id",
            sa.String(length=36),
            sa.ForeignKey("reliability_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "report_format", sa.String(length=32), nullable=False, server_default="JSON_AND_MARKDOWN"
        ),
        sa.Column("report_sha256", sa.String(length=64), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("markdown_body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "run_id", name="uq_reliability_report_org_run"),
    )


def downgrade() -> None:
    op.drop_table("reliability_reports")
    op.drop_index("ix_reliability_case_results_org_run", table_name="reliability_case_results")
    op.drop_table("reliability_case_results")
    op.drop_index("ix_reliability_runs_org_started", table_name="reliability_runs")
    op.drop_table("reliability_runs")
    op.drop_table("reliability_suites")

    op.drop_index("ix_security_test_results_org_run", table_name="security_test_results")
    op.drop_table("security_test_results")
    op.drop_index("ix_security_test_runs_org_started", table_name="security_test_runs")
    op.drop_table("security_test_runs")

    op.drop_index("ix_unified_approval_events_org_appr", table_name="unified_approval_events")
    op.drop_table("unified_approval_events")
    op.drop_index("ix_unified_approvals_org_source", table_name="unified_approval_requests")
    op.drop_index("ix_unified_approvals_org_status", table_name="unified_approval_requests")
    op.drop_table("unified_approval_requests")
