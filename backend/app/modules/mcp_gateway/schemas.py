"""Pydantic schemas for Module 9 (MCP Gateway, Tool Governance & Exposure)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.mcp_gateway.models import (
    MCPEnvironmentMode,
    MCPTransportType,
    MCPTrustClassification,
    ToolRiskClass,
)


class MCPServerCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    description: str = Field(default="", max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=36)
    transport_type: MCPTransportType
    environment_mode: MCPEnvironmentMode = MCPEnvironmentMode.LOCAL
    connection_config: dict[str, Any] = Field(default_factory=dict)
    vault_secret_id: str | None = Field(default=None, max_length=36)
    trust_classification: MCPTrustClassification = MCPTrustClassification.UNTRUSTED
    timeout_seconds: int = Field(default=15, ge=1, le=120)


class MCPServerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    connection_config: dict[str, Any] | None = None
    vault_secret_id: str | None = Field(default=None, max_length=36)
    timeout_seconds: int | None = Field(default=None, ge=1, le=120)


class MCPServerApprovalDecisionRequest(BaseModel):
    trust_classification: MCPTrustClassification = MCPTrustClassification.LOCAL_TEST
    reason: str = Field(default="", max_length=500)


class MCPServerResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    slug: str
    description: str
    transport_type: str
    environment_mode: str
    connection_config: dict[str, Any]
    vault_secret_id: str | None
    status: str
    approval_status: str
    trust_classification: str
    health_status: str
    timeout_seconds: int
    discovered_resources: list[dict[str, Any]]
    discovered_prompts: list[dict[str, Any]]
    last_connected_at: datetime | None
    last_error_summary: str | None
    approved_by: str | None
    approved_at: datetime | None
    created_by: str | None
    created_at: datetime
    updated_at: datetime


class MCPToolPolicyUpdateRequest(BaseModel):
    risk_class: ToolRiskClass | None = None
    required_permission: str | None = Field(default=None, max_length=64)
    requires_approval: bool | None = None
    is_enabled: bool | None = None
    approve_current_schema: bool = False


class MCPDiscoveredToolResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    server_id: str
    namespaced_name: str
    raw_tool_name: str
    description: str
    description_has_injection_signal: bool
    input_schema: dict[str, Any]
    output_metadata: dict[str, Any]
    schema_fingerprint: str
    approved_schema_fingerprint: str | None
    revalidation_required: bool
    risk_class: str
    required_permission: str
    requires_approval: bool
    is_enabled: bool
    last_discovered_at: datetime
    created_at: datetime
    updated_at: datetime


class MCPToolExecuteRequest(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)
    workspace_id: str | None = Field(default=None, max_length=36)
    approval_request_id: str | None = Field(default=None, max_length=36)
    agent_id: str | None = Field(default=None, max_length=36)


class MCPApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str = Field(default="", max_length=500)


class MCPApprovalRequestResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    server_id: str
    tool_id: str
    requested_by: str
    action_summary: str
    arguments_sha256: str
    schema_fingerprint: str
    arguments_preview: dict[str, Any]
    status: str
    decided_by: str | None
    decision_reason: str | None
    decided_at: datetime | None
    expires_at: datetime
    consumed_at: datetime | None
    created_at: datetime


class MCPExecutionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    server_id: str
    tool_id: str | None
    namespaced_tool_name: str
    caller_user_id: str | None
    agent_id: str | None
    approval_request_id: str | None
    request_id: str
    environment_mode: str
    policy_decision: str
    status: str
    duration_ms: int
    arguments_summary: dict[str, Any]
    result_summary: dict[str, Any]
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class MCPDiscoveryResponse(BaseModel):
    server: MCPServerResponse
    protocol_version: str
    server_info_name: str
    discovered_tools_count: int
    revalidation_flagged_count: int
    discovered_resources_count: int
    discovered_prompts_count: int
    tools: list[MCPDiscoveredToolResponse]


class MCPExposureUpdateRequest(BaseModel):
    is_enabled: bool
    workspace_id: str | None = Field(default=None, max_length=36)


class MCPExposurePolicyResponse(BaseModel):
    capability_key: str
    exposed_tool_name: str
    description: str
    risk_class: str
    required_permission: str
    is_enabled: bool
    exposure_mode: str
    workspace_id: str | None
    availability_note: str
