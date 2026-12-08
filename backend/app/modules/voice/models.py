"""SQLAlchemy 2.x models for Module 12 (Voice AI & Telephony Operations)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class VoiceSessionDirection(StrEnum):
    INBOUND = "INBOUND"
    OUTBOUND = "OUTBOUND"
    LOCAL_UPLOAD = "LOCAL_UPLOAD"


class VoiceSessionStatus(StrEnum):
    INITIATED = "INITIATED"
    IN_PROGRESS = "IN_PROGRESS"
    TRANSCRIBED = "TRANSCRIBED"
    HANDOFF_REQUESTED = "HANDOFF_REQUESTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class VoiceSpeaker(StrEnum):
    CALLER = "CALLER"
    AGENT = "AGENT"
    SYSTEM = "SYSTEM"


class VoiceSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped voice call/upload session with consent, PII, and CRM governance."""

    __tablename__ = "voice_sessions"
    __table_args__ = (Index("ix_voice_sessions_org_status", "organization_id", "status"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    session_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    direction: Mapped[str] = mapped_column(
        String(20), nullable=False, default=VoiceSessionDirection.LOCAL_UPLOAD.value
    )
    channel_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    provider_name: Mapped[str] = mapped_column(
        String(48), nullable=False, default="simulation_voice"
    )
    caller_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    caller_masked: Mapped[str] = mapped_column(String(40), nullable=False, default="UNKNOWN")
    crm_contact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_agents.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=VoiceSessionStatus.INITIATED.value
    )
    consent_recorded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consent_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    pii_redacted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    detected_intent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ai_response_draft: Mapped[str] = mapped_column(Text, nullable=False, default="")
    crm_activity_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_activities.id", ondelete="SET NULL"), nullable=True
    )
    crm_activity_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handoff_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    handoff_assigned_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class VoiceTranscriptSegment(Base, UUIDPrimaryKeyMixin):
    """PII-redacted transcript segment captured during a voice session."""

    __tablename__ = "voice_transcript_segments"
    __table_args__ = (
        Index("ix_voice_segments_org_session", "organization_id", "session_id", "sequence_number"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("voice_sessions.id", ondelete="CASCADE"), nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(
        String(16), nullable=False, default=VoiceSpeaker.CALLER.value
    )
    raw_text_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    audio_filename: Mapped[str | None] = mapped_column(String(200), nullable=True)
    audio_content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    audio_bytes_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.95)
    stt_provider: Mapped[str] = mapped_column(String(48), nullable=False, default="simulation_stt")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
