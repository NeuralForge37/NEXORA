"""Reusable Integration Library (SDK Facade) for NEXORA.

Composes NEXORA's existing security, reliability, idempotency, webhook verification,
SSRF-safe HTTP, and redaction utilities into one consistent developer interface
without duplicating underlying module implementations.
"""

from __future__ import annotations

import hmac
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field, model_validator

from app.core.logging import redact_pii_text, redact_sensitive_data
from app.modules.integrations.http_client import (
    execute_safe_http_request,
    validate_connector_url,
)
from app.modules.integrations.idempotency import IdempotencyService
from app.modules.integrations.service import compute_webhook_hmac_signature
from app.modules.mcp_gateway.security import reject_plaintext_secrets_in_config
from app.modules.reliability.engine import (
    RetryPolicy,
    classify_error,
    compute_backoff_ms,
    execute_with_reliability,
)
from app.modules.reliability.models import ErrorCategory

ExecutionMode = Literal["SIMULATION", "SANDBOX", "LIVE"]


class IntegrationAdapterConfig(BaseModel):
    """Standard validated configuration for any NEXORA integration adapter."""

    provider_key: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_\-]+$")
    execution_mode: ExecutionMode = "SIMULATION"
    base_url: str | None = Field(default=None, max_length=500)
    vault_secret_id: str | None = Field(default=None, max_length=64)
    timeout_seconds: float = Field(default=15.0, ge=0.1, le=120.0)
    max_attempts: int = Field(default=3, ge=1, le=5)
    is_idempotent: bool = True
    extra_config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _reject_plaintext_secrets(self) -> IntegrationAdapterConfig:
        reject_plaintext_secrets_in_config(self.extra_config)
        return self

    def to_retry_policy(self) -> RetryPolicy:
        """Build a bounded Module 17 RetryPolicy from this integration config."""
        return RetryPolicy(
            max_attempts=self.max_attempts if self.is_idempotent else 1,
            timeout_seconds=self.timeout_seconds,
            is_idempotent=self.is_idempotent,
        )


@dataclass(frozen=True)
class IntegrationCapabilityDeclaration:
    """Honest capability and execution-mode declaration for an integration."""

    provider_key: str
    display_name: str
    supported_modes: tuple[ExecutionMode, ...]
    verified_local_modes: tuple[ExecutionMode, ...]
    requires_vault_secret_for_external: bool
    supports_idempotency: bool
    supports_webhook_verification: bool
    operations: tuple[str, ...]
    limitations: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class IntegrationRequest:
    """Normalized request contract passed into an integration adapter."""

    operation: str
    payload: dict[str, Any]
    organization_id: str
    correlation_id: str
    idempotency_key: str | None = None
    is_idempotent: bool = True


@dataclass(frozen=True)
class IntegrationResponse:
    """Normalized response contract returned by an integration adapter."""

    provider_key: str
    operation: str
    execution_mode: ExecutionMode
    executed_externally: bool
    succeeded: bool
    status: str
    data: dict[str, Any] = field(default_factory=dict)
    error_category: str | None = None
    error_message: str | None = None
    attempts_made: int = 1
    latency_ms: int = 0


class BaseIntegrationAdapter(Protocol):
    """Canonical adapter contract for extending NEXORA integrations."""

    config: IntegrationAdapterConfig

    def declare_capabilities(self) -> IntegrationCapabilityDeclaration: ...

    async def health_check(self) -> IntegrationResponse: ...

    async def execute(self, request: IntegrationRequest) -> IntegrationResponse: ...


def verify_webhook_hmac_signature(
    *,
    secret: str,
    timestamp: int,
    raw_body: bytes,
    provided_signature: str,
    tolerance_seconds: int = 300,
    now_epoch: int | None = None,
) -> tuple[bool, str]:
    """Verify NEXORA HMAC-SHA256 webhook signature with replay-window protection."""
    now = int(time.time()) if now_epoch is None else int(now_epoch)
    if abs(now - int(timestamp)) > tolerance_seconds:
        return False, f"Webhook timestamp outside ±{tolerance_seconds}s replay window."
    expected = compute_webhook_hmac_signature(secret, int(timestamp), raw_body)
    if not hmac.compare_digest(expected, (provided_signature or "").strip()):
        return False, "Invalid HMAC-SHA256 webhook signature."
    return True, "Valid HMAC-SHA256 signature within replay window."


def build_redacted_integration_log(
    *,
    provider_key: str,
    operation: str,
    execution_mode: ExecutionMode,
    correlation_id: str,
    payload: dict[str, Any] | None = None,
    detail: str = "",
) -> dict[str, Any]:
    """Produce a PII- and secret-redacted structured log dictionary for integration calls."""
    safe_detail, _ = redact_pii_text(detail)
    safe_payload = redact_sensitive_data(payload or {})
    return {
        "provider_key": provider_key,
        "operation": operation,
        "execution_mode": execution_mode,
        "correlation_id": correlation_id,
        "payload_redacted": safe_payload if isinstance(safe_payload, dict) else {},
        "detail_redacted": safe_detail,
    }


class SimulationIntegrationFixtureAdapter:
    """Deterministic in-memory adapter fixture for testing custom NEXORA integrations."""

    def __init__(
        self,
        config: IntegrationAdapterConfig,
        *,
        fail_first_n: int = 0,
    ) -> None:
        self.config = config
        self._fail_first_n = max(0, fail_first_n)
        self._attempt_counter = 0

    def declare_capabilities(self) -> IntegrationCapabilityDeclaration:
        return IntegrationCapabilityDeclaration(
            provider_key=self.config.provider_key,
            display_name=f"Simulation Fixture ({self.config.provider_key})",
            supported_modes=("SIMULATION",),
            verified_local_modes=("SIMULATION",),
            requires_vault_secret_for_external=True,
            supports_idempotency=True,
            supports_webhook_verification=True,
            operations=("ping", "echo", "dispatch"),
            limitations=("Deterministic local SIMULATION fixture only; no external network calls.",),
        )

    async def health_check(self) -> IntegrationResponse:
        return IntegrationResponse(
            provider_key=self.config.provider_key,
            operation="health_check",
            execution_mode="SIMULATION",
            executed_externally=False,
            succeeded=True,
            status="HEALTHY",
            data={"mode": "SIMULATION", "external_network_used": False},
        )

    async def execute(self, request: IntegrationRequest) -> IntegrationResponse:
        started = time.perf_counter()
        policy = self.config.to_retry_policy()
        max_tries = policy.max_attempts if request.is_idempotent else 1
        attempts = 0
        last_err: Exception | None = None

        while attempts < max_tries:
            attempts += 1
            self._attempt_counter += 1
            if self._attempt_counter <= self._fail_first_n:
                last_err = ConnectionError("Simulated transient upstream 503 error")
                continue
            safe_payload = redact_sensitive_data(request.payload)
            return IntegrationResponse(
                provider_key=self.config.provider_key,
                operation=request.operation,
                execution_mode="SIMULATION",
                executed_externally=False,
                succeeded=True,
                status="SUCCEEDED",
                data={
                    "echo": safe_payload if isinstance(safe_payload, dict) else {},
                    "idempotency_key": request.idempotency_key,
                },
                attempts_made=attempts,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        category, _, _ = classify_error(last_err or RuntimeError("Simulated failure"))
        return IntegrationResponse(
            provider_key=self.config.provider_key,
            operation=request.operation,
            execution_mode="SIMULATION",
            executed_externally=False,
            succeeded=False,
            status="FAILED",
            error_category=category.value,
            error_message=str(last_err or "Simulated failure"),
            attempts_made=attempts,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


__all__ = [
    "BaseIntegrationAdapter",
    "ErrorCategory",
    "ExecutionMode",
    "IdempotencyService",
    "IntegrationAdapterConfig",
    "IntegrationCapabilityDeclaration",
    "IntegrationRequest",
    "IntegrationResponse",
    "RetryPolicy",
    "SimulationIntegrationFixtureAdapter",
    "build_redacted_integration_log",
    "classify_error",
    "compute_backoff_ms",
    "compute_webhook_hmac_signature",
    "execute_safe_http_request",
    "execute_with_reliability",
    "redact_pii_text",
    "redact_sensitive_data",
    "validate_connector_url",
    "verify_webhook_hmac_signature",
]
