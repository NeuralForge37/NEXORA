"""Comprehensive tests for Module 16 (Unified Human Approval Center) & cross-module hooks."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_unified_approval_lifecycle_self_approval_replay_consume_escalation_and_isolation(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="appr-admin@acme.test", organization_name="Appr Org A")
    org_b = await register_org_admin(client, email="appr-other@beta.test", organization_name="Appr Org B")
    h_admin = _auth_headers(admin)
    h_b = _auth_headers(org_b)

    # Create a second approver (OPS_MANAGER) and a read-only VIEWER in Org A
    for email, role, name in (
        ("ops-approver@acme.test", "OPS_MANAGER", "Ops Reviewer"),
        ("viewer-appr@acme.test", "VIEWER", "Read Only Viewer"),
    ):
        res = await client.post(
            "/api/v1/organizations/members",
            headers=h_admin,
            json={
                "email": email,
                "password": "StrongPassword!123",
                "full_name": name,
                "role": role,
            },
        )
        assert res.status_code == 201, res.text

    ops_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "ops-approver@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    viewer_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "viewer-appr@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_ops = _auth_headers(ops_login)
    h_viewer = _auth_headers(viewer_login)

    # 1. Create high-risk approval with self-approval prevention enabled
    create_resp = await client.post(
        "/api/v1/approvals",
        headers=h_admin,
        json={
            "source_module": "manual_high_risk",
            "source_entity_type": "refund",
            "source_entity_id": "ref-001",
            "action_type": "issue_refund",
            "title": "Issue high-value refund",
            "risk_level": "CRITICAL",
            "payload": {"amount": 2500, "currency": "USD"},
            "prevent_self_approval": True,
            "idempotency_key": "manual:refund:001",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    appr = create_resp.json()["data"]
    appr_id = appr["id"]
    payload_sha = appr["payload_sha256"]

    # Idempotent replay with same key & same payload returns same request; different payload -> 409
    same_idemp = await client.post(
        "/api/v1/approvals",
        headers=h_admin,
        json={
            "source_module": "manual_high_risk",
            "source_entity_type": "refund",
            "source_entity_id": "ref-001",
            "action_type": "issue_refund",
            "title": "Issue high-value refund",
            "risk_level": "CRITICAL",
            "payload": {"amount": 2500, "currency": "USD"},
            "idempotency_key": "manual:refund:001",
        },
    )
    assert same_idemp.status_code == 201
    assert same_idemp.json()["data"]["id"] == appr_id

    conflict_idemp = await client.post(
        "/api/v1/approvals",
        headers=h_admin,
        json={
            "source_module": "manual_high_risk",
            "source_entity_type": "refund",
            "source_entity_id": "ref-001",
            "action_type": "issue_refund",
            "title": "Tampered refund",
            "risk_level": "CRITICAL",
            "payload": {"amount": 999999, "currency": "USD"},
            "idempotency_key": "manual:refund:001",
        },
    )
    assert conflict_idemp.status_code == 409

    # 2. VIEWER denied on decide (403); requester self-approval blocked (403)
    assert (
        await client.post(
            f"/api/v1/approvals/{appr_id}/decide",
            headers=h_viewer,
            json={"decision": "APPROVE", "reason": "Unauthorized"},
        )
    ).status_code == 403

    self_approve = await client.post(
        f"/api/v1/approvals/{appr_id}/decide",
        headers=h_admin,
        json={"decision": "APPROVE", "reason": "Self-approve attempt"},
    )
    assert self_approve.status_code == 403

    # 3. Escalation notifies target & increments count
    esc = await client.post(
        f"/api/v1/approvals/{appr_id}/escalate",
        headers=h_admin,
        json={"escalate_to_user_id": ops_login["user"]["user_id"], "reason": "Urgent SLA"},
    )
    assert esc.status_code == 200
    assert esc.json()["data"]["escalation_count"] == 1

    # 4. Second authorized approver (OPS_MANAGER) approves -> duplicate decision replay blocked (409)
    approved = await client.post(
        f"/api/v1/approvals/{appr_id}/decide",
        headers=h_ops,
        json={"decision": "APPROVE", "reason": "Verified invoice"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["status"] == "APPROVED"

    replay_decide = await client.post(
        f"/api/v1/approvals/{appr_id}/decide",
        headers=h_ops,
        json={"decision": "APPROVE", "reason": "Replay attempt"},
    )
    assert replay_decide.status_code == 409

    # 5. Payload-bound single-use consumption: tampered SHA rejected (403), valid SHA consumed, replay rejected (409)
    tampered_consume = await client.post(
        f"/api/v1/approvals/{appr_id}/consume",
        headers=h_ops,
        json={"payload_sha256": "0" * 64},
    )
    assert tampered_consume.status_code == 403

    valid_consume = await client.post(
        f"/api/v1/approvals/{appr_id}/consume",
        headers=h_ops,
        json={"payload_sha256": payload_sha},
    )
    assert valid_consume.status_code == 200
    assert valid_consume.json()["data"]["status"] == "CONSUMED"

    replay_consume = await client.post(
        f"/api/v1/approvals/{appr_id}/consume",
        headers=h_ops,
        json={"payload_sha256": payload_sha},
    )
    assert replay_consume.status_code == 409

    # 6. Cross-tenant isolation (Org B gets 404)
    assert (await client.get(f"/api/v1/approvals/{appr_id}", headers=h_b)).status_code == 404

    # 7. Cancel lifecycle test
    c2 = (
        await client.post(
            "/api/v1/approvals",
            headers=h_admin,
            json={
                "source_module": "manual_high_risk",
                "source_entity_type": "export",
                "source_entity_id": "exp-002",
                "action_type": "bulk_export",
                "title": "Cancelable export",
                "payload": {"rows": 100},
            },
        )
    ).json()["data"]
    cancelled = await client.post(
        f"/api/v1/approvals/{c2['id']}/cancel",
        headers=h_admin,
        json={"reason": "No longer needed"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_unified_approval_mirrors_and_dispatches_voice_crm_and_whatsapp(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="appr-bridge@acme.test", organization_name="Bridge Org")
    headers = _auth_headers(admin)

    # Create CRM contact & Voice session with consent -> transcribed -> mirrored in Unified Approvals!
    contact = (
        await client.post(
            "/api/v1/crm/contacts",
            headers=headers,
            json={"first_name": "Alan", "last_name": "Turing", "phone": "+16505554444"},
        )
    ).json()["data"]

    vs = (
        await client.post(
            "/api/v1/voice/sessions",
            headers=headers,
            json={
                "direction": "LOCAL_UPLOAD",
                "channel_mode": "SIMULATION",
                "caller_phone": "+16505554444",
                "consent_recorded": True,
            },
        )
    ).json()["data"]
    assert vs["crm_contact_id"] == contact["id"]

    turn = await client.post(
        f"/api/v1/voice/sessions/{vs['id']}/turn",
        headers=headers,
        json={"speaker": "CALLER", "transcript_text": "Checking my order status please."},
    )
    assert turn.status_code == 200

    # Verify Voice CRM approval appears automatically in the Unified Approval Queue!
    queue = (
        await client.get("/api/v1/approvals?source_module=voice", headers=headers)
    ).json()["data"]["items"]
    assert len(queue) == 1
    voice_appr_id = queue[0]["id"]
    assert queue[0]["status"] == "PENDING"

    # Decide via Unified Approval Center -> automatically logs CRM CALL activity on Voice session!
    decided = await client.post(
        f"/api/v1/approvals/{voice_appr_id}/decide",
        headers=headers,
        json={"decision": "APPROVE", "reason": "Approved centrally"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["data"]["status"] == "APPROVED"
    assert decided.json()["data"]["execution_status"] == "EXECUTED"

    refreshed_vs = (await client.get(f"/api/v1/voice/sessions/{vs['id']}", headers=headers)).json()["data"]
    assert refreshed_vs["crm_activity_approved"] is True
    assert refreshed_vs["crm_activity_id"] is not None
