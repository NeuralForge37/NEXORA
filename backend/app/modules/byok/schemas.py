"""Pydantic schemas for BYOK AI provider credential management."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BYOKProviderDescriptor(BaseModel):
    provider: str
    display_name: str
    support_status: str
    supported_models: list[str]
    default_model: str | None = None
    default_base_url: str | None = None
    requires_api_key: bool = True
    supports_custom_base_url: bool = False
    supports_custom_model_id: bool = False
    supports_tool_calling: bool = False
    supports_structured_output: bool = False
    supports_streaming: bool = False
    supports_multimodal: bool = False
    context_window_hint: str = "Provider-dependent"
    notes: str


class BYOKCredentialCreateRequest(BaseModel):
    provider: str = Field(min_length=2, max_length=40)
    label: str = Field(default="Primary Key", min_length=2, max_length=120)
    model_name: str = Field(min_length=2, max_length=120)
    api_key: str = Field(min_length=8, max_length=2048)
    base_url: str | None = Field(default=None, max_length=500)
    workspace_id: str | None = None
    is_default: bool = True


class BYOKCredentialUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=2, max_length=120)
    model_name: str | None = Field(default=None, min_length=2, max_length=120)
    api_key: str | None = Field(default=None, min_length=8, max_length=2048)
    base_url: str | None = Field(default=None, max_length=500)
    is_default: bool | None = None


class BYOKCredentialResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None = None
    provider: str
    label: str
    model_name: str
    base_url: str | None = None
    masked_preview: str
    status: str
    is_default: bool
    last_tested_at: datetime | None = None
    last_test_status: str | None = None
    last_test_message: str | None = None
    created_at: datetime
    updated_at: datetime


class BYOKCredentialTestResponse(BaseModel):
    credential_id: str
    provider: str
    model_name: str
    ok: bool
    test_status: str
    message: str
    tested_at: datetime
