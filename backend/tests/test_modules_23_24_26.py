"""End-to-end tests for Modules 23 (Feature Flags), 24 (Docs & Onboarding), and 26 (AI Training)."""

from __future__ import annotations

import json
import pathlib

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
async def test_module23_feature_flags_rbac_audit_and_tenant_isolation(
    client: AsyncClient,
) -> None:
    """Verify Module 23 persistent feature flags, RBAC (system:admin), audit, and tenant isolation."""
    admin_a = await register_org_admin(client, email="m23-a@acme.test", organization_name="M23 Org A")
    admin_b = await register_org_admin(client, email="m23-b@beta.test", organization_name="M23 Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    # Create VIEWER to verify RBAC enforcement
    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "m23-viewer@acme.test",
                "password": "StrongPassword!123",
                "full_name": "M23 Viewer",
                "role": "VIEWER",
            },
        )
    ).status_code == 201
    v_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "m23-viewer@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_v = _auth_headers(v_login)

    # 1. Default flags seeded for Org A; VIEWER lacks system:read (403) & system:admin (403)
    assert (await client.get("/api/v1/system/feature-flags", headers=h_v)).status_code == 403
    assert (
        await client.put(
            "/api/v1/system/feature-flags/ai_live_gemini_enabled",
            headers=h_v,
            json={"is_enabled": True},
        )
    ).status_code == 403

    flags_a = (await client.get("/api/v1/system/feature-flags", headers=h_a)).json()["data"]["items"]
    by_key = {f["flag_key"]: f for f in flags_a}
    assert "ai_live_gemini_enabled" in by_key
    assert by_key["ai_live_gemini_enabled"]["is_enabled"] is False

    # 2. Admin toggles flag in Org A -> persisted & isolated from Org B
    upd = await client.put(
        "/api/v1/system/feature-flags/ai_live_gemini_enabled",
        headers=h_a,
        json={"is_enabled": True},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["data"]["is_enabled"] is True

    flags_b = (await client.get("/api/v1/system/feature-flags", headers=h_b)).json()["data"]["items"]
    by_key_b = {f["flag_key"]: f for f in flags_b}
    assert by_key_b["ai_live_gemini_enabled"]["is_enabled"] is False

    # 3. Unknown flag -> 404; Audit chain remains valid
    assert (
        await client.put(
            "/api/v1/system/feature-flags/nonexistent_flag",
            headers=h_a,
            json={"is_enabled": True},
        )
    ).status_code == 404
    chain = (await client.get("/api/v1/audit/verify-chain", headers=h_a)).json()["data"]
    assert chain["valid"] is True


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_module24_docs_hub_and_onboarding_checklist_lifecycle(
    client: AsyncClient,
) -> None:
    """Verify Module 24 in-app documentation articles, 404 safety, checklist persistence, and isolation."""
    admin_a = await register_org_admin(client, email="m24-a@acme.test", organization_name="M24 Org A")
    admin_b = await register_org_admin(client, email="m24-b@beta.test", organization_name="M24 Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "m24-viewer@acme.test",
                "password": "StrongPassword!123",
                "full_name": "M24 Viewer",
                "role": "VIEWER",
            },
        )
    ).status_code == 201
    v_login = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "m24-viewer@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_v = _auth_headers(v_login)

    # 1. Articles readable by VIEWER, search works, unknown/traversal slug returns clean 404
    arts = await client.get("/api/v1/docs-hub/articles", headers=h_v)
    assert arts.status_code == 200
    assert arts.json()["data"]["total"] >= 5

    single = await client.get("/api/v1/docs-hub/articles/security-and-hitl-governance", headers=h_v)
    assert single.status_code == 200
    assert "AES-256-GCM" in single.json()["data"]["body_markdown"]

    assert (await client.get("/api/v1/docs-hub/articles/does-not-exist", headers=h_v)).status_code == 404

    # 2. Onboarding checklist readable by VIEWER, mutation forbidden for VIEWER (403)
    cl_before = (await client.get("/api/v1/onboarding/checklist", headers=h_v)).json()["data"]
    assert cl_before["total_steps"] == 6
    assert cl_before["completed_steps"] == 0
    assert (
        await client.patch(
            "/api/v1/onboarding/checklist/create_workspace",
            headers=h_v,
            json={"is_completed": True},
        )
    ).status_code == 403

    # 3. Admin completes step -> persisted, reflected in completion_pct, isolated from Org B
    upd = await client.patch(
        "/api/v1/onboarding/checklist/create_workspace",
        headers=h_a,
        json={"is_completed": True, "notes": "Verified primary workspace"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["data"]["is_completed"] is True
    assert upd.json()["data"]["completed_at"] is not None

    cl_after = (await client.get("/api/v1/onboarding/checklist", headers=h_a)).json()["data"]
    assert cl_after["completed_steps"] == 1
    assert cl_after["completion_pct"] > 0

    cl_b = (await client.get("/api/v1/onboarding/checklist", headers=h_b)).json()["data"]
    assert cl_b["completed_steps"] == 0

    # Unknown step -> 404
    assert (
        await client.patch(
            "/api/v1/onboarding/checklist/nonexistent_step",
            headers=h_a,
            json={"is_completed": True},
        )
    ).status_code == 404


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_module26_ai_adoption_training_progress_and_department_metrics(
    client: AsyncClient,
) -> None:
    """Verify Module 26 training curriculum, user completion, department adoption math, and isolation."""
    admin_a = await register_org_admin(client, email="m26-a@acme.test", organization_name="M26 Org A")
    admin_b = await register_org_admin(client, email="m26-b@beta.test", organization_name="M26 Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    # 1. Built-in curriculum seeded (4 modules, 3 mandatory)
    mods_resp = await client.get("/api/v1/training/modules", headers=h_a)
    assert mods_resp.status_code == 200
    mods = mods_resp.json()["data"]["items"]
    assert len(mods) == 4
    assert all(m["user_status"] == "NOT_STARTED" for m in mods)

    # Unknown module returns clean 404
    assert (await client.get("/api/v1/training/modules/unknown-course", headers=h_a)).status_code == 404

    # 2. Record completion of 2 modules for Engineering department
    for slug in ("ai-governance-and-pii-safety", "human-in-the-loop-approval-duties"):
        rec = await client.post(
            "/api/v1/training/progress",
            headers=h_a,
            json={
                "module_slug": slug,
                "department": "Engineering",
                "status": "COMPLETED",
                "score_pct": 100,
                "notes": "Completed mandatory AI governance training",
            },
        )
        assert rec.status_code == 200, rec.text
        assert rec.json()["data"]["status"] == "COMPLETED"

    # 3. Verify real adoption summary calculations (2 of 4 modules = 50.0%)
    summary_a = (await client.get("/api/v1/training/adoption-summary", headers=h_a)).json()["data"]
    assert summary_a["active_members"] == 1
    assert summary_a["total_modules"] == 4
    assert summary_a["user_completed_modules"] == 2
    assert summary_a["user_completion_pct"] == 50.0
    assert summary_a["org_adoption_pct"] == 50.0
    assert summary_a["departments"][0]["department"] == "Engineering"
    assert summary_a["departments"][0]["adoption_pct"] == 50.0

    # 4. Cross-tenant isolation: Org B has 0% adoption; Audit chain intact
    summary_b = (await client.get("/api/v1/training/adoption-summary", headers=h_b)).json()["data"]
    assert summary_b["org_adoption_pct"] == 0.0
    assert summary_b["departments"] == []

    chain = (await client.get("/api/v1/audit/verify-chain", headers=h_a)).json()["data"]
    assert chain["valid"] is True


@pytest.mark.simulation
def test_postman_collection_and_environment_artifacts_valid_and_secret_free() -> None:
    """Verify generated Postman v2.1 collection and environment template are valid JSON with zero secrets."""
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    col_path = repo_root / "postman" / "NEXORA_API_v1.postman_collection.json"
    env_path = repo_root / "postman" / "NEXORA_Local.postman_environment.json"
    assert col_path.is_file(), "Postman collection file missing"
    assert env_path.is_file(), "Postman environment template missing"

    col = json.loads(col_path.read_text(encoding="utf-8"))
    env = json.loads(env_path.read_text(encoding="utf-8"))

    assert col["info"]["name"].startswith("NEXORA")
    assert "v2.1.0" in col["info"]["schema"]
    assert len(col["item"]) >= 15
    raw_all = col_path.read_text(encoding="utf-8") + env_path.read_text(encoding="utf-8")
    for forbidden in ("AIzaSy", "sk-live-", "BEGIN PRIVATE KEY"):
        assert forbidden not in raw_all
    assert any(v["key"] == "base_url" for v in env["values"])
