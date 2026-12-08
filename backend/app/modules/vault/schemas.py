"""Pydantic schemas for Module 15 (Secrets Vault)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class SecretCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider: str = Field(min_length=2, max_length=64)
    secret_value: str = Field(min_length=1, max_length=4096)
    workspace_id: str | None = Field(default=None, max_length=36)
    description: str = Field(default="", max_length=500)


class SecretUpdateRequest(BaseModel):
    secret_value: str | None = Field(default=None, min_length=1, max_length=4096)
    description: str | None = Field(default=None, max_length=500)
    workspace_id: str | None = Field(default=None, max_length=36)


class SecretMetadataResponse(BaseModel):
    """Metadata-only view: NEVER contains raw secret values or ciphertext."""

    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    provider: str
    description: str
    masked_preview: str
    algorithm: str = "AES-256-GCM"
    key_version: str
    created_by: str | None
    updated_by: str | None
    created_at: datetime
    updated_at: datetime
