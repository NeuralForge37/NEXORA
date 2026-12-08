"""Audit Trail hash chain, tamper detection, concurrency, rollback integrity, and redaction tests."""

from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.logging import redact_sensitive_data
from app.modules.audit.models import AuditLog, AuditOutcome
from app.modules.audit.service import AuditService
from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
def test_sensitive_data_redaction_strips_secrets() -> None:
    payload = {
        "user": "alice@test.local",
        "password": "PlainPassword!",
        "nested": {
            "api_key": "sk-12345",
            "authorization": "Bearer abc",
            "refresh_token": "tok_xyz",
            "safe_note": "ok",
        },
        "items": [{"secret_value": "hidden"}],
    }
    redacted = redact_sensitive_data(payload)
    assert redacted["user"] == "alice@test.local"
    assert redacted["password"] == "[REDACTED]"
    assert redacted["nested"]["api_key"] == "[REDACTED]"
    assert redacted["nested"]["authorization"] == "[REDACTED]"
    assert redacted["nested"]["refresh_token"] == "[REDACTED]"
    assert redacted["nested"]["safe_note"] == "ok"
    assert redacted["items"][0]["secret_value"] == "[REDACTED]"


@pytest.mark.simulation
@pytest.mark.security
async def test_audit_concurrent_writes_transaction_rollback_and_tamper_detection(
    test_app, client: AsyncClient
) -> None:
    admin = await register_org_admin(client, email="audit@nexora.test", organization_name="Audit Org")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]

    # 1. Concurrent writes across independent async sessions MUST serialize cleanly without gaps
    async def write_concurrent(idx: int) -> None:
        async with test_app.state.db_manager.session_factory() as db:
            await AuditService.record_and_commit(
                db,
                organization_id=org_id,
                actor_user_id=user_id,
                actor_email="audit@nexora.test",
                action=f"CONCURRENT_EVENT_{idx}",
                resource_type="test_job",
                resource_id=str(idx),
                outcome=AuditOutcome.SUCCESS,
                request_id=f"req_conc_{idx}",
                metadata={"index": idx, "api_key": "must-be-redacted"},
            )

    await asyncio.gather(*(write_concurrent(i) for i in range(12)))

    # 2. Rolled-back transaction MUST leave zero orphan audit rows and MUST NOT break chain
    async with test_app.state.db_manager.session_factory() as db:
        try:
            async with AuditService.org_chain_guard(org_id):
                await AuditService.append_event(
                    db,
                    organization_id=org_id,
                    actor_user_id=user_id,
                    action="ABORTED_TX_EVENT",
                    resource_type="test_job",
                    request_id="req_aborted",
                )
                raise RuntimeError("Simulated domain transaction failure")
        except RuntimeError:
            await db.rollback()

    # Verify chain is valid and redaction worked
    verify_resp = await client.get("/api/v1/audit/verify-chain", headers=headers)
    assert verify_resp.status_code == 200
    verify_data = verify_resp.json()["data"]
    assert verify_data["valid"] is True
    assert verify_data["checked_count"] == 13  # 1 register + 12 concurrent

    logs_resp = await client.get("/api/v1/audit/logs?page_size=50", headers=headers)
    actions = [row["action"] for row in logs_resp.json()["data"]]
    assert "ABORTED_TX_EVENT" not in actions
    conc_row = next(r for r in logs_resp.json()["data"] if r["action"] == "CONCURRENT_EVENT_0")
    assert conc_row["metadata_json"]["api_key"] == "[REDACTED]"

    # 3. Direct DB tampering on sequence 3 MUST be detected by verify-chain
    async with test_app.state.db_manager.session_factory() as db:
        row = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.organization_id == org_id,
                    AuditLog.sequence_number == 3,
                )
            )
        ).scalar_one()
        row.action = "TAMPERED_ACTION"
        await db.commit()

    broken_resp = await client.get("/api/v1/audit/verify-chain", headers=headers)
    assert broken_resp.status_code == 200
    broken_data = broken_resp.json()["data"]
    assert broken_data["valid"] is False
    assert broken_data["broken_at_sequence"] == 3
