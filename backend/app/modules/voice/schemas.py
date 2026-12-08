"""Pydantic schemas for Module 12 (Voice AI & Telephony Operations)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.voice.models import VoiceSessionDirection, VoiceSpeaker


class VoiceSessionCreateRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    direction: VoiceSessionDirection = VoiceSessionDirection.LOCAL_UPLOAD
    channel_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"
    caller_phone: str | None = Field(default=None, max_length=40)
    agent_id: str | None = Field(default=None, max_length=36)
    consent_recorded: bool = False


class VoiceConsentUpdateRequest(BaseModel):
    consent_recorded: bool


class VoiceTurnRequest(BaseModel):
    speaker: VoiceSpeaker = VoiceSpeaker.CALLER
    transcript_text: str = Field(min_length=1, max_length=4000)


class VoiceHandoffRequest(BaseModel):
    assigned_user_id: str | None = Field(default=None, max_length=36)
    reason: str = Field(default="Caller requested human specialist", min_length=3, max_length=300)


class VoiceApproveCRMActivityRequest(BaseModel):
    crm_contact_id: str | None = Field(default=None, max_length=36)
    subject_override: str | None = Field(default=None, max_length=180)


class VoiceTranscriptSegmentResponse(BaseModel):
    id: str
    session_id: str
    sequence_number: int
    speaker: str
    raw_text_redacted: str
    audio_filename: str | None
    audio_content_type: str | None
    audio_bytes_size: int
    confidence_score: float
    stt_provider: str
    created_at: datetime


class VoiceSessionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    session_ref: str
    direction: str
    channel_mode: str
    provider_name: str
    caller_masked: str
    crm_contact_id: str | None
    agent_id: str | None
    status: str
    consent_recorded: bool
    consent_timestamp: datetime | None
    pii_redacted: bool
    detected_intent: str | None
    summary_text: str
    ai_response_draft: str
    crm_activity_id: str | None
    crm_activity_approved: bool
    handoff_reason: str | None
    handoff_assigned_user_id: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    segments: list[VoiceTranscriptSegmentResponse] = Field(default_factory=list)
