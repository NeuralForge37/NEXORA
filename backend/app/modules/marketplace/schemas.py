"""Pydantic schemas for Module 27 (Integration Marketplace & Platform Adapters)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProviderConnectionCreateRequest(BaseModel):
    provider_key: Literal["n8n", "make", "zapier"]
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    workspace_id: str | None = Field(default=None, max_length=36)
    environment_mode: Literal["SIMULATION", "LOCAL", "SANDBOX", "LIVE"] = "SIMULATION"
    config: dict[str, Any] = Field(default_factory=dict)
    vault_secret_id: str | None = Field(default=None, max_length=36)


class ProviderConnectionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    provider_key: str
    name: str
    slug: str
    environment_mode: str
    approval_status: str
    status: str
    config: dict[str, Any]
    vault_secret_id: str | None
    last_health_status: str
    last_error_summary: str | None
    auth_type: str = "API_KEY_VAULT"
    required_permissions: list[str] = Field(default_factory=list)
    approved_by: str | None
    created_at: datetime
    updated_at: datetime


class ProviderReauthorizeRequest(BaseModel):
    vault_secret_id: str | None = Field(default=None, max_length=36)
    api_credential: str | None = Field(default=None, min_length=6, max_length=2048)
    reactivate: bool = True


class ProviderTriggerRequest(BaseModel):
    workflow_ref: str = Field(min_length=1, max_length=160)
    payload: dict[str, Any] = Field(default_factory=dict)
