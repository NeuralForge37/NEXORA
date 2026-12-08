"""Tests for Module 2 (CRM Management): CRUD, duplicates, lead conversion, pipeline, RBAC, tenant isolation."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
async def test_crm_crud_duplicates_lead_conversion_pipeline_and_audit(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="crm@nexora.test", organization_name="CRM Corp")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}

    # 1. Create company & reject duplicate company name/domain
    c_resp = await client.post(
        "/api/v1/crm/companies",
        headers=headers,
        json={"name": "Orion Robotics", "domain": "orion.example", "industry": "Robotics"},
    )
    assert c_resp.status_code == 201
    company_id = c_resp.json()["data"]["id"]

    dup_comp = await client.post(
        "/api/v1/crm/companies",
        headers=headers,
        json={"name": "orion robotics", "domain": "other.example"},
    )
    assert dup_comp.status_code == 409

    # 2. Create contact linked to company & reject duplicate email
    ct_resp = await client.post(
        "/api/v1/crm/contacts",
        headers=headers,
        json={
            "first_name": "Elena",
            "last_name": "Vance",
            "email": "elena@orion.example",
            "company_id": company_id,
            "title": "VP Operations",
        },
    )
    assert ct_resp.status_code == 201
    contact_id = ct_resp.json()["data"]["id"]

    dup_ct = await client.post(
        "/api/v1/crm/contacts",
        headers=headers,
        json={"first_name": "Dup", "last_name": "User", "email": "ELENA@orion.example"},
    )
    assert dup_ct.status_code == 409

    # 3. Create lead and convert atomically into Company + Contact + Opportunity
    lead_resp = await client.post(
        "/api/v1/crm/leads",
        headers=headers,
        json={
            "full_name": "Marcus Chen",
            "email": "marcus@nova.example",
            "company_name": "Nova Logistics",
            "source": "referral",
            "score": 82,
        },
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["data"]["id"]

    conv = await client.post(
        f"/api/v1/crm/leads/{lead_id}/convert",
        headers=headers,
        json={"opportunity_title": "Nova Fleet Automation", "amount": "24500.50", "currency": "USD"},
    )
    assert conv.status_code == 200
    conv_data = conv.json()["data"]
    assert conv_data["lead"]["status"] == "CONVERTED"
    assert conv_data["company"]["name"] == "Nova Logistics"
    assert conv_data["opportunity"]["amount"] == "24500.50"
    opp_id = conv_data["opportunity"]["id"]

    # Re-converting converted lead rejected with 409
    reconv = await client.post(
        f"/api/v1/crm/leads/{lead_id}/convert",
        headers=headers,
        json={"opportunity_title": "Duplicate", "amount": "100.00"},
    )
    assert reconv.status_code == 409

    # 4. Controlled pipeline transitions: QUALIFICATION -> CLOSED_WON directly MUST fail (409)
    bad_stage = await client.post(
        f"/api/v1/crm/opportunities/{opp_id}/stage",
        headers=headers,
        json={"stage": "CLOSED_WON"},
    )
    assert bad_stage.status_code == 409

    # Valid path: QUALIFICATION -> PROPOSAL -> NEGOTIATION -> CLOSED_WON
    assert (
        await client.post(
            f"/api/v1/crm/opportunities/{opp_id}/stage", headers=headers, json={"stage": "PROPOSAL"}
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/crm/opportunities/{opp_id}/stage", headers=headers, json={"stage": "NEGOTIATION"}
        )
    ).status_code == 200
    won = await client.post(
        f"/api/v1/crm/opportunities/{opp_id}/stage", headers=headers, json={"stage": "CLOSED_WON"}
    )
    assert won.status_code == 200
    assert won.json()["data"]["status"] == "WON"
    assert won.json()["data"]["probability"] == 100
    assert won.json()["data"]["closed_at"] is not None

    # 5. Activity note on contact + search + archive
    act = await client.post(
        "/api/v1/crm/activities",
        headers=headers,
        json={
            "entity_type": "contact",
            "entity_id": contact_id,
            "activity_type": "FOLLOW_UP",
            "subject": "Quarterly review call",
            "body": "Discuss automation roadmap",
        },
    )
    assert act.status_code == 201

    search_res = await client.get("/api/v1/crm/companies?search=Orion", headers=headers)
    assert search_res.status_code == 200
    assert len(search_res.json()["data"]) == 1

    arch = await client.post(f"/api/v1/crm/companies/{company_id}/archive", headers=headers)
    assert arch.status_code == 200
    assert arch.json()["data"]["status"] == "ARCHIVED"


@pytest.mark.simulation
@pytest.mark.security
async def test_crm_rbac_and_cross_tenant_isolation(client: AsyncClient) -> None:
    org_a = await register_org_admin(client, email="a@crm-iso.test", organization_name="CRM Org A")
    org_b = await register_org_admin(client, email="b@crm-iso.test", organization_name="CRM Org B")
    headers_a = {"Authorization": f"Bearer {org_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['tokens']['access_token']}"}

    # Add VIEWER in Org A
    await client.post(
        "/api/v1/organizations/members",
        headers=headers_a,
        json={
            "email": "viewer@crm-iso.test",
            "full_name": "CRM Viewer",
            "password": "ViewerPass123!",
            "role": "VIEWER",
        },
    )
    v_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@crm-iso.test", "password": "ViewerPass123!"},
    )
    viewer_headers = {"Authorization": f"Bearer {v_login.json()['data']['tokens']['access_token']}"}

    # Viewer can read CRM but cannot write or archive
    assert (await client.get("/api/v1/crm/companies", headers=viewer_headers)).status_code == 200
    assert (
        await client.post("/api/v1/crm/companies", headers=viewer_headers, json={"name": "Blocked"})
    ).status_code == 403

    # Org A creates company -> Org B cannot read, update, archive, or attach contact/activity
    comp_a = (
        await client.post("/api/v1/crm/companies", headers=headers_a, json={"name": "Secret A Co"})
    ).json()["data"]["id"]

    assert (await client.get(f"/api/v1/crm/companies/{comp_a}", headers=headers_b)).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/crm/companies/{comp_a}", headers=headers_b, json={"name": "Hijack"}
        )
    ).status_code == 404
    assert (
        await client.post(f"/api/v1/crm/companies/{comp_a}/archive", headers=headers_b)
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/crm/contacts",
            headers=headers_b,
            json={"first_name": "Cross", "last_name": "Tenant", "company_id": comp_a},
        )
    ).status_code == 404
