"""Pydantic schemas for Module 16 (Unified Human Approval Center)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.approvals.models import ApprovalRiskLevel, ApprovalSourceModule


class UnifiedApprovalCreateRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    source_module: ApprovalSourceModule = ApprovalSourceModule.MANUAL_HIGH_RISK
    source_entity_type: str = Field(default="operation", min_length=2, max_length=48)
    source_entity_id: str = Field(min_length=1, max_length=64)
    action_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=2000)
    risk_level: ApprovalRiskLevel = ApprovalRiskLevel.HIGH
    payload: dict[str, Any] = Field(default_factory=dict)
    assigned_approver_id: str | None = Field(default=None, max_length=36)
    prevent_self_approval: bool = True
    ttl_minutes: int | None = Field(default=None, ge=1, le=10080)
    idempotency_key: str | None = Field(default=None, max_length=160)


class UnifiedApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str = Field(default="", max_length=500)


class UnifiedApprovalCancelRequest(BaseModel):
    reason: str = Field(default="Cancelled by requester or administrator", max_length=500)


class UnifiedApprovalEscalateRequest(BaseModel):
    escalate_to_user_id: str | None = Field(default=None, max_length=36)
    reason: str = Field(default="Approval SLA threshold exceeded", min_length=3, max_length=500)


class UnifiedApprovalConsumeRequest(BaseModel):
    payload_sha256: str = Field(min_length=64, max_length=64)


class UnifiedApprovalEventResponse(BaseModel):
    id: str
    approval_id: str
    event_type: str
    actor_user_id: str | None
    note: str
    metadata_json: dict[str, Any]
    created_at: datetime


class UnifiedApprovalResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    source_module: str
    source_entity_type: str
    source_entity_id: str
    action_type: str
    title: str
    description: str
    risk_level: str
    payload_sha256: str
    payload_preview_json: dict[str, Any]
    status: str
    requested_by: str | None
    assigned_approver_id: str | None
    prevent_self_approval: bool
    decided_by: str | None
    decision_reason: str | None
    decided_at: datetime | None
    expires_at: datetime
    is_expired: bool
    escalated_at: datetime | None
    escalated_to_user_id: str | None
    escalation_count: int
    consumed_at: datetime | None
    execution_status: str
    execution_error: str | None
    retry_count: int
    idempotency_key: str
    created_at: datetime
    updated_at: datetime
    events: list[UnifiedApprovalEventResponse] = Field(default_factory=list)


class UnifiedApprovalQueueResponse(BaseModel):
    items: list[UnifiedApprovalResponse]
    counts_by_status: dict[str, int]
    total: int
