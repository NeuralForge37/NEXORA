"""Pydantic schemas for Support & Diagnostics."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SupportReportCreateRequest(BaseModel):
    category: Literal[
        "GENERAL",
        "AGENT_FAILURE",
        "WORKFLOW_FAILURE",
        "BYOK_CREDENTIAL",
        "INTEGRATION",
        "SECURITY",
        "QUOTA_LIMIT",
    ] = "GENERAL"
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    title: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=8, max_length=3000)
    workspace_id: str | None = None
    execution_reference_id: str | None = Field(default=None, max_length=64)
    route_path: str | None = Field(default=None, max_length=160)


class SupportReportAdminUpdateRequest(BaseModel):
    status: Literal["OPEN", "INVESTIGATING", "RESOLVED", "CLOSED"]
    admin_notes: str | None = Field(default=None, max_length=2000)


class SupportReportResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None = None
    reporter_user_id: str
    reporter_email: str
    category: str
    severity: str
    title: str
    description: str
    execution_reference_id: str | None = None
    safe_diagnostics: dict[str, Any]
    status: str
    admin_notes: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
