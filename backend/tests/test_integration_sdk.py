"""Unit tests for the Reusable Integration Library (app.modules.integrations.sdk)."""

from __future__ import annotations

import time

import pytest
from pydantic import ValidationError

from app.core.exceptions import ValidationDomainError
from app.modules.integrations.sdk import (
    IntegrationAdapterConfig,
    IntegrationRequest,
    SimulationIntegrationFixtureAdapter,
    build_redacted_integration_log,
    compute_webhook_hmac_signature,
    verify_webhook_hmac_signature,
)


@pytest.mark.simulation
def test_integration_sdk_rejects_plaintext_secrets_and_redacts_logs() -> None:
    """Config rejects plaintext credentials; log helper redacts PII and secrets."""
    with pytest.raises((ValidationError, ValidationDomainError)):
        IntegrationAdapterConfig(
            provider_key="custom_crm",
            extra_config={"api_key": "sk-live-plaintext-forbidden"},
        )

    cfg = IntegrationAdapterConfig(
        provider_key="custom_crm",
        execution_mode="SIMULATION",
        vault_secret_id="vault-sec-123",
        max_attempts=3,
        is_idempotent=True,
    )
    assert cfg.to_retry_policy().max_attempts == 3

    redacted = build_redacted_integration_log(
        provider_key="custom_crm",
        operation="sync_contact",
        execution_mode="SIMULATION",
        correlation_id="corr-sdk-1",
        payload={"authorization": "Bearer secret-abc", "input_tokens": 42},
        detail="Notify alice@example.com at +1-555-867-5309",
    )
    assert redacted["payload_redacted"]["authorization"] == "[REDACTED]"
    assert redacted["payload_redacted"]["input_tokens"] == 42
    assert "alice@example.com" not in redacted["detail_redacted"]
    assert "867-5309" not in redacted["detail_redacted"]


@pytest.mark.simulation
def test_integration_sdk_webhook_hmac_verification_and_replay_window() -> None:
    secret = "whsec-sdk-test-secret"  # nosec B105
    body = b'{"event":"deal.won","amount":5000}'
    now = int(time.time())
    sig = compute_webhook_hmac_signature(secret, now, body)

    ok, _ = verify_webhook_hmac_signature(
        secret=secret, timestamp=now, raw_body=body, provided_signature=sig, now_epoch=now
    )
    assert ok is True

    bad_sig, _ = verify_webhook_hmac_signature(
        secret=secret,
        timestamp=now,
        raw_body=body,
        provided_signature="sha256=0000",
        now_epoch=now,
    )
    assert bad_sig is False

    stale, reason = verify_webhook_hmac_signature(
        secret=secret,
        timestamp=now - 600,
        raw_body=body,
        provided_signature=compute_webhook_hmac_signature(secret, now - 600, body),
        tolerance_seconds=300,
        now_epoch=now,
    )
    assert stale is False
    assert "replay window" in reason


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_simulation_fixture_adapter_retry_and_non_idempotent_cap() -> None:
    cfg = IntegrationAdapterConfig(
        provider_key="sim_erp",
        execution_mode="SIMULATION",
        max_attempts=3,
        is_idempotent=True,
    )
    adapter = SimulationIntegrationFixtureAdapter(cfg, fail_first_n=1)
    caps = adapter.declare_capabilities()
    assert caps.verified_local_modes == ("SIMULATION",)
    assert (await adapter.health_check()).succeeded is True

    # Idempotent request retries transient failure and succeeds on attempt 2
    res_ok = await adapter.execute(
        IntegrationRequest(
            operation="dispatch",
            payload={"invoice": "INV-1", "token": "secret_val"},
            organization_id="org-1",
            correlation_id="corr-1",
            idempotency_key="idem-1",
            is_idempotent=True,
        )
    )
    assert res_ok.succeeded is True
    assert res_ok.executed_externally is False
    assert res_ok.attempts_made == 2
    assert res_ok.data["echo"]["token"] == "[REDACTED]"

    # Non-idempotent request refuses blind retry (capped at 1 attempt)
    non_idem_adapter = SimulationIntegrationFixtureAdapter(cfg, fail_first_n=2)
    res_fail = await non_idem_adapter.execute(
        IntegrationRequest(
            operation="charge",
            payload={"amount": 100},
            organization_id="org-1",
            correlation_id="corr-2",
            is_idempotent=False,
        )
    )
    assert res_fail.succeeded is False
    assert res_fail.attempts_made == 1
    assert res_fail.error_category == "DEPENDENCY_UNAVAILABLE"
