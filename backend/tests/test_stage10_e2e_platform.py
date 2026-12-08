"""Stage 10 Consolidated 15-Scenario Platform End-to-End Verification Suite (SIMULATION mode)."""

from __future__ import annotations

import json
import time

import pytest
from google import genai
from httpx import AsyncClient

from app.modules.integrations.service import compute_webhook_hmac_signature
from app.modules.whatsapp.adapters import compute_meta_hub_signature_256
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage10_15_scenario_comprehensive_platform_e2e(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise all 15 Stage 10 E2E integration paths deterministically with zero external calls."""
    # Guarantee ZERO external Gemini / paid API calls occur
    def _forbid_external(*_args, **_kwargs):
        raise AssertionError("External genai.Client must never be called in Stage 10 E2E.")

    monkeypatch.setattr(genai, "Client", _forbid_external)

    # ── Scenario 1: Authentication & Role-Based Access Control (RBAC) ──
    admin_a = await register_org_admin(
        client, email="s10-admin@acme.test", organization_name="Stage10 Acme"
    )
    admin_b = await register_org_admin(
        client, email="s10-other@beta.test", organization_name="Stage10 Beta"
    )
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "s10-viewer@acme.test",
                "password": "StrongPassword!123",
                "full_name": "Stage10 Viewer",
                "role": "VIEWER",
            },
        )
    ).status_code == 201
    viewer = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "s10-viewer@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_viewer = _auth_headers(viewer)

    # Second admin to test non-self approval
    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "s10-approver@acme.test",
                "password": "StrongPassword!123",
                "full_name": "Stage10 Approver",
                "role": "TENANT_ADMIN",
            },
        )
    ).status_code == 201
    approver = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "s10-approver@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_approver = _auth_headers(approver)

    assert (await client.get("/api/v1/auth/me", headers=h_viewer)).status_code == 200
    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=h_viewer,
            json={"name": "Viewer Blocked Corp"},
        )
    ).status_code == 403

    # Workspace + CRM + Operations seed
    ws_id = (
        await client.post(
            "/api/v1/workspaces",
            headers=h_a,
            json={"name": "Stage10 Ops", "slug": "stage10-ops"},
        )
    ).json()["data"]["id"]
    company = (
        await client.post(
            "/api/v1/crm/companies",
            headers=h_a,
            json={"workspace_id": ws_id, "name": "Apex Robotics", "industry": "Robotics"},
        )
    ).json()["data"]
    contact = (
        await client.post(
            "/api/v1/crm/contacts",
            headers=h_a,
            json={
                "workspace_id": ws_id,
                "company_id": company["id"],
                "first_name": "Deniz",
                "last_name": "Aydin",
                "email": "deniz@apex.test",
                "phone": "+16505559900",
            },
        )
    ).json()["data"]

    # ── Scenario 2: Cross-Tenant Isolation across Critical API Flows ──
    assert (await client.get("/api/v1/crm/companies", headers=h_b)).json()["data"] == []
    spoof_headers = {
        "Authorization": h_b["Authorization"],
        "X-Organization-ID": admin_a["user"]["active_organization"]["id"],
    }
    assert (await client.get("/api/v1/crm/companies", headers=spoof_headers)).status_code == 403

    # ── Scenario 3: Agent Execution with RAG Context ──
    rag_doc = await client.post(
        "/api/v1/rag/documents",
        headers=h_a,
        json={
            "workspace_id": ws_id,
            "title": "SLA Policy",
            "content": "NEXORA enterprise SLA guarantees response within 4 business hours for critical incidents.",
            "source_type": "text",
        },
    )
    assert rag_doc.status_code == 201, rag_doc.text

    rag_query = await client.post(
        "/api/v1/rag/query",
        headers=h_a,
        json={"query": "What is the enterprise SLA response time?", "workspace_id": ws_id, "top_k": 3},
    )
    assert rag_query.status_code == 200, rag_query.text
    assert len(rag_query.json()["data"]["matches"]) >= 1

    agent = (
        await client.post(
            "/api/v1/agents",
            headers=h_a,
            json={
                "workspace_id": ws_id,
                "name": "Stage10 RAG Agent",
                "role_type": "GENERAL",
                "provider": "simulation",
                "model_name": "nexora-sim-deterministic-v1",
                "system_instructions": "Use retrieved SLA context accurately.",
                "allowed_tools": ["rag_search_knowledge"],
            },
        )
    ).json()["data"]
    agent_run = await client.post(
        f"/api/v1/agents/{agent['id']}/run",
        headers=h_a,
        json={"input_text": "Summarize the enterprise SLA policy.", "workspace_id": ws_id},
    )
    assert agent_run.status_code == 201, agent_run.text
    assert agent_run.json()["data"]["status"] == "COMPLETED"

    # ── Scenario 4: MCP Tool Execution with Permission Enforcement ──
    srv = (
        await client.post(
            "/api/v1/mcp/servers",
            headers=h_a,
            json={
                "name": "Stage10 Local MCP",
                "slug": "s10-local-mcp",
                "workspace_id": ws_id,
                "transport_type": "LOCAL_IN_MEMORY_TEST",
                "environment_mode": "LOCAL",
                "connection_config": {"test_profile": "standard_governance_fixture"},
            },
        )
    ).json()["data"]
    assert (await client.post(f"/api/v1/mcp/servers/{srv['id']}/submit-review", headers=h_a)).status_code == 200
    assert (
        await client.post(
            f"/api/v1/mcp/servers/{srv['id']}/approve",
            headers=h_a,
            json={"trust_classification": "LOCAL_TEST", "reason": "Stage 10 E2E approval"},
        )
    ).status_code == 200
    disc = (await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_a)).json()["data"]
    tools = {t["raw_tool_name"]: t for t in disc["tools"]}
    ro_tool = tools["search_customer_notes"]
    assert (
        await client.patch(
            f"/api/v1/mcp/tools/{ro_tool['id']}/policy",
            headers=h_a,
            json={"is_enabled": True, "approve_current_schema": True},
        )
    ).status_code == 200
    # VIEWER lacks mcp:tools:execute -> 403; ADMIN succeeds -> 200
    assert (
        await client.post(
            f"/api/v1/mcp/tools/{ro_tool['id']}/execute",
            headers=h_viewer,
            json={"arguments": {"query": "Apex"}, "workspace_id": ws_id},
        )
    ).status_code == 403
    mcp_ok = await client.post(
        f"/api/v1/mcp/tools/{ro_tool['id']}/execute",
        headers=h_a,
        json={"arguments": {"query": "Apex"}, "workspace_id": ws_id},
    )
    assert mcp_ok.status_code == 201, mcp_ok.text
    assert mcp_ok.json()["data"]["status"] == "COMPLETED"

    # ── Scenario 5: Workflow Execution with Approval Requirement ──
    wf_resp = await client.post(
        "/api/v1/workflows",
        headers=h_a,
        json={
            "name": "Stage10 Approval Workflow",
            "slug": "s10-approval-workflow",
            "workspace_id": ws_id,
            "environment_mode": "SIMULATION",
            "trigger_config": {"trigger_type": "MANUAL"},
            "steps": [
                {
                    "step_id": "notify_approval",
                    "action_type": "emit_notification_event",
                    "requires_approval": True,
                    "config": {"message": "Onboarding approved and dispatched"},
                },
            ],
        },
    )
    assert wf_resp.status_code == 201, wf_resp.text
    wf = wf_resp.json()["data"]
    assert (await client.post(f"/api/v1/workflows/{wf['id']}/versions/1/publish", headers=h_a)).status_code == 200
    wf_run = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=h_a,
        json={"workspace_id": ws_id, "input_payload": {"company": "Apex Robotics"}},
    )
    assert wf_run.status_code == 201, wf_run.text
    assert wf_run.json()["data"]["status"] in ("PENDING_APPROVAL", "WAITING_APPROVAL")

    # ── Scenario 6: Webhook Signature Validation, Replay Protection & Idempotency ──
    wh_sec = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=h_a,
            json={"name": "s10_wh_hmac", "provider": "webhook", "secret_value": "s10_hmac_secret_abc"},
        )
    ).json()["data"]["id"]
    wh = (
        await client.post(
            "/api/v1/integrations/webhooks",
            headers=h_a,
            json={
                "workspace_id": ws_id,
                "direction": "INBOUND",
                "name": "Stage10 Inbound Hook",
                "slug": "s10-inbound-hook",
                "vault_secret_id": wh_sec,
                "allowed_events": ["crm.updated"],
                "environment_mode": "SIMULATION",
            },
        )
    ).json()["data"]
    wh_body = json.dumps({"event": "crm.updated", "company": "Apex"}).encode("utf-8")
    now_ts = int(time.time())
    good_sig = compute_webhook_hmac_signature("s10_hmac_secret_abc", now_ts, wh_body)
    wh_hdrs = {
        "Content-Type": "application/json",
        "X-Nexora-Event": "crm.updated",
        "X-Nexora-Timestamp": str(now_ts),
        "X-Nexora-Signature": good_sig,
        "Idempotency-Key": "s10-wh-idem-1",
    }
    # Invalid signature rejected (401)
    bad_wh = await client.post(
        wh["inbound_path"],
        content=wh_body,
        headers={**wh_hdrs, "X-Nexora-Signature": "sha256=deadbeef", "Idempotency-Key": "s10-wh-bad"},
    )
    assert bad_wh.status_code == 401
    # Valid signed delivery succeeds; replay with same idempotency key deduplicated as DUPLICATE
    ok_wh1 = await client.post(wh["inbound_path"], content=wh_body, headers=wh_hdrs)
    assert ok_wh1.status_code == 202, ok_wh1.text
    assert ok_wh1.json()["data"]["status"] == "RECEIVED"
    ok_wh2 = await client.post(wh["inbound_path"], content=wh_body, headers=wh_hdrs)
    assert ok_wh2.status_code == 202, ok_wh2.text
    assert ok_wh2.json()["data"]["status"] == "DUPLICATE"

    # ── Scenario 7: WhatsApp Simulation & Consent Enforcement ──
    wa_sec = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=h_a,
            json={"name": "s10_wa_secret", "provider": "whatsapp", "secret_value": "s10_wa_secret_xyz"},
        )
    ).json()["data"]["id"]
    wa_acct = (
        await client.post(
            "/api/v1/whatsapp/accounts",
            headers=h_a,
            json={
                "workspace_id": ws_id,
                "name": "Stage10 WA",
                "phone_number_id": "109900112233",
                "waba_id": "209900112233",
                "display_phone_number": "+15550001010",
                "environment_mode": "SIMULATION",
                "app_secret_id": wa_sec,
                "require_approval_for_outbound": True,
            },
        )
    ).json()["data"]
    wa_payload = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "209900112233",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": "109900112233"},
                                "contacts": [{"profile": {"name": "Deniz"}, "wa_id": "16505559900"}],
                                "messages": [
                                    {
                                        "from": "16505559900",
                                        "id": "wamid.s10.optout.1",
                                        "timestamp": str(int(time.time())),
                                        "type": "text",
                                        "text": {"body": "STOP"},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
    ).encode("utf-8")
    wa_sig = compute_meta_hub_signature_256("s10_wa_secret_xyz", wa_payload)
    wa_in = await client.post(
        f"/api/v1/whatsapp/webhooks/{wa_acct['id']}",
        content=wa_payload,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": wa_sig},
    )
    assert wa_in.status_code == 200, wa_in.text
    convs = (await client.get("/api/v1/whatsapp/conversations", headers=h_a)).json()["data"]["items"]
    assert len(convs) >= 1
    # Outbound message blocked because customer sent STOP (opted out) -> 403
    wa_blocked = await client.post(
        "/api/v1/whatsapp/messages/send",
        headers=h_a,
        json={
            "account_id": wa_acct["id"],
            "recipient_phone": "+16505559900",
            "body_text": "Promo follow-up",
        },
    )
    assert wa_blocked.status_code == 403

    # ── Scenario 8: Voice Simulation & Approval-Controlled CRM Activity ──
    voice_sess = (
        await client.post(
            "/api/v1/voice/sessions",
            headers=h_a,
            json={
                "workspace_id": ws_id,
                "caller_phone": "+16505559900",
                "consent_recorded": True,
                "channel_mode": "SIMULATION",
            },
        )
    ).json()["data"]
    tr = await client.post(
        f"/api/v1/voice/sessions/{voice_sess['id']}/turn",
        headers=h_a,
        json={"speaker": "CALLER", "transcript_text": "My email is deniz@apex.test, please check SLA."},
    )
    assert tr.status_code == 200, tr.text
    assert tr.json()["data"]["pii_redacted"] is True
    assert all("deniz@apex.test" not in seg["raw_text_redacted"] for seg in tr.json()["data"]["segments"])
    # VIEWER lacks voice:manage -> 403; ADMIN approves CRM activity -> 200
    assert (
        await client.post(
            f"/api/v1/voice/sessions/{voice_sess['id']}/approve-crm-activity",
            headers=h_viewer,
            json={"crm_contact_id": contact["id"]},
        )
    ).status_code == 403
    crm_logged = await client.post(
        f"/api/v1/voice/sessions/{voice_sess['id']}/approve-crm-activity",
        headers=h_a,
        json={"crm_contact_id": contact["id"]},
    )
    assert crm_logged.status_code == 200, crm_logged.text
    assert crm_logged.json()["data"]["crm_activity_approved"] is True

    # ── Scenario 9: Notification Creation & Retry Behavior ──
    notif = await client.post(
        "/api/v1/notifications/dispatch",
        headers=h_a,
        json={
            "recipient_user_id": admin_a["user"]["user_id"],
            "category": "SYSTEM",
            "severity": "INFO",
            "title": "Stage10 Operational Check",
            "body": "Notification pipeline active.",
            "channels": ["IN_APP", "EMAIL"],
        },
    )
    assert notif.status_code == 201, notif.text
    assert len(notif.json()["data"]["deliveries"]) == 2

    # ── Scenario 10: Unified Approval Lifecycle (Self-Approval Block, Approve, Replay 409, Expiry Sweep) ──
    appr = (
        await client.post(
            "/api/v1/approvals",
            headers=h_a,
            json={
                "source_module": "manual_high_risk",
                "source_entity_type": "deployment_gate",
                "source_entity_id": "rel-s10-1",
                "action_type": "promote_release",
                "title": "Approve Stage 10 Gate",
                "risk_level": "HIGH",
                "payload": {"release": "0.10.0"},
                "prevent_self_approval": True,
                "ttl_minutes": 30,
            },
        )
    ).json()["data"]
    # Self-approval blocked -> 403
    assert (
        await client.post(
            f"/api/v1/approvals/{appr['id']}/decide",
            headers=h_a,
            json={"decision": "APPROVE", "reason": "Self approve attempt"},
        )
    ).status_code == 403
    # Second admin approves -> 200; replay decision -> 409
    decided = await client.post(
        f"/api/v1/approvals/{appr['id']}/decide",
        headers=h_approver,
        json={"decision": "APPROVE", "reason": "Verified by second admin"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["data"]["status"] in ("APPROVED", "CONSUMED")
    assert (
        await client.post(
            f"/api/v1/approvals/{appr['id']}/decide",
            headers=h_approver,
            json={"decision": "APPROVE", "reason": "Replay attempt"},
        )
    ).status_code == 409
    assert (await client.post("/api/v1/approvals/sweep-expired", headers=h_a)).status_code == 200

    # ── Scenario 11: Security Testing Center Execution & Honest NOT_TESTED ──
    sec_run = await client.post(
        "/api/v1/security-testing/runs",
        headers=h_a,
        json={
            "suite_name": "Stage10 Focused Security Gate",
            "categories": [
                "rbac_permission_matrix",
                "ssrf_validation",
                "pii_and_secret_redaction",
            ],
        },
    )
    assert sec_run.status_code == 201, sec_run.text
    sr_data = sec_run.json()["data"]
    assert sr_data["failed_count"] == 0
    assert sr_data["passed_count"] >= 3
    assert sr_data["not_tested_count"] >= 7

    # ── Scenario 12: Reliability Retry, Circuit Breaker & DLQ Lifecycle ──
    rel_fail = (
        await client.post(
            "/api/v1/reliability/simulate-policy",
            headers=h_a,
            json={
                "dependency_key": "s10_erp_sync",
                "operation_name": "push_invoice",
                "scenario": "ALWAYS_FAIL",
                "is_idempotent": True,
                "max_attempts": 2,
                "failure_threshold": 2,
            },
        )
    ).json()["data"]
    assert rel_fail["circuit_state"] == "OPEN"
    assert rel_fail["dlq_job_id"] is not None
    assert (
        await client.post("/api/v1/reliability/circuit-breakers/s10_erp_sync/reset", headers=h_a)
    ).json()["data"]["state"] == "CLOSED"
    assert (
        await client.post(
            f"/api/v1/reliability/dlq/{rel_fail['dlq_job_id']}/retry",
            headers=h_a,
            json={"simulate_recovery": True},
        )
    ).json()["data"]["status"] == "RESOLVED"

    # ── Scenario 13: Observability Metric Collection & Cost Provenance ──
    assert (
        await client.post(
            "/api/v1/observability/pricing",
            headers=h_a,
            json={
                "provider_key": "simulation",
                "model_name": "nexora-sim-deterministic-v1",
                "pricing_version": "s10-v1",
                "input_cost_per_1k_usd": 0.001,
                "output_cost_per_1k_usd": 0.002,
            },
        )
    ).status_code == 201
    obs = (await client.get("/api/v1/observability/summary?window_hours=24", headers=h_a)).json()["data"]
    assert obs["api"]["total_requests"] >= 5
    assert obs["api"]["latency"]["p95_ms"] is not None
    assert obs["ai_agents"]["tokens"]["total_tokens"] > 0
    assert obs["ai_agents"]["estimated_cost"]["status"] == "ESTIMATED"

    # ── Scenario 14: RL-1, RL-2 & RL-3 Evaluation + Aggregated Release Gate ──
    # Before running all 4 built-in suites, release gate honestly reports INCOMPLETE_NOT_TESTED
    gate_before = (await client.get("/api/v1/reliability-lab/release-gate", headers=h_a)).json()["data"]
    assert gate_before["decision"] == "INCOMPLETE_NOT_TESTED"
    assert gate_before["not_tested_suites"] == 4

    run_ids: dict[str, str] = {}
    for slug in (
        "rl1-security-and-safety",
        "rl1-groundedness-and-reliability",
        "rl2-performance-cost-chaos",
        "rl3-e2e-security-and-release-gate",
    ):
        r = await client.post(
            "/api/v1/reliability-lab/runs",
            headers=h_a,
            json={"suite_slug": slug, "target_ref": "nexora-s10-rc1"},
        )
        assert r.status_code == 201, f"{slug}: {r.text}"
        rd = r.json()["data"]
        assert rd["release_gate_passed"] is True
        run_ids[slug] = rd["id"]

    gate_after = (await client.get("/api/v1/reliability-lab/release-gate", headers=h_a)).json()["data"]
    assert gate_after["decision"] == "PROMOTE"
    assert gate_after["executed_suites"] == 4
    assert gate_after["not_tested_suites"] == 0
    assert all(s["report_sha256"] and len(s["report_sha256"]) == 64 for s in gate_after["suites"])

    # ── Scenario 15: Dashboard & Business Report Data Consistency ──
    dash = (await client.get("/api/v1/dashboard/summary", headers=h_a)).json()["data"]
    assert dash["crm"]["total_companies"] == 1
    assert dash["crm"]["total_contacts"] == 1
    assert dash["reliability_and_ai"]["ai_total_tokens"] == obs["ai_agents"]["tokens"]["total_tokens"]
    assert dash["reliability_and_ai"]["estimated_ai_cost_usd"] == obs["ai_agents"]["estimated_cost"]["estimated_cost_usd"]

    rep_json = (await client.get("/api/v1/reports/reliability-and-ai", headers=h_a)).json()["data"]
    assert rep_json["report_key"] == "reliability-and-ai"
    rep_csv = await client.get("/api/v1/reports/reliability-and-ai/export", headers=h_a)
    assert rep_csv.status_code == 200
    assert "ai_total_tokens" in rep_csv.text
