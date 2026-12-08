"""Stage 6 23-Step End-to-End Acceptance Test (Section 15) with zero external/paid API calls."""

from __future__ import annotations

import json
import time

import httpx
import pytest
from google import genai
from httpx import AsyncClient

from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.modules.integrations.schemas import APIConnectorExecuteRequest
from app.modules.integrations.service import (
    IntegrationHubService,
    compute_webhook_hmac_signature,
)
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage6_23_step_e2e_acceptance_zero_external_calls(
    client: AsyncClient, test_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Step 23 guard: guarantee ZERO paid/external LLM calls occur
    def _forbid_genai(*_args, **_kwargs):
        raise AssertionError("External paid API MUST NOT be invoked in Stage 6 tests!")

    monkeypatch.setattr(genai, "Client", _forbid_genai)

    # Step 1 & 2: Authenticate Org A admin (+ Org B for cross-tenant isolation) & create workspace
    org_a = await register_org_admin(client, email="s6-e2e-a@nexora.test", organization_name="Nexora Auto A")
    org_b = await register_org_admin(client, email="s6-e2e-b@nexora.test", organization_name="Nexora Auto B")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    ws_a = (
        await client.post(
            "/api/v1/workspaces",
            headers=h_a,
            json={"name": "Automation HQ", "slug": "automation-hq"},
        )
    ).json()["data"]

    # Seed a CRM company in ws_a so workflow lookup finds real business data
    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=h_a,
            json={"name": "Nordic Logistics", "workspace_id": ws_a["id"], "industry": "Logistics"},
        )
    ).status_code == 201

    # Steps 3–7: Create workflow with MANUAL trigger, CRM lookup, conditional branch, and internal task creation
    wf = (
        await client.post(
            "/api/v1/workflows",
            headers=h_a,
            json={
                "name": "Account Onboarding Followup",
                "slug": "account-onboarding-followup",
                "workspace_id": ws_a["id"],
                "environment_mode": "SIMULATION",
                "trigger_config": {"trigger_type": "MANUAL"},
                "steps": [
                    {
                        "step_id": "lookup_crm",
                        "action_type": "crm_lookup_companies",
                        "config": {"search": "Nordic", "limit": 5},
                    },
                    {
                        "step_id": "branch_found",
                        "action_type": "condition_branch",
                        "config": {
                            "condition": {"op": "gt", "field": "steps.lookup_crm.count", "value": 0}
                        },
                        "on_true_step_id": "create_task",
                        "on_false_step_id": "notify_none",
                    },
                    {
                        "step_id": "create_task",
                        "action_type": "ops_create_task",
                        "config": {"title": "Onboard Nordic Logistics", "priority": "HIGH"},
                    },
                    {
                        "step_id": "notify_none",
                        "action_type": "emit_notification_event",
                        "config": {"message": "No accounts found"},
                    },
                ],
            },
        )
    ).json()["data"]

    # Step 8: Validate & publish workflow
    val = (await client.get(f"/api/v1/workflows/{wf['id']}/versions/1/validate", headers=h_a)).json()["data"]
    assert val["valid"] is True
    pub = await client.post(f"/api/v1/workflows/{wf['id']}/versions/1/publish", headers=h_a)
    assert pub.status_code == 200

    # Steps 9–11: Execute in SIMULATION, verify every step result & execution history
    run = (
        await client.post(
            f"/api/v1/workflows/{wf['id']}/execute",
            headers=h_a,
            json={"workspace_id": ws_a["id"], "input_payload": {"initiator": "e2e"}},
        )
    ).json()["data"]
    assert run["status"] == "SUCCEEDED"
    assert [s["step_id"] for s in run["steps"]] == ["lookup_crm", "branch_found", "create_task"]
    assert all(s["status"] == "SUCCEEDED" for s in run["steps"])

    runs_hist = (await client.get(f"/api/v1/workflows/runs?workflow_id={wf['id']}", headers=h_a)).json()["data"]
    assert any(r["id"] == run["id"] for r in runs_hist)

    # Steps 12–16: Register inbound webhook, send signed event, replay duplicate, send invalid sig
    raw_wh_secret = "whsec-stage6-e2e-signing-secret"
    sec = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=h_a,
            json={"name": "E2E_WH_SECRET", "provider": "webhook", "secret_value": raw_wh_secret},
        )
    ).json()["data"]
    wh = (
        await client.post(
            "/api/v1/integrations/webhooks",
            headers=h_a,
            json={
                "direction": "INBOUND",
                "name": "E2E Signed Inbound",
                "slug": "e2e-signed-in",
                "workspace_id": ws_a["id"],
                "vault_secret_id": sec["id"],
                "allowed_events": ["account.updated"],
                "target_workflow_id": wf["id"],
            },
        )
    ).json()["data"]

    evt_body = json.dumps({"account": "Nordic Logistics"}).encode("utf-8")
    ts = int(time.time())
    sig = compute_webhook_hmac_signature(raw_wh_secret, ts, evt_body)
    wh_headers = {
        "Content-Type": "application/json",
        "X-Nexora-Event": "account.updated",
        "X-Nexora-Timestamp": str(ts),
        "X-Nexora-Signature": sig,
        "Idempotency-Key": "e2e-idem-001",
    }
    recv1 = await client.post(wh["inbound_path"], content=evt_body, headers=wh_headers)
    assert recv1.status_code == 202
    assert recv1.json()["data"]["status"] == "RECEIVED"
    assert recv1.json()["data"]["workflow_run_id"] is not None

    # Replay same event -> DUPLICATE without re-running workflow
    recv2 = await client.post(wh["inbound_path"], content=evt_body, headers=wh_headers)
    assert recv2.status_code == 202
    assert recv2.json()["data"]["status"] == "DUPLICATE"

    # Invalid signature -> 401 Rejected
    bad_sig_r = await client.post(
        wh["inbound_path"],
        content=evt_body,
        headers={**wh_headers, "X-Nexora-Signature": "sha256=0000", "Idempotency-Key": "e2e-bad"},
    )
    assert bad_sig_r.status_code == 401

    # Steps 17 & 18: Execute authorized API connector against controlled local mock & reject unsafe URL
    unsafe_conn = await client.post(
        "/api/v1/integrations/connectors",
        headers=h_a,
        json={
            "name": "Unsafe Metadata",
            "slug": "unsafe-meta",
            "base_url": "http://169.254.169.254",
            "environment_mode": "LIVE",
        },
    )
    assert unsafe_conn.status_code in {403, 422}

    test_app.state.settings.connector_allow_trusted_local_http = True
    local_conn = (
        await client.post(
            "/api/v1/integrations/connectors",
            headers=h_a,
            json={
                "name": "Controlled Local API",
                "slug": "controlled-local-api",
                "workspace_id": ws_a["id"],
                "base_url": "http://127.0.0.1:9997",
                "trusted_local_infra": True,
                "environment_mode": "LOCAL",
                "allowed_methods": ["GET"],
                "allowed_endpoint_patterns": ["/health"],
            },
        )
    ).json()["data"]
    ctx_a = AuthContext(
        user_id=org_a["user"]["user_id"],
        email=org_a["user"]["email"],
        full_name=org_a["user"]["full_name"],
        organization_id=org_a["user"]["active_organization"]["id"],
        organization_name=org_a["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="req-e2e-conn",
    )
    async with test_app.state.db_manager.session_factory() as db:
        conn_exec = await IntegrationHubService.execute_connector_request(
            db,
            ctx=ctx_a,
            connector_id=local_conn["id"],
            payload=APIConnectorExecuteRequest(method="GET", endpoint_path="/health"),
            settings=test_app.state.settings,
            vault_cipher=test_app.state.vault_cipher,
            transport_override=httpx.MockTransport(lambda _r: httpx.Response(200, json={"ok": True})),
        )
        assert conn_exec.status_code == 200

    # Step 19: Run n8n, Make, Zapier adapters in SIMULATION without paid accounts
    for pkey in ("n8n", "make", "zapier"):
        p = (
            await client.post(
                "/api/v1/marketplace/providers",
                headers=h_a,
                json={"provider_key": pkey, "name": f"E2E {pkey}", "slug": f"e2e-{pkey}", "environment_mode": "SIMULATION"},
            )
        ).json()["data"]
        await client.post(f"/api/v1/marketplace/providers/{p['id']}/approve", headers=h_a)
        tr = (
            await client.post(
                f"/api/v1/marketplace/providers/{p['id']}/trigger",
                headers=h_a,
                json={"workflow_ref": "e2e-job", "payload": {"step": 19}},
            )
        ).json()["data"]
        assert tr["adapter_status"] == "SIMULATION"
        assert tr["executed_externally"] is False

    # Step 20: Verify MCP & Agent Engine governance still enforced
    mcp_srv = (
        await client.post(
            "/api/v1/mcp/servers",
            headers=h_a,
            json={
                "name": "E2E Unapproved MCP",
                "slug": "e2e-unapproved-mcp",
                "transport_type": "LOCAL_IN_MEMORY_TEST",
                "environment_mode": "LOCAL",
            },
        )
    ).json()["data"]
    assert (await client.post(f"/api/v1/mcp/servers/{mcp_srv['id']}/discover", headers=h_a)).status_code == 403

    # Step 21: Cross-tenant isolation (Org B denied access to Org A workflow & connectors)
    assert (await client.get(f"/api/v1/workflows/{wf['id']}", headers=h_b)).status_code == 404
    assert (await client.post(f"/api/v1/integrations/connectors/{local_conn['id']}/disable", headers=h_b)).status_code == 404

    # Step 22: Verify cryptographic Audit Trail hash-chain integrity
    verify = await client.get("/api/v1/audit/verify-chain", headers=h_a)
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is True
    assert verify.json()["data"]["checked_count"] >= 12
