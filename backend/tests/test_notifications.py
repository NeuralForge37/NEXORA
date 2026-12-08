"""Tests for Module 20 (Omnichannel Notification Center) & Stage 6 workflow integration."""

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
async def test_notifications_lifecycle_preferences_retries_and_isolation(
    client: AsyncClient,
) -> None:
    org_a = await register_org_admin(client, email="notif-a@acme.test", organization_name="Notif Org A")
    org_b = await register_org_admin(client, email="notif-b@beta.test", organization_name="Notif Org B")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    # Create a VIEWER member in Org A to test RBAC & per-user inbox isolation
    add_viewer = await client.post(
        "/api/v1/organizations/members",
        headers=h_a,
        json={
            "email": "viewer-notif@acme.test",
            "password": "StrongPassword!123",
            "full_name": "Viewer User",
            "role": "VIEWER",
        },
    )
    assert add_viewer.status_code == 201, add_viewer.text
    viewer_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-notif@acme.test", "password": "StrongPassword!123"},
    )
    assert viewer_login.status_code == 200
    h_viewer = _auth_headers(viewer_login.json()["data"])

    # 1. VIEWER cannot dispatch org notifications (403), but can manage own preferences
    denied = await client.post(
        "/api/v1/notifications/dispatch",
        headers=h_viewer,
        json={"title": "Denied", "body": "Nope", "channels": ["IN_APP"]},
    )
    assert denied.status_code == 403

    pref_update = await client.put(
        "/api/v1/notifications/preferences",
        headers=h_a,
        json={
            "in_app_enabled": True,
            "email_enabled": True,
            "email_address": "ops@acme.test",
            "whatsapp_phone": "+16505554321",
            "muted_categories": ["NOISY_CAT"],
        },
    )
    assert pref_update.status_code == 200, pref_update.text
    pref_data = pref_update.json()["data"]
    assert pref_data["email_enabled"] is True
    assert "4321" in (pref_data["whatsapp_phone_masked"] or "")
    assert "+16505554321" not in (pref_data["whatsapp_phone_masked"] or "")
    assert "NOISY_CAT" in pref_data["muted_categories"]

    # 2. Dispatch IN_APP + EMAIL (SIMULATION) + PII redaction check
    disp = await client.post(
        "/api/v1/notifications/dispatch",
        headers=h_a,
        json={
            "category": "OPERATIONS",
            "severity": "HIGH",
            "title": "Customer escalation for user@secret.test",
            "body": "Call back +16505559999 urgently.",
            "channels": ["IN_APP", "EMAIL"],
        },
    )
    assert disp.status_code == 201, disp.text
    notif = disp.json()["data"]
    assert "[REDACTED_EMAIL]" in notif["title"]
    assert "[REDACTED_PHONE]" in notif["body"]
    assert len(notif["deliveries"]) == 2
    assert all(d["status"] == "DELIVERED" for d in notif["deliveries"])

    # 3. Muted category skips delivery honestly
    muted_disp = await client.post(
        "/api/v1/notifications/dispatch",
        headers=h_a,
        json={"category": "NOISY_CAT", "title": "Muted", "body": "Skipped", "channels": ["IN_APP"]},
    )
    assert muted_disp.status_code == 201
    assert muted_disp.json()["data"]["deliveries"][0]["status"] == "SKIPPED"

    # 4. Simulated transient EMAIL failure -> retry recovery
    fail_disp = await client.post(
        "/api/v1/notifications/dispatch",
        headers=h_a,
        json={
            "category": "ALERTS",
            "title": "Retryable email alert",
            "body": "Testing retry behavior",
            "channels": ["EMAIL"],
            "email_override": "fail@acme.test",
        },
    )
    assert fail_disp.status_code == 201
    failed_delivery = fail_disp.json()["data"]["deliveries"][0]
    assert failed_delivery["status"] == "FAILED"
    assert failed_delivery["attempt_count"] == 1

    retried = await client.post(
        f"/api/v1/notifications/deliveries/{failed_delivery['id']}/retry?email_override=ok@acme.test",
        headers=h_a,
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["data"]["status"] == "DELIVERED"
    assert retried.json()["data"]["attempt_count"] == 2

    # 5. Cross-user & cross-tenant isolation on mark_read
    assert (
        await client.post(f"/api/v1/notifications/{notif['id']}/read", headers=h_viewer)
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/notifications/{notif['id']}/read", headers=h_b)
    ).status_code == 404

    # 6. Owner marks read & marks all read
    marked = await client.post(f"/api/v1/notifications/{notif['id']}/read", headers=h_a)
    assert marked.status_code == 200
    assert marked.json()["data"]["is_read"] is True

    mark_all = await client.post("/api/v1/notifications/read-all", headers=h_a)
    assert mark_all.status_code == 200
    inbox = (await client.get("/api/v1/notifications?unread_only=true", headers=h_a)).json()["data"]
    assert inbox["unread_count"] == 0


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage6_workflow_emit_notification_creates_module20_record(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="wf-notif@acme.test", organization_name="WF Notif Org")
    headers = _auth_headers(admin)

    wf = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Notify Ops Flow",
            "slug": "notify-ops-flow",
            "trigger_type": "MANUAL",
            "environment_mode": "SIMULATION",
            "steps": [
                {
                    "step_id": "step_notify",
                    "action_type": "emit_notification_event",
                    "config": {
                        "category": "WORKFLOW_DONE",
                        "severity": "WARNING",
                        "title": "Workflow Alert",
                        "message": "Stage 6 workflow emitted a real Module 20 notification!",
                    },
                }
            ],
        },
    )
    assert wf.status_code == 201, wf.text
    wf_id = wf.json()["data"]["id"]
    assert (
        await client.post(f"/api/v1/workflows/{wf_id}/versions/1/publish", headers=headers)
    ).status_code == 200

    run = await client.post(
        f"/api/v1/workflows/{wf_id}/execute",
        headers=headers,
        json={"input_payload": {}},
    )
    assert run.status_code == 201, run.text
    run_data = run.json()["data"]
    assert run_data["status"] == "SUCCEEDED"
    notif_id = run_data["output_payload"]["step_notify"]["notification_id"]
    assert notif_id

    inbox = (await client.get("/api/v1/notifications", headers=headers)).json()["data"]
    assert any(item["id"] == notif_id and item["source_module"] == "workflows" for item in inbox["items"])
