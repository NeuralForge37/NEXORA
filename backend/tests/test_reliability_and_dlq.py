"""Tests for Module 17 (Reliability & Error Handling): retry, circuit breaker, DLQ, RBAC & isolation."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.database import utcnow
from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.modules.reliability.engine import (
    RetryPolicy,
    execute_with_reliability,
)
from app.modules.reliability.models import CircuitBreakerMode, CircuitBreakerState
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_reliability_retry_circuit_breaker_dlq_replay_and_isolation(
    client: AsyncClient,
) -> None:
    admin_a = await register_org_admin(client, email="rel-a@acme.test", organization_name="Rel Org A")
    admin_b = await register_org_admin(client, email="rel-b@beta.test", organization_name="Rel Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    # Create AUDITOR in Org A to verify least-privilege RBAC (read=200, manage=403)
    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "rel-auditor@acme.test",
                "password": "StrongPassword!123",
                "full_name": "Reliability Auditor",
                "role": "AUDITOR",
            },
        )
    ).status_code == 201
    auditor_session = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "rel-auditor@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_auditor = _auth_headers(auditor_session)

    # AUDITOR can read overview/errors/dlq/circuit-breakers, but cannot mutate (403)
    assert (await client.get("/api/v1/reliability/overview", headers=h_auditor)).status_code == 200
    assert (
        await client.post(
            "/api/v1/reliability/simulate-policy",
            headers=h_auditor,
            json={"dependency_key": "sim_auditor_dep", "scenario": "TRANSIENT_RECOVER"},
        )
    ).status_code == 403

    # 1. Transient failure recovers with bounded exponential backoff
    transient = await client.post(
        "/api/v1/reliability/simulate-policy",
        headers=h_a,
        json={
            "dependency_key": "sim_transient_dep",
            "operation_name": "sync_contact",
            "scenario": "TRANSIENT_RECOVER",
            "is_idempotent": True,
            "max_attempts": 3,
        },
    )
    assert transient.status_code == 200, transient.text
    tr_data = transient.json()["data"]
    assert tr_data["succeeded"] is True
    assert tr_data["attempts_made"] == 2
    assert tr_data["circuit_state"] == "CLOSED"
    assert tr_data["dlq_job_id"] is None
    assert len(tr_data["backoff_ms_schedule"]) == 1

    # 2. Persistent failure exhausts retries, enqueues idempotent DLQ job, and trips Circuit Breaker OPEN
    fail_resp = await client.post(
        "/api/v1/reliability/simulate-policy",
        headers=h_a,
        json={
            "dependency_key": "sim_failing_dep",
            "operation_name": "dispatch_webhook",
            "scenario": "ALWAYS_FAIL",
            "is_idempotent": True,
            "max_attempts": 3,
            "failure_threshold": 3,
            "recovery_timeout_seconds": 60,
        },
    )
    assert fail_resp.status_code == 200, fail_resp.text
    f_data = fail_resp.json()["data"]
    assert f_data["succeeded"] is False
    assert f_data["attempts_made"] == 3
    assert f_data["circuit_state"] == "OPEN"
    assert f_data["dlq_job_id"] is not None
    dlq_id = f_data["dlq_job_id"]

    # Immediate subsequent call fails fast with CIRCUIT_OPEN (0 upstream attempts)
    fast_fail = await client.post(
        "/api/v1/reliability/simulate-policy",
        headers=h_a,
        json={
            "dependency_key": "sim_failing_dep",
            "operation_name": "dispatch_webhook",
            "scenario": "TRANSIENT_RECOVER",
            "is_idempotent": True,
            "max_attempts": 3,
            "failure_threshold": 3,
            "recovery_timeout_seconds": 60,
        },
    )
    assert fast_fail.status_code == 200, fast_fail.text
    ff_data = fast_fail.json()["data"]
    assert ff_data["succeeded"] is False
    assert ff_data["error_category"] == "CIRCUIT_OPEN"
    assert ff_data["circuit_state"] == "OPEN"

    # Reset circuit breaker back to CLOSED
    reset_resp = await client.post(
        "/api/v1/reliability/circuit-breakers/sim_failing_dep/reset", headers=h_a
    )
    assert reset_resp.status_code == 200, reset_resp.text
    assert reset_resp.json()["data"]["state"] == "CLOSED"

    # 3. Safe DLQ retry succeeds once and prevents replay on second retry (409)
    retry1 = await client.post(
        f"/api/v1/reliability/dlq/{dlq_id}/retry",
        headers=h_a,
        json={"simulate_recovery": True, "note": "Verified safe replay"},
    )
    assert retry1.status_code == 200, retry1.text
    assert retry1.json()["data"]["status"] == "RESOLVED"

    retry2 = await client.post(
        f"/api/v1/reliability/dlq/{dlq_id}/retry",
        headers=h_a,
        json={"simulate_recovery": True, "note": "Duplicate replay attempt"},
    )
    assert retry2.status_code == 409

    # 4. Timeout failure is classified accurately as TIMEOUT
    timeout_resp = await client.post(
        "/api/v1/reliability/simulate-policy",
        headers=h_a,
        json={
            "dependency_key": "sim_timeout_dep",
            "operation_name": "slow_downstream_call",
            "scenario": "TIMEOUT",
            "is_idempotent": True,
            "max_attempts": 1,
            "timeout_seconds": 0.05,
        },
    )
    assert timeout_resp.status_code == 200, timeout_resp.text
    assert timeout_resp.json()["data"]["error_category"] == "TRANSIENT_TIMEOUT"

    # 5. Non-idempotent failure MUST NOT blindly retry automatically OR manually (422)
    non_idem = await client.post(
        "/api/v1/reliability/simulate-policy",
        headers=h_a,
        json={
            "dependency_key": "sim_payment_dep",
            "operation_name": "charge_invoice",
            "scenario": "NON_IDEMPOTENT_FAIL",
            "is_idempotent": False,
            "max_attempts": 3,
        },
    )
    assert non_idem.status_code == 200, non_idem.text
    ni_data = non_idem.json()["data"]
    assert ni_data["attempts_made"] == 1
    assert ni_data["dlq_job_id"] is not None
    ni_dlq_id = ni_data["dlq_job_id"]

    # Manual retry of non-idempotent DLQ job is refused (422)
    refused_retry = await client.post(
        f"/api/v1/reliability/dlq/{ni_dlq_id}/retry",
        headers=h_a,
        json={"simulate_recovery": True},
    )
    assert refused_retry.status_code == 422

    # Operator can discard non-idempotent DLQ job safely
    discard_resp = await client.post(
        f"/api/v1/reliability/dlq/{ni_dlq_id}/discard",
        headers=h_a,
        json={"reason": "Manually reconciled outside automated retry"},
    )
    assert discard_resp.status_code == 200
    assert discard_resp.json()["data"]["status"] == "DISCARDED"

    # 6. Cross-tenant isolation: Org B cannot read or act on Org A's DLQ or circuit breakers
    assert (await client.get("/api/v1/reliability/dlq", headers=h_b)).json()["data"]["items"] == []
    assert (
        await client.get("/api/v1/reliability/circuit-breakers", headers=h_b)
    ).json()["data"]["items"] == []
    assert (
        await client.post(f"/api/v1/reliability/dlq/{ni_dlq_id}/discard", headers=h_b, json={"reason": "hijack"})
    ).status_code == 404
    assert (
        await client.post("/api/v1/reliability/circuit-breakers/sim_failing_dep/reset", headers=h_b)
    ).status_code == 404


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_circuit_breaker_open_to_half_open_to_closed_transition(
    client: AsyncClient, test_app
) -> None:
    """Directly verify CLOSED -> OPEN -> HALF_OPEN -> CLOSED transition after recovery timeout."""
    admin = await register_org_admin(client, email="cb-unit@acme.test", organization_name="CB Unit Org")
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]
    dep_key = "unit_cb_dep"

    ctx = AuthContext(
        user_id=user_id,
        email="cb-unit@acme.test",
        full_name="CB Unit Admin",
        organization_id=org_id,
        organization_name="CB Unit Org",
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="corr-cb-unit",
    )

    async def always_fail(_attempt: int) -> str:
        raise ConnectionError("simulated downstream outage")

    async def healthy_call(_attempt: int) -> str:
        return "recovered"

    policy = RetryPolicy(
        max_attempts=1,
        base_backoff_ms=5,
        max_backoff_ms=10,
        timeout_seconds=1.0,
        failure_threshold=2,
        recovery_timeout_seconds=10,
        is_idempotent=True,
    )

    async with test_app.state.db_manager.session_factory() as db:
        # 2 consecutive failures trip CLOSED -> OPEN
        for idx in range(2):
            res = await execute_with_reliability(
                db,
                ctx=ctx,
                settings=test_app.state.settings,
                source_module="unit_test",
                operation_name="probe",
                dependency_key=dep_key,
                policy=policy,
                operation=always_fail,
                payload_for_dlq={"probe": idx},
                idempotency_key=f"idem-{idx}",
            )
            assert res.succeeded is False

        # Verify OPEN circuit blocks immediately
        cb = await db.scalar(
            select(CircuitBreakerState).where(
                CircuitBreakerState.organization_id == org_id,
                CircuitBreakerState.dependency_key == dep_key,
            )
        )
        assert cb is not None
        assert cb.state == CircuitBreakerMode.OPEN.value

        blocked = await execute_with_reliability(
            db,
            ctx=ctx,
            settings=test_app.state.settings,
            source_module="unit_test",
            operation_name="probe",
            dependency_key=dep_key,
            policy=policy,
            operation=healthy_call,
        )
        assert blocked.succeeded is False
        assert blocked.error_category == "CIRCUIT_OPEN"

        # Backdate opened_at past recovery_timeout_seconds -> transitions OPEN -> HALF_OPEN -> CLOSED on success
        cb.opened_at = utcnow() - timedelta(seconds=30)
        await db.commit()

        recovered = await execute_with_reliability(
            db,
            ctx=ctx,
            settings=test_app.state.settings,
            source_module="unit_test",
            operation_name="probe",
            dependency_key=dep_key,
            policy=policy,
            operation=healthy_call,
        )
        assert recovered.succeeded is True
        assert recovered.value == "recovered"
        assert recovered.circuit_state == CircuitBreakerMode.CLOSED.value
