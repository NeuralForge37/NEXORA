"""End-to-end Stage 3 business flow integration test across all 5 modules + cross-tenant checks."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
async def test_stage3_full_business_lifecycle_end_to_end(client: AsyncClient) -> None:
    # 1. Register Org A & Org B + login check
    org_a = await register_org_admin(client, email="ceo@e2e-a.test", organization_name="Apex E2E")
    org_b = await register_org_admin(client, email="ceo@e2e-b.test", organization_name="Rival E2E")
    headers_a = {"Authorization": f"Bearer {org_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['tokens']['access_token']}"}

    # 2. Create operational workspace in Org A
    ws_id = (
        await client.post(
            "/api/v1/workspaces", headers=headers_a, json={"name": "Revenue & Delivery"}
        )
    ).json()["data"]["id"]

    # 3. Create company, contact, lead, and sales opportunity
    comp_id = (
        await client.post(
            "/api/v1/crm/companies",
            headers=headers_a,
            json={"name": "Vertex Manufacturing", "domain": "vertex.example", "workspace_id": ws_id},
        )
    ).json()["data"]["id"]
    contact_id = (
        await client.post(
            "/api/v1/crm/contacts",
            headers=headers_a,
            json={
                "first_name": "Nadia",
                "last_name": "Kaya",
                "email": "nadia@vertex.example",
                "company_id": comp_id,
                "workspace_id": ws_id,
            },
        )
    ).json()["data"]["id"]
    lead_id = (
        await client.post(
            "/api/v1/crm/leads",
            headers=headers_a,
            json={
                "full_name": "Deniz Arslan",
                "email": "deniz@atlas.example",
                "company_name": "Atlas Supply",
                "source": "partner",
                "workspace_id": ws_id,
            },
        )
    ).json()["data"]["id"]

    # 4. Convert lead and advance opportunity through pipeline to CLOSED_WON
    converted = (
        await client.post(
            f"/api/v1/crm/leads/{lead_id}/convert",
            headers=headers_a,
            json={"opportunity_title": "Atlas Annual Platform", "amount": "18000.00"},
        )
    ).json()["data"]
    opp_id = converted["opportunity"]["id"]
    await client.post(
        f"/api/v1/crm/opportunities/{opp_id}/stage", headers=headers_a, json={"stage": "PROPOSAL"}
    )
    await client.post(
        f"/api/v1/crm/opportunities/{opp_id}/stage", headers=headers_a, json={"stage": "CLOSED_WON"}
    )

    # 5. Create and assign operational task linked to won opportunity
    task_id = (
        await client.post(
            "/api/v1/ops/tasks",
            headers=headers_a,
            json={
                "title": "Onboard Atlas Supply",
                "workspace_id": ws_id,
                "related_entity_type": "opportunity",
                "related_entity_id": opp_id,
                "priority": "HIGH",
            },
        )
    ).json()["data"]["id"]
    await client.post(
        f"/api/v1/ops/tasks/{task_id}/assign",
        headers=headers_a,
        json={"assignee_user_id": org_a["user"]["user_id"]},
    )

    # 6. Import additional company via CSV
    imp = await client.post(
        "/api/v1/data/import/commit",
        headers=headers_a,
        data={"entity_type": "crm_companies", "workspace_id": ws_id, "transactional": "true"},
        files={"file": ("batch.csv", b"name,domain,industry\nImported Co,imp.example,Tech\n", "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["data"]["imported_rows"] == 1

    # 7. Verify Executive Dashboard matches exact DB state (3 companies: Vertex, Atlas, Imported Co)
    dash = (await client.get(f"/api/v1/dashboard/summary?workspace_id={ws_id}", headers=headers_a)).json()["data"]
    assert dash["crm"]["active_companies"] == 3
    assert dash["crm"]["won_opportunities"] == 1
    assert dash["crm"]["won_value"] == "18000.00"
    assert dash["operations"]["open_tasks"] == 1
    assert contact_id is not None

    # 8. Generate and export report
    rep = await client.get(f"/api/v1/reports/operational-summary/export?workspace_id={ws_id}", headers=headers_a)
    assert rep.status_code == 200
    assert "18000.00" in rep.text

    # 9. Cross-tenant verification: Org B dashboard sees ZERO of Org A's records and cannot read Org A's task/company
    dash_b = (await client.get("/api/v1/dashboard/summary", headers=headers_b)).json()["data"]
    assert dash_b["crm"]["total_companies"] == 0
    assert dash_b["operations"]["total_tasks"] == 0
    assert (await client.get(f"/api/v1/crm/companies/{comp_id}", headers=headers_b)).status_code == 404
    assert (await client.get(f"/api/v1/ops/tasks/{task_id}", headers=headers_b)).status_code == 404

    # 10. Audit hash chain remains 100% valid across all Stage 3 mutations
    chain = (await client.get("/api/v1/audit/verify-chain", headers=headers_a)).json()["data"]
    assert chain["valid"] is True
    assert chain["checked_count"] >= 10
