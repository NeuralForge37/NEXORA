"""Comprehensive tests for Module 11 (WhatsApp Business Hub) in SIMULATION mode."""

from __future__ import annotations

import asyncio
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


def _build_meta_payload(
    *,
    waba_id: str,
    phone_number_id: str,
    from_phone: str,
    wamid: str,
    body_text: str,
    ts: int | None = None,
) -> bytes:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": waba_id,
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "15550783881",
                                "phone_number_id": phone_number_id,
                            },
                            "contacts": [{"profile": {"name": "Jane Doe"}, "wa_id": from_phone}],
                            "messages": [
                                {
                                    "from": from_phone,
                                    "id": wamid,
                                    "timestamp": str(ts if ts is not None else int(time.time())),
                                    "type": "text",
                                    "text": {"body": body_text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_whatsapp_webhook_hmac_challenge_replay_and_concurrent_idempotency(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="wa-sec@acme.test", organization_name="WA Sec Org")
    org_b = await register_org_admin(client, email="wa-other@beta.test", organization_name="WA Other Org")
    h_a = _auth_headers(admin)
    h_b = _auth_headers(org_b)

    # Store app_secret & verify_token in Secrets Vault (never hardcoded in account response)
    sec_app = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=h_a,
            json={
                "name": "meta_app_secret",
                "provider": "whatsapp",
                "secret_value": "super_meta_app_secret_val_123",
            },
        )
    ).json()["data"]["id"]
    sec_verify = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=h_a,
            json={
                "name": "meta_verify_token",
                "provider": "whatsapp",
                "secret_value": "my_meta_verify_token_999",
            },
        )
    ).json()["data"]["id"]

    # SANDBOX without access_token_secret_id rejected (422)
    bad_sbx = await client.post(
        "/api/v1/whatsapp/accounts",
        headers=h_a,
        json={
            "name": "Invalid Sandbox",
            "phone_number_id": "9990001",
            "waba_id": "8880001",
            "display_phone_number": "+15550001111",
            "environment_mode": "SANDBOX",
        },
    )
    assert bad_sbx.status_code == 422

    # Create SIMULATION account with Vault secrets
    acct_resp = await client.post(
        "/api/v1/whatsapp/accounts",
        headers=h_a,
        json={
            "name": "Primary WhatsApp Sim",
            "phone_number_id": "106540352242922",
            "waba_id": "209876543210",
            "display_phone_number": "+15550783881",
            "environment_mode": "SIMULATION",
            "app_secret_id": sec_app,
            "verify_token_secret_id": sec_verify,
            "require_approval_for_outbound": False,
        },
    )
    assert acct_resp.status_code == 201, acct_resp.text
    acct_data = acct_resp.json()["data"]
    acct_id = acct_data["id"]
    assert "super_meta_app_secret_val_123" not in json.dumps(acct_data)
    assert "my_meta_verify_token_999" not in json.dumps(acct_data)

    # 1. Meta GET webhook challenge verification
    bad_verify = await client.get(
        f"/api/v1/whatsapp/webhooks/{acct_id}",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "CHALLENGE_XYZ",
        },
    )
    assert bad_verify.status_code == 403

    ok_verify = await client.get(
        f"/api/v1/whatsapp/webhooks/{acct_id}",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "my_meta_verify_token_999",
            "hub.challenge": "CHALLENGE_XYZ",
        },
    )
    assert ok_verify.status_code == 200
    assert ok_verify.text == "CHALLENGE_XYZ"

    # 2. Invalid X-Hub-Signature-256 rejected (401)
    raw_body = _build_meta_payload(
        waba_id="209876543210",
        phone_number_id="106540352242922",
        from_phone="16505551234",
        wamid="wamid.CONCURRENT.001",
        body_text="Hello! Reach me at jane@private.test",
    )
    bad_sig = await client.post(
        f"/api/v1/whatsapp/webhooks/{acct_id}",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=deadbeef"},
    )
    assert bad_sig.status_code == 401

    # 3. Stale replay timestamp rejected (401)
    stale_body = _build_meta_payload(
        waba_id="209876543210",
        phone_number_id="106540352242922",
        from_phone="16505551234",
        wamid="wamid.STALE.001",
        body_text="Old replay",
        ts=int(time.time()) - 900,
    )
    stale_sig = compute_meta_hub_signature_256("super_meta_app_secret_val_123", stale_body)
    stale_resp = await client.post(
        f"/api/v1/whatsapp/webhooks/{acct_id}",
        content=stale_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": stale_sig},
    )
    assert stale_resp.status_code == 401

    # 4. Concurrent duplicate POST with same wamid processes EXACTLY ONCE (Stage 6 IdempotencyService!)
    valid_sig = compute_meta_hub_signature_256("super_meta_app_secret_val_123", raw_body)
    r1, r2 = await asyncio.gather(
        client.post(
            f"/api/v1/whatsapp/webhooks/{acct_id}",
            content=raw_body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": valid_sig},
        ),
        client.post(
            f"/api/v1/whatsapp/webhooks/{acct_id}",
            content=raw_body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": valid_sig},
        ),
    )
    assert r1.status_code == 200 and r2.status_code == 200
    d1, d2 = r1.json()["data"], r2.json()["data"]
    assert d1["processed_messages"] + d2["processed_messages"] == 1
    assert d1["duplicate_messages"] + d2["duplicate_messages"] == 1

    # Verify PII redacted in persisted inbound message and tenant isolation enforced
    msgs_a = (await client.get("/api/v1/whatsapp/messages", headers=h_a)).json()["data"]["items"]
    assert len(msgs_a) == 1
    assert "[REDACTED_EMAIL]" in msgs_a[0]["body_text"]
    assert "jane@private.test" not in msgs_a[0]["body_text"]

    msgs_b = (await client.get("/api/v1/whatsapp/messages", headers=h_b)).json()["data"]["items"]
    assert len(msgs_b) == 0


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_whatsapp_24h_window_templates_consent_optout_and_retry(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="wa-policy@acme.test", organization_name="WA Policy Org")
    headers = _auth_headers(admin)

    acct_id = (
        await client.post(
            "/api/v1/whatsapp/accounts",
            headers=headers,
            json={
                "name": "Policy Sim Account",
                "phone_number_id": "106540352242999",
                "waba_id": "209876543299",
                "display_phone_number": "+15550783899",
                "environment_mode": "SIMULATION",
                "require_approval_for_outbound": False,
            },
        )
    ).json()["data"]["id"]

    # 1. Free-form text OUTSIDE 24-hour window MUST be blocked (422)
    outside_window = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "text",
            "body_text": "Unsolicited free-form text",
        },
    )
    assert outside_window.status_code == 422
    assert "24-hour" in outside_window.text

    # 2. Register APPROVED UTILITY template & PENDING template + MARKETING template
    tpl_util = await client.post(
        "/api/v1/whatsapp/templates",
        headers=headers,
        json={
            "account_id": acct_id,
            "name": "order_shipped",
            "language_code": "en_US",
            "category": "UTILITY",
            "body_template": "Hi {{1}}, your order {{2}} has shipped.",
            "approval_status": "APPROVED",
        },
    )
    assert tpl_util.status_code == 201, tpl_util.text
    assert tpl_util.json()["data"]["placeholder_count"] == 2

    tpl_mkt = await client.post(
        "/api/v1/whatsapp/templates",
        headers=headers,
        json={
            "account_id": acct_id,
            "name": "promo_offer",
            "language_code": "en_US",
            "category": "MARKETING",
            "body_template": "Special promo for {{1}}!",
            "approval_status": "APPROVED",
        },
    )
    assert tpl_mkt.status_code == 201

    # Missing parameter rejected (422)
    bad_params = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "template",
            "template_name": "order_shipped",
            "template_parameters": ["OnlyOne"],
        },
    )
    assert bad_params.status_code == 422

    # Marketing template without marketing_opt_in rejected (403)
    no_mkt_consent = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "template",
            "template_name": "promo_offer",
            "template_parameters": ["Ada"],
        },
    )
    assert no_mkt_consent.status_code == 403

    # Approved UTILITY template succeeds outside 24h window!
    ok_tpl = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "template",
            "template_name": "order_shipped",
            "template_parameters": ["Ada", "#9001"],
        },
    )
    assert ok_tpl.status_code == 201, ok_tpl.text
    assert ok_tpl.json()["data"]["status"] == "SENT"

    # 3. Inbound message opens 24h window -> [SIM_FAIL] triggers FAILED -> retry recovers to SENT
    sim_in = await client.post(
        "/api/v1/whatsapp/simulate/inbound",
        headers=headers,
        json={
            "account_id": acct_id,
            "sender_phone": "+16505558888",
            "sender_name": "Ada",
            "message_text": "Thanks, when will it arrive?",
        },
    )
    assert sim_in.status_code == 201

    fail_out = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "text",
            "body_text": "Arriving tomorrow [SIM_FAIL]",
        },
    )
    assert fail_out.status_code == 201
    fail_msg = fail_out.json()["data"]
    assert fail_msg["status"] == "FAILED"

    retried = await client.post(
        f"/api/v1/whatsapp/messages/{fail_msg['id']}/retry", headers=headers
    )
    assert retried.status_code == 200
    assert retried.json()["data"]["status"] == "SENT"
    assert retried.json()["data"]["retry_count"] == 1

    # 4. Inbound STOP opts customer out -> outbound blocked with 403
    stop_in = await client.post(
        "/api/v1/whatsapp/simulate/inbound",
        headers=headers,
        json={
            "account_id": acct_id,
            "sender_phone": "+16505558888",
            "sender_name": "Ada",
            "message_text": "STOP",
        },
    )
    assert stop_in.status_code == 201

    blocked_after_stop = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=headers,
        json={
            "account_id": acct_id,
            "recipient_phone": "+16505558888",
            "message_type": "text",
            "body_text": "Are you still there?",
        },
    )
    assert blocked_after_stop.status_code == 403
