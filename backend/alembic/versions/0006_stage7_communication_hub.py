"""Stage 7: Communication Integrations (WhatsApp Business Hub, Voice AI, Notification Center).

Revision ID: 0006_stage7_communication_hub
Revises: 0005_stage6_workflow_automation
Create Date: 2026-12-08 16:30:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_stage7_communication_hub"
down_revision = "0005_stage6_workflow_automation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # Module 20: Omnichannel Notification Center
    # ------------------------------------------------------------------
    op.create_table(
        "notifications",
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
            "recipient_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(length=48), nullable=False, server_default="SYSTEM"),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_module", sa.String(length=48), nullable=False, server_default="system"),
        sa.Column("source_entity_type", sa.String(length=48), nullable=True),
        sa.Column("source_entity_id", sa.String(length=64), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_notifications_org_recipient_read",
        "notifications",
        ["organization_id", "recipient_user_id", "is_read"],
    )
    op.create_index(
        "ix_notifications_org_created",
        "notifications",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "notification_id",
            sa.String(length=36),
            sa.ForeignKey("notifications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("target_address", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("execution_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("provider_message_id", sa.String(length=160), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_notification_deliveries_org_notif",
        "notification_deliveries",
        ["organization_id", "notification_id"],
    )
    op.create_index(
        "ix_notification_deliveries_org_status",
        "notification_deliveries",
        ["organization_id", "status"],
    )

    op.create_table(
        "notification_preferences",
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
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("webhook_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("whatsapp_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("voice_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "webhook_endpoint_id",
            sa.String(length=36),
            sa.ForeignKey("webhook_endpoints.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("email_address", sa.String(length=255), nullable=True),
        sa.Column("whatsapp_phone_masked", sa.String(length=40), nullable=True),
        sa.Column("muted_categories_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_notification_pref_org_user"),
    )

    # ------------------------------------------------------------------
    # Module 11: WhatsApp Business Communication Hub
    # ------------------------------------------------------------------
    op.create_table(
        "whatsapp_accounts",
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
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("phone_number_id", sa.String(length=80), nullable=False),
        sa.Column("waba_id", sa.String(length=80), nullable=False),
        sa.Column("display_phone_number", sa.String(length=40), nullable=False),
        sa.Column("environment_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column("api_version", sa.String(length=16), nullable=False, server_default="v20.0"),
        sa.Column(
            "access_token_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "app_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "verify_token_secret_id",
            sa.String(length=36),
            sa.ForeignKey("vault_secrets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "default_agent_id",
            sa.String(length=36),
            sa.ForeignKey("ai_agents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("auto_reply_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "require_approval_for_outbound",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "phone_number_id", name="uq_whatsapp_account_org_phone_id"
        ),
    )
    op.create_index("ix_whatsapp_accounts_org_status", "whatsapp_accounts", ["organization_id", "status"])

    op.create_table(
        "whatsapp_templates",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=36),
            sa.ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("language_code", sa.String(length=16), nullable=False, server_default="en_US"),
        sa.Column("category", sa.String(length=24), nullable=False, server_default="UTILITY"),
        sa.Column("body_template", sa.Text(), nullable=False),
        sa.Column("placeholder_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="APPROVED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id",
            "account_id",
            "name",
            "language_code",
            name="uq_whatsapp_template_name_lang",
        ),
    )

    op.create_table(
        "whatsapp_consents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "organization_id",
            sa.String(length=36),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("phone_hash", sa.String(length=64), nullable=False),
        sa.Column("phone_masked", sa.String(length=40), nullable=False),
        sa.Column(
            "crm_contact_id",
            sa.String(length=36),
            sa.ForeignKey("crm_contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("service_opt_in", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("marketing_opt_in", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("opted_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_source", sa.String(length=64), nullable=False, server_default="manual"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "phone_hash", name="uq_whatsapp_consent_org_phone"),
    )

    op.create_table(
        "whatsapp_conversations",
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
            "account_id",
            sa.String(length=36),
            sa.ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("wa_id_hash", sa.String(length=64), nullable=False),
        sa.Column("wa_id_masked", sa.String(length=40), nullable=False),
        sa.Column("customer_display_name", sa.String(length=140), nullable=False, server_default=""),
        sa.Column(
            "crm_contact_id",
            sa.String(length=36),
            sa.ForeignKey("crm_contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="OPEN"),
        sa.Column("last_inbound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("window_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "assigned_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "account_id", "wa_id_hash", name="uq_whatsapp_conv_org_acct_wa"
        ),
    )
    op.create_index(
        "ix_whatsapp_conversations_org_status",
        "whatsapp_conversations",
        ["organization_id", "status"],
    )

    op.create_table(
        "whatsapp_messages",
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
            sa.ForeignKey("whatsapp_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "account_id",
            sa.String(length=36),
            sa.ForeignKey("whatsapp_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_message_id", sa.String(length=160), nullable=True),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("message_type", sa.String(length=24), nullable=False, server_default="text"),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("template_name", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="RECEIVED"),
        sa.Column("execution_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "approved_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.String(length=300), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("ai_execution_id", sa.String(length=36), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_whatsapp_messages_org_conv",
        "whatsapp_messages",
        ["organization_id", "conversation_id", "created_at"],
    )
    op.create_index(
        "ix_whatsapp_messages_org_ext",
        "whatsapp_messages",
        ["organization_id", "external_message_id"],
    )

    # ------------------------------------------------------------------
    # Module 12: Voice AI & Telephony Operations
    # ------------------------------------------------------------------
    op.create_table(
        "voice_sessions",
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
        sa.Column("session_ref", sa.String(length=80), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False, server_default="LOCAL_UPLOAD"),
        sa.Column("channel_mode", sa.String(length=16), nullable=False, server_default="SIMULATION"),
        sa.Column(
            "provider_name", sa.String(length=48), nullable=False, server_default="simulation_voice"
        ),
        sa.Column("caller_hash", sa.String(length=64), nullable=True),
        sa.Column("caller_masked", sa.String(length=40), nullable=False, server_default="UNKNOWN"),
        sa.Column(
            "crm_contact_id",
            sa.String(length=36),
            sa.ForeignKey("crm_contacts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "agent_id",
            sa.String(length=36),
            sa.ForeignKey("ai_agents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="INITIATED"),
        sa.Column("consent_recorded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pii_redacted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("detected_intent", sa.String(length=64), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("ai_response_draft", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "crm_activity_id",
            sa.String(length=36),
            sa.ForeignKey("crm_activities.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("crm_activity_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("handoff_reason", sa.String(length=300), nullable=True),
        sa.Column(
            "handoff_assigned_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_voice_sessions_org_status", "voice_sessions", ["organization_id", "status"])

    op.create_table(
        "voice_transcript_segments",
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
            sa.ForeignKey("voice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(length=16), nullable=False, server_default="CALLER"),
        sa.Column("raw_text_redacted", sa.Text(), nullable=False),
        sa.Column("audio_filename", sa.String(length=200), nullable=True),
        sa.Column("audio_content_type", sa.String(length=80), nullable=True),
        sa.Column("audio_bytes_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="0.95"),
        sa.Column(
            "stt_provider", sa.String(length=48), nullable=False, server_default="simulation_stt"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_voice_segments_org_session",
        "voice_transcript_segments",
        ["organization_id", "session_id", "sequence_number"],
    )


def downgrade() -> None:
    op.drop_index("ix_voice_segments_org_session", table_name="voice_transcript_segments")
    op.drop_table("voice_transcript_segments")
    op.drop_index("ix_voice_sessions_org_status", table_name="voice_sessions")
    op.drop_table("voice_sessions")

    op.drop_index("ix_whatsapp_messages_org_ext", table_name="whatsapp_messages")
    op.drop_index("ix_whatsapp_messages_org_conv", table_name="whatsapp_messages")
    op.drop_table("whatsapp_messages")
    op.drop_index("ix_whatsapp_conversations_org_status", table_name="whatsapp_conversations")
    op.drop_table("whatsapp_conversations")
    op.drop_table("whatsapp_consents")
    op.drop_table("whatsapp_templates")
    op.drop_index("ix_whatsapp_accounts_org_status", table_name="whatsapp_accounts")
    op.drop_table("whatsapp_accounts")

    op.drop_table("notification_preferences")
    op.drop_index("ix_notification_deliveries_org_status", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_org_notif", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_org_created", table_name="notifications")
    op.drop_index("ix_notifications_org_recipient_read", table_name="notifications")
    op.drop_table("notifications")
