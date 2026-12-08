"""Pydantic schemas for Module 13 (API Connectors, Webhooks & Deliveries)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.integrations.models import ConnectorAuthType, WebhookDirection


class APIConnectorCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    description: str = Field(default="", max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=36)
    base_url: str = Field(min_length=8, max_length=500)
    auth_type: ConnectorAuthType = ConnectorAuthType.NONE
    auth_header_name: str = Field(default="Authorization", min_length=2, max_length=80)
    vault_secret_id: str | None = Field(default=None, max_length=36)
    allowed_methods: list[str] = Field(default_factory=lambda: ["GET"])
    allowed_endpoint_patterns: list[str] = Field(default_factory=lambda: ["/*"])
    environment_mode: Literal["SIMULATION", "LOCAL", "SANDBOX", "LIVE"] = "LOCAL"
    trusted_local_infra: bool = False
    timeout_seconds: int = Field(default=15, ge=1, le=120)
    max_response_bytes: int = Field(default=65536, ge=1024, le=1048576)
    rate_limit_per_minute: int = Field(default=60, ge=1, le=600)


class APIConnectorResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    slug: str
    description: str
    base_url: str
    auth_type: str
    auth_header_name: str
    vault_secret_id: str | None
    allowed_methods: list[str]
    allowed_endpoint_patterns: list[str]
    environment_mode: str
    trusted_local_infra: bool
    timeout_seconds: int
    max_response_bytes: int
    rate_limit_per_minute: int
    status: str
    health_status: str
    last_tested_at: datetime | None
    last_error_summary: str | None
    created_at: datetime
    updated_at: datetime


class APIConnectorExecuteRequest(BaseModel):
    method: str = Field(default="GET", max_length=12)
    endpoint_path: str = Field(default="/", max_length=400)
    json_body: dict[str, Any] | None = None
    headers: dict[str, str] = Field(default_factory=dict)


class APIConnectorExecuteResponse(BaseModel):
    connector_id: str
    status_code: int
    byte_length: int
    headers_summary: dict[str, str]
    body_json: dict[str, Any] | list[Any] | None
    body_text: str


class WebhookEndpointCreateRequest(BaseModel):
    direction: WebhookDirection
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    workspace_id: str | None = Field(default=None, max_length=36)
    target_url: str | None = Field(default=None, max_length=500)
    trusted_local_infra: bool = False
    vault_secret_id: str = Field(min_length=1, max_length=36)
    allowed_events: list[str] = Field(default_factory=lambda: ["*"])
    target_workflow_id: str | None = Field(default=None, max_length=36)
    environment_mode: Literal["SIMULATION", "LOCAL", "SANDBOX", "LIVE"] = "LOCAL"
    timeout_seconds: int = Field(default=15, ge=1, le=60)
    max_retries: int = Field(default=3, ge=0, le=5)


class WebhookEndpointResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    direction: str
    name: str
    slug: str
    target_url: str | None
    trusted_local_infra: bool
    vault_secret_id: str
    signature_configured: bool
    allowed_events: list[str]
    target_workflow_id: str | None
    environment_mode: str
    timeout_seconds: int
    max_retries: int
    is_enabled: bool
    inbound_path: str | None
    created_at: datetime
    updated_at: datetime


class OutboundWebhookDispatchRequest(BaseModel):
    event_type: str = Field(min_length=2, max_length=120)
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=2, max_length=160)
    is_idempotent_operation: bool = True


class WebhookDeliveryResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    webhook_id: str
    direction: str
    event_type: str
    idempotency_key: str | None
    payload_sha256: str
    signature_valid: bool
    status: str
    attempt_count: int
    http_status: int | None
    response_summary: dict[str, Any]
    error_message: str | None
    workflow_run_id: str | None
    created_at: datetime
    completed_at: datetime | None
