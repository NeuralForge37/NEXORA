"""Pydantic schemas for Module 11 (WhatsApp Business Communication Hub)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.whatsapp.models import (
    WhatsAppTemplateApprovalStatus,
    WhatsAppTemplateCategory,
)


class WhatsAppAccountCreateRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    name: str = Field(min_length=2, max_length=140)
    phone_number_id: str = Field(min_length=3, max_length=80)
    waba_id: str = Field(min_length=3, max_length=80)
    display_phone_number: str = Field(min_length=5, max_length=40)
    environment_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"
    api_version: str = Field(default="v20.0", min_length=3, max_length=16)
    access_token_secret_id: str | None = Field(default=None, max_length=36)
    app_secret_id: str | None = Field(default=None, max_length=36)
    verify_token_secret_id: str | None = Field(default=None, max_length=36)
    default_agent_id: str | None = Field(default=None, max_length=36)
    auto_reply_enabled: bool = False
    require_approval_for_outbound: bool = True


class WhatsAppAccountResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    phone_number_id: str
    waba_id: str
    display_phone_number: str
    environment_mode: str
    api_version: str
    has_access_token_secret: bool
    has_app_secret: bool
    has_verify_token_secret: bool
    default_agent_id: str | None
    auto_reply_enabled: bool
    require_approval_for_outbound: bool
    status: str
    created_at: datetime
    updated_at: datetime


class WhatsAppTemplateCreateRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=36)
    name: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9_]+$")
    language_code: str = Field(default="en_US", min_length=2, max_length=16)
    category: WhatsAppTemplateCategory = WhatsAppTemplateCategory.UTILITY
    body_template: str = Field(min_length=3, max_length=2000)
    approval_status: WhatsAppTemplateApprovalStatus = WhatsAppTemplateApprovalStatus.APPROVED


class WhatsAppTemplateResponse(BaseModel):
    id: str
    organization_id: str
    account_id: str
    name: str
    language_code: str
    category: str
    body_template: str
    placeholder_count: int
    approval_status: str
    created_at: datetime


class WhatsAppConsentUpsertRequest(BaseModel):
    phone_number: str = Field(min_length=6, max_length=40)
    crm_contact_id: str | None = Field(default=None, max_length=36)
    service_opt_in: bool = True
    marketing_opt_in: bool = False
    opted_out: bool = False
    consent_source: str = Field(default="manual", min_length=2, max_length=64)


class WhatsAppConsentResponse(BaseModel):
    id: str
    organization_id: str
    phone_masked: str
    crm_contact_id: str | None
    service_opt_in: bool
    marketing_opt_in: bool
    opted_out: bool
    consent_source: str
    recorded_at: datetime
    updated_at: datetime


class WhatsAppSendMessageRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=36)
    recipient_phone: str = Field(min_length=6, max_length=40)
    message_type: Literal["text", "template"] = "text"
    body_text: str | None = Field(default=None, max_length=4096)
    template_name: str | None = Field(default=None, max_length=120)
    template_language: str = Field(default="en_US", max_length=16)
    template_parameters: list[str] = Field(default_factory=list)
    sensitive_action: bool = False
    bypass_approval_if_low_risk: bool = False


class WhatsAppApprovalDecisionRequest(BaseModel):
    reason: str = Field(default="", max_length=300)


class WhatsAppHandoffRequest(BaseModel):
    assigned_user_id: str | None = Field(default=None, max_length=36)
    reason: str = Field(default="Escalated to human operator", min_length=3, max_length=300)


class WhatsAppConversationResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    account_id: str
    wa_id_masked: str
    customer_display_name: str
    crm_contact_id: str | None
    status: str
    last_inbound_at: datetime | None
    window_expires_at: datetime | None
    window_active: bool
    assigned_user_id: str | None
    created_at: datetime
    updated_at: datetime


class WhatsAppMessageResponse(BaseModel):
    id: str
    organization_id: str
    conversation_id: str
    account_id: str
    external_message_id: str | None
    direction: str
    message_type: str
    body_text: str
    template_name: str | None
    status: str
    execution_mode: str
    requires_approval: bool
    approved_by: str | None
    approved_at: datetime | None
    rejection_reason: str | None
    retry_count: int
    error_message: str | None
    ai_execution_id: str | None
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class WhatsAppWebhookProcessResult(BaseModel):
    status: str
    processed_messages: int
    duplicate_messages: int
    processed_statuses: int
    triggered_ai_runs: int
    pending_approvals: int
    conversation_ids: list[str]
    message_ids: list[str]


class WhatsAppSimulateInboundRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=36)
    sender_phone: str = Field(min_length=6, max_length=40)
    sender_name: str = Field(default="Customer", min_length=1, max_length=120)
    message_text: str = Field(min_length=1, max_length=2000)
    external_message_id: str | None = Field(default=None, max_length=160)
