"""Pydantic schemas for Module 4 (Workspace Management)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.modules.workspaces.models import WorkspaceAccessLevel, WorkspaceStatus


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    settings_json: dict[str, Any] = Field(default_factory=dict)


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    status: WorkspaceStatus | None = None
    settings_json: dict[str, Any] | None = None


class WorkspaceResponse(BaseModel):
    id: str
    organization_id: str
    name: str
    slug: str
    description: str
    status: str
    settings_json: dict[str, Any]
    created_by: str | None
    created_at: datetime
    updated_at: datetime


class WorkspaceMemberAddRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)
    access_level: WorkspaceAccessLevel = WorkspaceAccessLevel.EDITOR


class WorkspaceMemberResponse(BaseModel):
    id: str
    workspace_id: str
    user_id: str
    email: str
    full_name: str
    access_level: str
    created_at: datetime


class WorkspaceActivityResponse(BaseModel):
    id: str
    workspace_id: str
    actor_user_id: str | None
    action: str
    summary: str
    metadata_json: dict[str, Any]
    created_at: datetime
