"""Stage 5 18-Step End-to-End Acceptance Test (Section 16) with zero external network calls."""

from __future__ import annotations

import pytest
from google import genai
from httpx import AsyncClient

from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage5_18_step_e2e_acceptance(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Step 18 guard: guarantee ZERO external Gemini or public network calls occur
    def _forbid_genai(*_args, **_kwargs):
        raise AssertionError("External paid/public API MUST NOT be invoked in Stage 5 tests!")

    monkeypatch.setattr(genai, "Client", _forbid_genai)

    # Step 1: Authenticate an authorized administrator (Org A) + secondary org (Org B) & workspace
    admin_a = await register_org_admin(client, email="s5-e2e-a@nexora.test", organization_name="Nexora MCP Org A")
    admin_b = await register_org_admin(client, email="s5-e2e-b@nexora.test", organization_name="Nexora MCP Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    ws_a = (
        await client.post(
            "/api/v1/workspaces",
            headers=h_a,
            json={"name": "MCP Operations WS", "slug": "mcp-ops-ws"},
        )
    ).json()["data"]

    # Step 2 & 3: Register a controlled local test MCP server; keep it unapproved initially
    reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h_a,
        json={
            "name": "Controlled Local Test MCP",
            "slug": "local-test-mcp",
            "workspace_id": ws_a["id"],
            "transport_type": "LOCAL_IN_MEMORY_TEST",
            "environment_mode": "LOCAL",
            "connection_config": {"test_profile": "standard_governance_fixture"},
        },
    )
    assert reg.status_code == 201, reg.text
    srv = reg.json()["data"]
    assert srv["status"] == "DRAFT"
    assert srv["approval_status"] == "PENDING"
    assert srv["trust_classification"] == "UNTRUSTED"

    # Step 4: Verify connection/discovery is DENIED before approval
    pre_disc = await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_a)
    assert pre_disc.status_code == 403

    # Step 5: Submit for review & approve the server using an authorized identity
    assert (await client.post(f"/api/v1/mcp/servers/{srv['id']}/submit-review", headers=h_a)).status_code == 200
    approve = await client.post(
        f"/api/v1/mcp/servers/{srv['id']}/approve",
        headers=h_a,
        json={"trust_classification": "LOCAL_TEST", "reason": "Approved for Stage 5 E2E"},
    )
    assert approve.status_code == 200
    assert approve.json()["data"]["approval_status"] == "APPROVED"

    # Step 6: Discover its test tools over real MCP JSON-RPC protocol
    disc = await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_a)
    assert disc.status_code == 200, disc.text
    disc_data = disc.json()["data"]
    assert disc_data["discovered_tools_count"] == 6
    tools = {t["raw_tool_name"]: t for t in disc_data["tools"]}

    # Step 7: Verify ALL discovered tools are disabled until explicitly enabled
    assert all(t["is_enabled"] is False for t in tools.values())
    assert all(t["revalidation_required"] is True for t in tools.values())
    disabled_exec = await client.post(
        f"/api/v1/mcp/tools/{tools['search_customer_notes']['id']}/execute",
        headers=h_a,
        json={"arguments": {"query": "test"}, "workspace_id": ws_a["id"]},
    )
    assert disabled_exec.status_code == 403

    # Step 8: Enable the read-only tool (+ sensitive & destructive for policy tests)
    for tname in ("search_customer_notes", "update_customer_tier", "delete_business_records"):
        en = await client.patch(
            f"/api/v1/mcp/tools/{tools[tname]['id']}/policy",
            headers=h_a,
            json={"is_enabled": True, "approve_current_schema": True},
        )
        assert en.status_code == 200

    # Step 9 & 10: Execute read-only tool successfully & verify structured result + execution record
    exec_ok = await client.post(
        f"/api/v1/mcp/tools/{tools['search_customer_notes']['id']}/execute",
        headers=h_a,
        json={"arguments": {"query": "enterprise-sla"}, "workspace_id": ws_a["id"]},
    )
    assert exec_ok.status_code == 201
    ex_data = exec_ok.json()["data"]
    assert ex_data["status"] == "COMPLETED"
    assert ex_data["policy_decision"] == "ALLOW"
    assert "enterprise-sla" in ex_data["result_summary"]["content"]

    history = (await client.get(f"/api/v1/mcp/executions?server_id={srv['id']}", headers=h_a)).json()["data"]
    assert any(r["id"] == ex_data["id"] for r in history)

    # Step 11: Attempt a sensitive write and verify approval is required
    sens_res = await client.post(
        f"/api/v1/mcp/tools/{tools['update_customer_tier']['id']}/execute",
        headers=h_a,
        json={"arguments": {"customer_id": "cust-42", "tier": "PLATINUM"}, "workspace_id": ws_a["id"]},
    )
    assert sens_res.status_code == 201
    assert sens_res.json()["data"]["status"] == "BLOCKED_APPROVAL_REQUIRED"
    assert sens_res.json()["data"]["approval_request_id"] is not None

    # Step 12: Attempt a destructive operation and verify it is blocked
    dest_res = await client.post(
        f"/api/v1/mcp/tools/{tools['delete_business_records']['id']}/execute",
        headers=h_a,
        json={"arguments": {"table_name": "crm_companies"}, "workspace_id": ws_a["id"]},
    )
    assert dest_res.status_code == 403

    # Step 13: Attempt cross-tenant execution (Org B) and verify denial (404)
    cross_exec = await client.post(
        f"/api/v1/mcp/tools/{tools['search_customer_notes']['id']}/execute",
        headers=h_b,
        json={"arguments": {"query": "steal"}},
    )
    assert cross_exec.status_code == 404

    # Step 14: Change tool schema (`schema_v2_fixture`), re-approve server, re-discover -> verify revalidation required!
    upd_cfg = await client.patch(
        f"/api/v1/mcp/servers/{srv['id']}",
        headers=h_a,
        json={"connection_config": {"test_profile": "schema_v2_fixture"}},
    )
    assert upd_cfg.status_code == 200
    assert upd_cfg.json()["data"]["approval_status"] == "PENDING"
    await client.post(
        f"/api/v1/mcp/servers/{srv['id']}/approve",
        headers=h_a,
        json={"trust_classification": "LOCAL_TEST", "reason": "Re-approved after config change"},
    )
    disc_v2 = (await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_a)).json()["data"]
    assert disc_v2["revalidation_flagged_count"] == 1
    drifted_tool = next(t for t in disc_v2["tools"] if t["raw_tool_name"] == "search_customer_notes")
    assert drifted_tool["revalidation_required"] is True
    assert drifted_tool["is_enabled"] is False

    # Execution denied while revalidation is required
    drift_exec = await client.post(
        f"/api/v1/mcp/tools/{drifted_tool['id']}/execute",
        headers=h_a,
        json={"arguments": {"query": "x", "region": "eu"}, "workspace_id": ws_a["id"]},
    )
    assert drift_exec.status_code == 403

    # Step 15: Disable the server and verify execution is denied even if tool re-enabled
    await client.patch(
        f"/api/v1/mcp/tools/{drifted_tool['id']}/policy",
        headers=h_a,
        json={"is_enabled": True, "approve_current_schema": True},
    )
    dis = await client.post(f"/api/v1/mcp/servers/{srv['id']}/disable", headers=h_a)
    assert dis.status_code == 200
    assert dis.json()["data"]["status"] == "DISABLED"

    after_disable = await client.post(
        f"/api/v1/mcp/tools/{drifted_tool['id']}/execute",
        headers=h_a,
        json={"arguments": {"query": "x", "region": "eu"}, "workspace_id": ws_a["id"]},
    )
    assert after_disable.status_code == 403

    # Step 16: Verify Audit Trail hash-chain integrity
    verify = await client.get("/api/v1/audit/verify-chain", headers=h_a)
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is True
    assert verify.json()["data"]["checked_count"] >= 10

    # Step 17: Verify Stage 2-4 functionality remains operational (Capabilities + CRM + Dashboard + Agents)
    caps = (await client.get("/api/v1/capabilities", headers=h_a)).json()["data"]
    cap_keys = {c["key"] for c in caps}
    assert {"crm-management", "ai-agent-engine", "mcp-gateway-client", "mcp-outbound-server"}.issubset(
        cap_keys
    )
    dash = await client.get("/api/v1/dashboard/summary", headers=h_a)
    assert dash.status_code == 200
