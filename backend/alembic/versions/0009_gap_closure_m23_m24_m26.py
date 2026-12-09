"""Gap Closure Migration: Feature Flags (M23), Onboarding Checklists (M24), AI Training (M26).

Revision ID: 0009_gap_closure_m23_m24_m26
Revises: 0008_stage9_reliability_observability_rl2
Create Date: 2026-12-08 22:35:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009_gap_closure_m23_m24_m26"
down_revision = "0008_stage9_reliability_observability_rl2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feature_flags",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("flag_key", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=140), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("environment_scope", sa.String(length=24), nullable=False, server_default="ALL"),
        sa.Column(
            "updated_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "flag_key", name="uq_feature_flags_org_key"),
    )
    op.create_index("ix_feature_flags_org_id", "feature_flags", ["organization_id"])

    op.create_table(
        "onboarding_checklists",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_key", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="Setup"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("route_path", sa.String(length=120), nullable=False, server_default="/dashboard"),
        sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "completed_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "step_key", name="uq_onboarding_org_step"),
    )
    op.create_index(
        "ix_onboarding_org_order", "onboarding_checklists", ["organization_id", "sort_order"]
    )

    op.create_table(
        "training_modules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="AI Governance"),
        sa.Column("difficulty", sa.String(length=24), nullable=False, server_default="FOUNDATION"),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("key_takeaways_json", sa.JSON(), nullable=False),
        sa.Column("is_mandatory", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "slug", name="uq_training_modules_org_slug"),
    )
    op.create_index("ix_training_modules_org_id", "training_modules", ["organization_id"])

    op.create_table(
        "adoption_progress",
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
        sa.Column(
            "module_id",
            sa.String(length=36),
            sa.ForeignKey("training_modules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("department", sa.String(length=80), nullable=False, server_default="General"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="IN_PROGRESS"),
        sa.Column("score_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "user_id",
            "module_id",
            name="uq_adoption_progress_org_user_module",
        ),
    )
    op.create_index(
        "ix_adoption_progress_org_dept", "adoption_progress", ["organization_id", "department"]
    )


def downgrade() -> None:
    op.drop_index("ix_adoption_progress_org_dept", table_name="adoption_progress")
    op.drop_table("adoption_progress")
    op.drop_index("ix_training_modules_org_id", table_name="training_modules")
    op.drop_table("training_modules")
    op.drop_index("ix_onboarding_org_order", table_name="onboarding_checklists")
    op.drop_table("onboarding_checklists")
    op.drop_index("ix_feature_flags_org_id", table_name="feature_flags")
    op.drop_table("feature_flags")
