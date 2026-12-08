"""Explicit cross-tenant IDOR & header-spoofing security isolation tests."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
async def test_cross_tenant_isolation_blocks_workspaces_vault_audit_and_header_spoof(
    client: AsyncClient,
) -> None:
    org_a = await register_org_admin(
        client, email="alice@org-a.test", organization_name="Alpha Corp"
    )
    org_b = await register_org_admin(
        client, email="bob@org-b.test", organization_name="Beta Corp"
    )

    headers_a = {"Authorization": f"Bearer {org_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['tokens']['access_token']}"}
    org_a_id = org_a["user"]["active_organization"]["id"]

    # Org A creates a workspace and a vault secret
    ws_a_resp = await client.post(
        "/api/v1/workspaces",
        headers=headers_a,
        json={"name": "Alpha Secret Ops", "description": "Private to Alpha"},
    )
    assert ws_a_resp.status_code == 201
    ws_a_id = ws_a_resp.json()["data"]["id"]

    sec_a_resp = await client.post(
        "/api/v1/vault/secrets",
        headers=headers_a,
        json={
            "name": "ALPHA_API_KEY",
            "provider": "gemini",
            "secret_value": "alpha-secret-token-9999",
            "workspace_id": ws_a_id,
        },
    )
    assert sec_a_resp.status_code == 201
    sec_a_id = sec_a_resp.json()["data"]["id"]

    # Org B attempts IDOR on Org A's workspace endpoints
    assert (await client.get(f"/api/v1/workspaces/{ws_a_id}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/workspaces/{ws_a_id}",
            headers=headers_b,
            json={"name": "Hijacked"},
        )
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/workspaces/{ws_a_id}/members", headers=headers_b)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/workspaces/{ws_a_id}/activities", headers=headers_b)
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/workspaces/{ws_a_id}/members",
            headers=headers_b,
            json={"user_id": org_b["user"]["user_id"], "access_level": "ADMIN"},
        )
    ).status_code == 404

    # Org B attempts IDOR on Org A's vault secrets
    assert (await client.get(f"/api/v1/vault/secrets/{sec_a_id}", headers=headers_b)).status_code == 404
    assert (
        await client.put(
            f"/api/v1/vault/secrets/{sec_a_id}",
            headers=headers_b,
            json={"description": "Tampered"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/vault/secrets/{sec_a_id}", headers=headers_b)
    ).status_code == 404

    # Org B lists its own secrets & workspaces -> must NEVER include Org A's records
    list_ws_b = await client.get("/api/v1/workspaces", headers=headers_b)
    assert all(ws["id"] != ws_a_id for ws in list_ws_b.json()["data"])
    list_sec_b = await client.get("/api/v1/vault/secrets", headers=headers_b)
    assert all(sec["id"] != sec_a_id for sec in list_sec_b.json()["data"])

    # Org B audit logs must NOT contain Org A events
    audit_b = await client.get("/api/v1/audit/logs", headers=headers_b)
    assert audit_b.status_code == 200
    assert all(ev["organization_id"] != org_a_id for ev in audit_b.json()["data"])

    # Header spoofing attack: Org B tries passing X-Organization-ID = Org A's ID -> MUST be 403!
    spoof_headers = {**headers_b, "X-Organization-ID": org_a_id}
    spoof_resp = await client.get("/api/v1/workspaces", headers=spoof_headers)
    assert spoof_resp.status_code == 403
