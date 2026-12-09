"""Pydantic schemas for Module 10 (Workflow Automation Center & Execution Engine)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.workflows.models import WorkflowTriggerType


class WorkflowStepDefinition(BaseModel):
    step_id: str = Field(min_length=1, max_length=80, pattern="^[a-zA-Z0-9_-]+$")
    action_type: str = Field(min_length=2, max_length=64)
    name: str = Field(default="", max_length=140)
    config: dict[str, Any] = Field(default_factory=dict)
    requires_approval: bool = False
    next_step_id: str | None = Field(default=None, max_length=80)
    on_true_step_id: str | None = Field(default=None, max_length=80)
    on_false_step_id: str | None = Field(default=None, max_length=80)


class WorkflowTriggerConfig(BaseModel):
    trigger_type: WorkflowTriggerType = WorkflowTriggerType.MANUAL
    event_name: str | None = Field(default=None, max_length=120)
    cron_expression: str | None = Field(default=None, max_length=100)
    webhook_slug: str | None = Field(default=None, max_length=120)
    interval_seconds: int | None = Field(default=None, ge=60, le=86400)
    max_retries: int | None = Field(default=None, ge=0, le=2)
    schedule_enabled: bool = True


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    description: str = Field(default="", max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=36)
    environment_mode: Literal["SIMULATION", "LOCAL", "SANDBOX", "LIVE"] = "SIMULATION"
    max_steps: int = Field(default=15, ge=1, le=50)
    timeout_seconds: int = Field(default=30, ge=1, le=180)
    trigger_config: WorkflowTriggerConfig = Field(default_factory=WorkflowTriggerConfig)
    steps: list[WorkflowStepDefinition] = Field(default_factory=list)
    changelog: str = Field(default="Initial draft v1", max_length=400)


class WorkflowVersionCreateRequest(BaseModel):
    trigger_config: WorkflowTriggerConfig = Field(default_factory=WorkflowTriggerConfig)
    steps: list[WorkflowStepDefinition] = Field(min_length=1)
    changelog: str = Field(default="", max_length=400)


class WorkflowVersionUpdateRequest(BaseModel):
    trigger_config: WorkflowTriggerConfig | None = None
    steps: list[WorkflowStepDefinition] | None = None
    changelog: str | None = Field(default=None, max_length=400)


class WorkflowVersionResponse(BaseModel):
    id: str
    workflow_id: str
    version_number: int
    status: str
    trigger_config: dict[str, Any]
    steps: list[dict[str, Any]]
    changelog: str
    published_at: datetime | None
    created_at: datetime


class WorkflowResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    slug: str
    description: str
    environment_mode: str
    status: str
    latest_version: int
    published_version: int | None
    max_steps: int
    timeout_seconds: int
    owner_user_id: str | None
    created_at: datetime
    updated_at: datetime
    versions: list[WorkflowVersionResponse] = Field(default_factory=list)


class WorkflowValidationResponse(BaseModel):
    valid: bool
    errors: list[str]
    warnings: list[str]
    step_count: int
    scheduler_note: str | None = None


class WorkflowExecuteRequest(BaseModel):
    input_payload: dict[str, Any] = Field(default_factory=dict)
    workspace_id: str | None = Field(default=None, max_length=36)
    version_number: int | None = Field(default=None, ge=1)
    requested_environment: Literal["SIMULATION", "LOCAL", "SANDBOX", "LIVE"] | None = None
    approval_id: str | None = Field(default=None, max_length=36)


class WorkflowReplayRequest(BaseModel):
    mode: Literal["from_failed_step", "full"] = "from_failed_step"
    input_override: dict[str, Any] | None = None
    approval_id: str | None = Field(default=None, max_length=36)


class WorkflowStepRunResponse(BaseModel):
    id: str
    step_index: int
    step_id: str
    action_type: str
    risk_class: str
    status: str
    retry_count: int
    input_summary: dict[str, Any]
    output_summary: dict[str, Any]
    error_message: str | None
    duration_ms: int
    approval_id: str | None
    created_at: datetime


class WorkflowRunResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    workflow_id: str
    version_number: int
    trigger_type: str
    environment_mode: str
    correlation_id: str
    status: str
    input_payload: dict[str, Any]
    output_payload: dict[str, Any]
    error_message: str | None
    retry_count: int
    nesting_depth: int
    actor_user_id: str | None
    started_at: datetime
    completed_at: datetime | None
    steps: list[WorkflowStepRunResponse] = Field(default_factory=list)


class WorkflowApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str = Field(default="", max_length=500)


class WorkflowApprovalResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    workflow_id: str
    version_number: int
    run_id: str
    step_id: str
    action_type: str
    arguments_sha256: str
    arguments_preview: dict[str, Any]
    status: str
    requested_by: str | None
    decided_by: str | None
    decision_reason: str | None
    decided_at: datetime | None
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime
