"""Pydantic schemas for Module 18 (Audit Trail)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditLogResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    sequence_number: int
    actor_user_id: str | None
    actor_email: str | None
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    request_id: str
    execution_mode: str
    metadata_json: dict[str, Any]
    prev_hash: str
    record_hash: str
    created_at: datetime


class AuditChainVerifyResponse(BaseModel):
    valid: bool
    checked_count: int
    latest_sequence: int
    broken_at_sequence: int | None = None
    reason: str | None = None
