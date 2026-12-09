"""Pydantic v2 schemas for Telegram Bot, Gmail Workspace, and Unified Inbox."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- Telegram Bot ---
class TelegramConnectRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    bot_token: str = Field(min_length=10, max_length=512)
    workspace_id: str | None = None
    default_agent_id: str | None = None
    auto_reply_enabled: bool = False
    environment_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"


class TelegramConnectionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None = None
    name: str
    bot_username: str | None = None
    masked_token_preview: str
    webhook_path: str
    webhook_secret_token: str | None = None  # Only returned once on creation
    default_agent_id: str | None = None
    auto_reply_enabled: bool
    environment_mode: str
    connection_status: str
    last_tested_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime


class TelegramSendRequest(BaseModel):
    chat_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class TelegramConnectionTestResponse(BaseModel):
    connection_id: str
    ok: bool
    status: str
    bot_username: str | None = None
    message: str
    tested_at: datetime


# --- Gmail / Google Workspace ---
class GmailConnectRequest(BaseModel):
    account_email: str = Field(min_length=5, max_length=255)
    access_token: str = Field(min_length=8, max_length=4096)
    refresh_token: str | None = Field(default=None, min_length=8, max_length=4096)
    workspace_id: str | None = None
    default_agent_id: str | None = None
    require_approval_to_send: bool = True
    environment_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"


class GmailConnectionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None = None
    account_email: str
    scopes: str
    require_approval_to_send: bool
    default_agent_id: str | None = None
    environment_mode: str
    connection_status: str
    last_tested_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime


class GmailIngestSampleRequest(BaseModel):
    sender_email: str = Field(min_length=5, max_length=255)
    sender_name: str = Field(default="Customer", min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=255)
    body_text: str = Field(min_length=1, max_length=6000)
    external_thread_id: str | None = None


class GmailDraftRequest(BaseModel):
    to_email: str = Field(min_length=5, max_length=255)
    subject: str = Field(min_length=1, max_length=255)
    body_text: str = Field(min_length=1, max_length=6000)
    conversation_id: str | None = None


# --- Unified Omnichannel Inbox ---
class InboxMessageResponse(BaseModel):
    id: str
    conversation_id: str
    direction: str
    sender_type: str
    content_redacted: str
    external_message_id: str | None = None
    approval_status: str
    delivery_status: str
    execution_mode: str
    agent_execution_id: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class InboxConversationResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None = None
    channel: str
    channel_connection_id: str | None = None
    external_thread_id: str
    customer_name: str
    customer_handle_masked: str
    subject: str | None = None
    status: str
    priority: str
    assigned_user_id: str | None = None
    crm_contact_id: str | None = None
    labels: list[str] = Field(default_factory=list)
    ai_summary: str | None = None
    ai_suggested_reply: str | None = None
    auto_reply_enabled: bool = False
    environment_mode: str
    last_message_at: datetime
    messages: list[InboxMessageResponse] = Field(default_factory=list)


class InboxUpdateRequest(BaseModel):
    status: Literal["OPEN", "AI_HANDLED", "HUMAN_HANDOFF", "RESOLVED"] | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None
    assigned_user_id: str | None = None
    crm_contact_id: str | None = None
    labels: list[str] | None = None
    auto_reply_enabled: bool | None = None


class InboxReplyRequest(BaseModel):
    body_text: str = Field(min_length=1, max_length=4000)
    sender_type: Literal["HUMAN_OPERATOR", "AI_AGENT", "INTERNAL_NOTE"] = "HUMAN_OPERATOR"
    send_to_channel: bool = False


class InboxSuggestReplyRequest(BaseModel):
    agent_id: str = Field(min_length=2, max_length=64)
    auto_send_if_permitted: bool = False


class WebChatIngestRequest(BaseModel):
    visitor_name: str = Field(default="Web Visitor", min_length=1, max_length=120)
    visitor_id: str = Field(min_length=2, max_length=120)
    message_text: str = Field(min_length=1, max_length=4000)
    workspace_id: str | None = None
    agent_id: str | None = None
