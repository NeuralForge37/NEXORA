"""End-to-end Stage 7 Communication Integrations acceptance test (SIMULATION mode)."""

from __future__ import annotations

import json
import time

import pytest
from httpx import AsyncClient

from app.modules.whatsapp.adapters import compute_meta_hub_signature_256
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage7_full_e2e_whatsapp_rag_agent_approval_crm_notification_audit(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify full Section 6 target flow with zero external network calls."""
    # Guarantee no external Gemini SDK call can occur
    from google import genai

    def _forbid_external(*_args, **_kwargs):
        raise AssertionError("External genai.Client must not be called in SIMULATION E2E test")

    monkeypatch.setattr(genai, "Client", _forbid_external)

    admin = await register_org_admin(client, email="e2e-s7@acme.test", organization_name="Stage 7 E2E Org")
    headers = _auth_headers(admin)

    # 1. Workspace + CRM Contact
    ws_id = (
        await client.post(
            "/api/v1/workspaces",
            headers=headers,
            json={"name": "Support Ops", "slug": "support-ops"},
        )
    ).json()["data"]["id"]

    contact = (
        await client.post(
            "/api/v1/crm/contacts",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "first_name": "Lina",
                "last_name": "Kaya",
                "email": "lina@customer.test",
                "phone": "+16505557777",
            },
        )
    ).json()["data"]

    # 2. RAG Knowledge Document + AI Agent (SIMULATION)
    doc = await client.post(
        "/api/v1/rag/documents",
        headers=headers,
        json={
            "workspace_id": ws_id,
            "title": "Refund Policy Guide",
            "content": "Refund policy: Approved refunds are processed within 5 business days after human review.",
            "source_type": "text",
        },
    )
    assert doc.status_code == 201, doc.text

    agent = (
        await client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "name": "WhatsApp Support Agent",
                "slug": "whatsapp-support-agent",
                "description": "Handles inbound customer inquiries with approval gates.",
                "system_prompt": "Draft helpful, concise replies for customer support.",
                "execution_mode": "SIMULATION",
            },
        )
    ).json()["data"]

    # 3. Vault Secrets + WhatsApp Account wired to AI Agent with Approval Gate
    app_sec_id = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=headers,
            json={
                "name": "e2e_wa_app_secret",
                "provider": "whatsapp",
                "secret_value": "e2e_app_secret_987654",
            },
        )
    ).json()["data"]["id"]

    acct = (
        await client.post(
            "/api/v1/whatsapp/accounts",
            headers=headers,
            json={
                "workspace_id": ws_id,
                "name": "Support Hub WA",
                "phone_number_id": "106540352299999",
                "waba_id": "209876549999",
                "display_phone_number": "+15550789999",
                "environment_mode": "SIMULATION",
                "app_secret_id": app_sec_id,
                "default_agent_id": agent["id"],
                "auto_reply_enabled": True,
                "require_approval_for_outbound": True,
            },
        )
    ).json()["data"]
    acct_id = acct["id"]

    # 4. Signed Inbound Meta Webhook -> CRM Lookup -> RAG -> AI Agent -> Pending Approval -> Notification
    inbound_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "209876549999",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "15550789999",
                                "phone_number_id": "106540352299999",
                            },
                            "contacts": [
                                {"profile": {"name": "Lina Kaya"}, "wa_id": "16505557777"}
                            ],
                            "messages": [
                                {
                                    "from": "16505557777",
                                    "id": "wamid.E2E.STAGE7.001",
                                    "timestamp": str(int(time.time())),
                                    "type": "text",
                                    "text": {
                                        "body": "Hello, I need a refund for order #551. Contact lina@private.test"
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw_in = json.dumps(inbound_payload, separators=(",", ":")).encode("utf-8")
    sig_in = compute_meta_hub_signature_256("e2e_app_secret_987654", raw_in)

    wh_resp = await client.post(
        f"/api/v1/whatsapp/webhooks/{acct_id}",
        content=raw_in,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig_in},
    )
    assert wh_resp.status_code == 200, wh_resp.text
    wh_data = wh_resp.json()["data"]
    assert wh_data["processed_messages"] == 1
    assert wh_data["triggered_ai_runs"] == 1
    assert wh_data["pending_approvals"] == 1

    # Verify CRM Contact matched & CRM Activity logged
    convs = (await client.get("/api/v1/whatsapp/conversations", headers=headers)).json()["data"]["items"]
    assert len(convs) == 1
    assert convs[0]["crm_contact_id"] == contact["id"]
    assert convs[0]["window_active"] is True

    crm_acts = (
        await client.get(
            f"/api/v1/crm/activities?entity_type=contact&entity_id={contact['id']}", headers=headers
        )
    ).json()["data"]
    assert len(crm_acts) >= 1
    assert "lina@private.test" not in crm_acts[0]["body"]

    # Verify Module 20 Notification emitted for WHATSAPP_APPROVAL
    notifs = (await client.get("/api/v1/notifications", headers=headers)).json()["data"]["items"]
    assert any(n["category"] == "WHATSAPP_APPROVAL" for n in notifs)

    # 5. Human Approves Outbound AI Draft -> Dispatched as SENT
    pending_msgs = (
        await client.get("/api/v1/whatsapp/messages?status_filter=PENDING_APPROVAL", headers=headers)
    ).json()["data"]["items"]
    assert len(pending_msgs) == 1
    out_msg_id = pending_msgs[0]["id"]

    approved = await client.post(
        f"/api/v1/whatsapp/messages/{out_msg_id}/approve", headers=headers
    )
    assert approved.status_code == 200, approved.text
    out_wamid = approved.json()["data"]["external_message_id"]
    assert approved.json()["data"]["status"] == "SENT"
    assert out_wamid is not None

    # 6. Meta Status Callback Progression: delivered -> read (and non-regression on stale delivered)
    for st_name, st_ts in (("delivered", "1749416385"), ("read", "1749416390"), ("delivered", "1749416395")):
        st_raw = json.dumps(
            {
                "object": "whatsapp_business_account",
                "entry": [
                    {
                        "id": "209876549999",
                        "changes": [
                            {
                                "field": "messages",
                                "value": {
                                    "messaging_product": "whatsapp",
                                    "statuses": [
                                        {
                                            "id": out_wamid,
                                            "status": st_name,
                                            "timestamp": st_ts,
                                            "recipient_id": "16505557777",
                                        }
                                    ],
                                },
                            }
                        ],
                    }
                ],
            },
            separators=(",", ":"),
        ).encode("utf-8")
        st_sig = compute_meta_hub_signature_256("e2e_app_secret_987654", st_raw)
        st_res = await client.post(
            f"/api/v1/whatsapp/webhooks/{acct_id}",
            content=st_raw,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": st_sig},
        )
        assert st_res.status_code == 200

    final_msgs = (await client.get("/api/v1/whatsapp/messages", headers=headers)).json()["data"]["items"]
    out_final = next(m for m in final_msgs if m["id"] == out_msg_id)
    assert out_final["status"] == "READ"

    # 7. Verify Capability Catalog surfaces Stage 7 + Planned AI Reliability Lab honestly
    caps = (await client.get("/api/v1/capabilities", headers=headers)).json()["data"]
    cap_keys = {c["key"]: c for c in caps}
    assert cap_keys["whatsapp-business-assistant"]["active_mode"] == "SIMULATION"
    assert cap_keys["voice-ai-telephony-ops"]["active_mode"] == "SIMULATION"
    assert cap_keys["omnichannel-notification-center"]["status"] == "ACTIVE"
    assert cap_keys["nexora-ai-reliability-lab"]["availability_state"] in {"PLANNED", "SIMULATION"}

    # 8. Verify Audit Hash Chain integrity & zero leaked secrets
    chain = (await client.get("/api/v1/audit/verify-chain", headers=headers)).json()["data"]
    assert chain["valid"] is True
    assert chain["checked_count"] >= 8
    logs = (await client.get("/api/v1/audit/logs?page_size=50", headers=headers)).json()["data"]
    assert "e2e_app_secret_987654" not in json.dumps(logs)
    assert "lina@private.test" not in json.dumps(logs)
