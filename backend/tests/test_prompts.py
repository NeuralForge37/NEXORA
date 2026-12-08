"""Unit, versioning, immutability, safety, and isolation tests for Module 7 (Prompt Studio)."""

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
async def test_prompt_versioning_immutability_diff_and_safe_render(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="prompt-admin@acme.test")
    headers = _auth_headers(admin)

    # Secret inside prompt rejected
    secret_attempt = await client.post(
        "/api/v1/prompts",
        headers=headers,
        json={
            "name": "Leaked Key Prompt",
            "slug": "leaked-key",
            "initial_template_text": "Use key AIzaSyD123456789012345678901234567890 to call API.",
        },
    )
    assert secret_attempt.status_code == 422

    # Code execution tag rejected
    code_attempt = await client.post(
        "/api/v1/prompts",
        headers=headers,
        json={
            "name": "Unsafe Jinja",
            "slug": "unsafe-jinja",
            "initial_template_text": "Hello {% for x in range(10) %}{{x}}{% endfor %}",
        },
    )
    assert code_attempt.status_code == 422

    # Create valid template v1 (DRAFT)
    created = await client.post(
        "/api/v1/prompts",
        headers=headers,
        json={
            "name": "Support Triage",
            "slug": "support-triage",
            "category": "support",
            "initial_template_text": "Classify ticket for {{customer_name}}: {{issue_summary}}",
            "variables_schema": {
                "customer_name": {"required": True, "max_length": 80},
                "issue_summary": {"required": True, "max_length": 500},
            },
        },
    )
    assert created.status_code == 201, created.text
    tpl_id = created.json()["data"]["id"]

    # Edit draft v1 succeeds
    edit_v1 = await client.patch(
        f"/api/v1/prompts/{tpl_id}/versions/1",
        headers=headers,
        json={
            "template_text": "Classify priority for {{customer_name}}: {{issue_summary}}",
            "changelog": "Clarified priority wording",
        },
    )
    assert edit_v1.status_code == 200

    # Publish v1
    pub_v1 = await client.post(f"/api/v1/prompts/{tpl_id}/versions/1/publish", headers=headers)
    assert pub_v1.status_code == 200
    assert pub_v1.json()["data"]["status"] == "PUBLISHED"

    # Attempt to mutate published v1 MUST fail (409 Conflict)
    mutate_pub = await client.patch(
        f"/api/v1/prompts/{tpl_id}/versions/1",
        headers=headers,
        json={"template_text": "Attempted overwrite of immutable v1"},
    )
    assert mutate_pub.status_code == 409

    # Create v2 with additional variable {{urgency}}
    v2 = await client.post(
        f"/api/v1/prompts/{tpl_id}/versions",
        headers=headers,
        json={
            "template_text": "Classify priority ({{urgency}}) for {{customer_name}}: {{issue_summary}}",
            "variables_schema": {
                "customer_name": {"required": True, "max_length": 80},
                "issue_summary": {"required": True, "max_length": 500},
                "urgency": {"required": False, "default": "NORMAL", "max_length": 20},
            },
            "changelog": "Added optional urgency field",
        },
    )
    assert v2.status_code == 201
    assert v2.json()["data"]["version_number"] == 2

    # Compare v1 vs v2
    diff = await client.get(
        f"/api/v1/prompts/{tpl_id}/compare?from_version=1&to_version=2",
        headers=headers,
    )
    assert diff.status_code == 200
    assert diff.json()["data"]["added_variables"] == ["urgency"]
    assert len(diff.json()["data"]["unified_diff"]) > 0

    # Render v2 missing required variable fails (422)
    bad_render = await client.post(
        f"/api/v1/prompts/{tpl_id}/render",
        headers=headers,
        json={"version_number": 2, "variables": {"customer_name": "Acme"}},
    )
    assert bad_render.status_code == 422

    # Render v2 with default urgency succeeds
    ok_render = await client.post(
        f"/api/v1/prompts/{tpl_id}/render",
        headers=headers,
        json={
            "version_number": 2,
            "variables": {"customer_name": "Acme", "issue_summary": "Billing question"},
        },
    )
    assert ok_render.status_code == 200
    assert "(NORMAL)" in ok_render.json()["data"]["rendered_text"]

    # Test execution in simulation works
    test_sim = await client.post(
        f"/api/v1/prompts/{tpl_id}/test",
        headers=headers,
        json={
            "version_number": 2,
            "variables": {"customer_name": "Acme", "issue_summary": "Billing question"},
            "provider": "simulation",
            "output_schema_name": "generic_answer",
        },
    )
    assert test_sim.status_code == 200
    assert test_sim.json()["data"]["execution_mode"] == "SIMULATION"
    assert test_sim.json()["data"]["structured_output"]["summary"]

    # Cross-tenant access denied
    org_b = await register_org_admin(client, email="prompt-other@orgb.test", organization_name="Org B")
    cross = await client.get(f"/api/v1/prompts/{tpl_id}", headers=_auth_headers(org_b))
    assert cross.status_code == 404
