"""Pydantic schemas for Module 17 (Reliability & Error Handling)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ReliabilityErrorEventResponse(BaseModel):
    id: str
    correlation_id: str
    source_module: str
    operation_name: str
    dependency_key: str
    error_category: str
    severity: str
    retryable: bool
    attempt_number: int
    max_attempts: int
    duration_ms: int
    message_redacted: str
    metadata_json: dict[str, Any]
    created_at: datetime


class DeadLetterJobResponse(BaseModel):
    id: str
    correlation_id: str
    source_module: str
    operation_name: str
    dependency_key: str
    idempotency_key: str
    is_idempotent: bool
    payload_sha256: str
    payload_redacted_json: dict[str, Any]
    error_category: str
    last_error: str
    status: str
    retry_count: int
    max_retries: int
    escalated: bool
    last_retried_at: datetime | None
    resolved_at: datetime | None
    resolved_by: str | None
    created_at: datetime
    updated_at: datetime


class CircuitBreakerResponse(BaseModel):
    id: str
    dependency_key: str
    state: str
    failure_count: int
    success_count: int
    failure_threshold: int
    recovery_timeout_seconds: int
    last_failure_at: datetime | None
    last_success_at: datetime | None
    opened_at: datetime | None
    last_error: str | None
    updated_at: datetime


class DLQRetryRequest(BaseModel):
    simulate_recovery: bool = True
    note: str = Field(default="Manual operator retry", max_length=300)


class DLQDiscardRequest(BaseModel):
    reason: str = Field(default="Discarded by operator", min_length=3, max_length=300)


class ReliabilitySimulatePolicyRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    dependency_key: str = Field(default="sim_crm_webhook", min_length=2, max_length=120)
    operation_name: str = Field(default="dispatch_sync_event", min_length=2, max_length=120)
    scenario: Literal[
        "TRANSIENT_RECOVER", "ALWAYS_FAIL", "TIMEOUT", "NON_IDEMPOTENT_FAIL"
    ] = "TRANSIENT_RECOVER"
    is_idempotent: bool = True
    max_attempts: int = Field(default=3, ge=1, le=5)
    timeout_seconds: float = Field(default=0.2, ge=0.02, le=5.0)
    failure_threshold: int = Field(default=3, ge=1, le=10)
    recovery_timeout_seconds: int = Field(default=30, ge=1, le=300)
    idempotency_key: str | None = Field(default=None, max_length=160)


class ReliabilitySimulatePolicyResponse(BaseModel):
    succeeded: bool
    attempts_made: int
    circuit_state: str
    error_category: str | None
    dlq_job_id: str | None
    backoff_ms_schedule: list[int]
    correlation_id: str
    detail: str
