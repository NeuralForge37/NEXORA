"""Protocol-level tests for NEXORA Outbound MCP Server (Section 10 & 16)."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient

from app.core.rbac import ROLE_PERMISSIONS, AuthContext, Permission, RoleName
from app.modules.mcp_gateway.service import MCPGatewayService
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_nexora_outbound_mcp_server_allowlist_tenant_isolation_and_protocol_calls(
    client: AsyncClient, test_app
) -> None:
    org_a = await register_org_admin(client, email="outbound-a@orga.test", organization_name="Org Alpha")
    org_b = await register_org_admin(client, email="outbound-b@orgb.test", organization_name="Org Beta")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    # Seed distinct CRM companies in Org A and Org B
    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=h_a,
            json={"name": "Alpha Secret Holdings", "industry": "Energy"},
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=h_b,
            json={"name": "Beta Private Corp", "industry": "Biotech"},
        )
    ).status_code == 201

    # 1. Attempting to expose non-allowlisted / dangerous capabilities MUST fail (422)
    for forbidden_cap in ("vault_secrets", "raw_database", "audit_logs", "shell_exec"):
        bad = await client.put(
            f"/api/v1/mcp/exposures/{forbidden_cap}",
            headers=h_a,
            json={"is_enabled": True},
        )
        assert bad.status_code == 422

    # 2. Enable ONLY `crm_search_companies` in LOCAL_ONLY mode for Org A
    en = await client.put(
        "/api/v1/mcp/exposures/crm_search_companies",
        headers=h_a,
        json={"is_enabled": True},
    )
    assert en.status_code == 200
    assert en.json()["data"]["exposure_mode"] == "LOCAL_ONLY"
    assert en.json()["data"]["is_enabled"] is True

    # 3. Call NEXORA's outbound MCP Server over real `mcp.ClientSession` JSON-RPC protocol!
    ctx_a = AuthContext(
        user_id=org_a["user"]["user_id"],
        email=org_a["user"]["email"],
        full_name=org_a["user"]["full_name"],
        organization_id=org_a["user"]["active_organization"]["id"],
        organization_name=org_a["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="req-outbound-mcp-proto",
    )
    async with test_app.state.db_manager.session_factory() as db:
        proto_res = await MCPGatewayService.probe_outbound_nexora_mcp_server(
            db,
            ctx=ctx_a,
            settings=test_app.state.settings,
            tool_name="nexora_crm_search_companies",
            arguments={"limit": 10},
        )

    # Only the single explicitly enabled read-only tool is exposed!
    assert proto_res["exposed_tools"] == ["nexora_crm_search_companies"]
    assert proto_res["call_result"]["is_error"] is False
    parsed_payload = json.loads(proto_res["call_result"]["text"])
    names = [c["name"] for c in parsed_payload["items"]]
    assert "Alpha Secret Holdings" in names
    # Cross-tenant data MUST NEVER appear
    assert "Beta Private Corp" not in names

    # 4. Caller lacking `crm:read` permission is denied over MCP protocol
    ctx_no_crm = AuthContext(
        user_id=org_a["user"]["user_id"],
        email=org_a["user"]["email"],
        full_name=org_a["user"]["full_name"],
        organization_id=org_a["user"]["active_organization"]["id"],
        organization_name=org_a["user"]["active_organization"]["name"],
        role=RoleName.VIEWER,
        permissions=frozenset({Permission.ORG_READ}),
        request_id="req-outbound-denied",
    )
    async with test_app.state.db_manager.session_factory() as db:
        denied_res = await MCPGatewayService.probe_outbound_nexora_mcp_server(
            db,
            ctx=ctx_no_crm,
            settings=test_app.state.settings,
            tool_name="nexora_crm_search_companies",
            arguments={"limit": 5},
        )
    assert denied_res["call_result"]["is_error"] is True

    # 5. Verify audit chain stayed intact across outbound MCP server calls
    verify = await client.get("/api/v1/audit/verify-chain", headers=h_a)
    assert verify.status_code == 200
    assert verify.json()["data"]["valid"] is True
