"""Tests for Module 22 (Internal Controlled Security Testing Center)."""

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
async def test_security_testing_full_run_partial_not_tested_rbac_and_tenant_isolation(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="sec-admin@acme.test", organization_name="Sec Org A")
    org_b = await register_org_admin(client, email="sec-other@beta.test", organization_name="Sec Org B")
    h_a = _auth_headers(admin)
    h_b = _auth_headers(org_b)

    # Create AUDITOR user (read-only on security testing, cannot execute scans)
    add_aud = await client.post(
        "/api/v1/organizations/members",
        headers=h_a,
        json={
            "email": "auditor-sec@acme.test",
            "password": "StrongPassword!123",
            "full_name": "Org Auditor",
            "role": "AUDITOR",
        },
    )
    assert add_aud.status_code == 201
    aud_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "auditor-sec@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_aud = _auth_headers(aud_login)

    # 1. AUDITOR can list categories but is denied running scans (403)
    cats = await client.get("/api/v1/security-testing/categories", headers=h_aud)
    assert cats.status_code == 200
    assert len(cats.json()["data"]["items"]) == 10

    assert (
        await client.post(
            "/api/v1/security-testing/runs",
            headers=h_aud,
            json={"suite_name": "Denied Scan"},
        )
    ).status_code == 403

    # 2. Full 10-category controlled internal security run
    full_run = await client.post(
        "/api/v1/security-testing/runs",
        headers=h_a,
        json={"suite_name": "Full 10-Category Internal Suite"},
    )
    assert full_run.status_code == 201, full_run.text
    data = full_run.json()["data"]
    assert data["execution_mode"] == "SIMULATION"
    assert data["total_checks"] == 10
    assert data["failed_count"] == 0, [r for r in data["results"] if r["status"] != "PASS"]
    assert data["not_tested_count"] == 0
    assert data["passed_count"] == 10
    assert data["summary_json"]["external_targets_contacted"] is False
    assert all(r["executed"] is True for r in data["results"])

    # 3. Partial run honestly marks unselected categories as NOT_TESTED (executed=False), NEVER PASS!
    partial = await client.post(
        "/api/v1/security-testing/runs",
        headers=h_a,
        json={
            "suite_name": "Targeted SSRF & RBAC Check",
            "categories": ["rbac_permission_matrix", "ssrf_validation"],
        },
    )
    assert partial.status_code == 201, partial.text
    p_data = partial.json()["data"]
    assert p_data["passed_count"] == 2
    assert p_data["not_tested_count"] == 8
    not_tested_rows = [r for r in p_data["results"] if r["status"] == "NOT_TESTED"]
    assert len(not_tested_rows) == 8
    assert all(r["executed"] is False for r in not_tested_rows)

    # 4. Cross-tenant isolation (Org B gets 404)
    assert (
        await client.get(f"/api/v1/security-testing/runs/{data['id']}", headers=h_b)
    ).status_code == 404
