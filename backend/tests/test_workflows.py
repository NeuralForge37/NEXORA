"""Unit, validation, cycle-detection, immutability, environment, and approval tests for Module 10."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_workflow_validation_cycles_conditions_immutability_and_env_isolation(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="wf-sec@acme.test")
    headers = _auth_headers(admin)

    # 1. Prohibited arbitrary code action rejected (422)
    bad_action = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Bad Action",
            "slug": "bad-action",
            "steps": [{"step_id": "s1", "action_type": "exec_python", "config": {"code": "1+1"}}],
        },
    )
    assert bad_action.status_code == 422

    # 2. Invalid condition operator rejected (422)
    bad_cond = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Bad Cond",
            "slug": "bad-cond",
            "steps": [
                {
                    "step_id": "c1",
                    "action_type": "condition_branch",
                    "config": {"condition": {"op": "python_eval", "field": "input.x", "value": 1}},
                }
            ],
        },
    )
    assert bad_cond.status_code == 422

    # 3. Cyclic workflow graph detected and rejected (422)
    cyclic = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Cyclic Flow",
            "slug": "cyclic-flow",
            "steps": [
                {"step_id": "a", "action_type": "data_map_transform", "config": {}, "next_step_id": "b"},
                {"step_id": "b", "action_type": "data_map_transform", "config": {}, "next_step_id": "a"},
            ],
        },
    )
    assert cyclic.status_code == 422
    assert "cycle" in cyclic.json()["detail"].lower()

    # 4. Step limit exceeded rejected (422)
    too_many = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Too Many Steps",
            "slug": "too-many",
            "max_steps": 2,
            "steps": [
                {"step_id": "s1", "action_type": "data_map_transform", "config": {}},
                {"step_id": "s2", "action_type": "data_map_transform", "config": {}},
                {"step_id": "s3", "action_type": "data_map_transform", "config": {}},
            ],
        },
    )
    assert too_many.status_code == 422

    # 5. Create valid SCHEDULED workflow -> validate warns honestly about PENDING_SCHEDULER
    wf_resp = await client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Scheduled Contract Flow",
            "slug": "scheduled-contract",
            "environment_mode": "SIMULATION",
            "trigger_config": {"trigger_type": "SCHEDULED", "cron_expression": "0 9 * * 1"},
            "steps": [
                {
                    "step_id": "m1",
                    "action_type": "data_map_transform",
                    "config": {"mapping": {"echo": "{{input.tag}}"}},
                },
                {
                    "step_id": "gate",
                    "action_type": "human_approval_gate",
                    "config": {"note": "Approve summary"},
                },
                {
                    "step_id": "n1",
                    "action_type": "emit_notification_event",
                    "config": {"message": "Completed {{steps.m1.echo}}"},
                },
            ],
        },
    )
    assert wf_resp.status_code == 201, wf_resp.text
    wf = wf_resp.json()["data"]

    val = await client.get(f"/api/v1/workflows/{wf['id']}/versions/1/validate", headers=headers)
    assert val.status_code == 200
    assert val.json()["data"]["valid"] is True
    assert "PENDING_SCHEDULER" in (val.json()["data"]["scheduler_note"] or "")

    # 6. Publish v1 -> published version becomes immutable (409 on edit)
    pub = await client.post(f"/api/v1/workflows/{wf['id']}/versions/1/publish", headers=headers)
    assert pub.status_code == 200
    mutate_pub = await client.patch(
        f"/api/v1/workflows/{wf['id']}/versions/1",
        headers=headers,
        json={"changelog": "illegal edit"},
    )
    assert mutate_pub.status_code == 409

    # 7. Environment isolation: SIMULATION workflow CANNOT execute in LIVE (403)
    env_esc = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_payload": {"tag": "ops"}, "requested_environment": "LIVE"},
    )
    assert env_esc.status_code == 403

    # 8. Human approval gate pauses run in WAITING_APPROVAL, supports cancel, & consumes once on approval
    paused = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_payload": {"tag": "ops"}},
    )
    assert paused.status_code == 201
    p_data = paused.json()["data"]
    assert p_data["status"] == "WAITING_APPROVAL"
    approval_id = p_data["steps"][1]["approval_id"]
    assert approval_id is not None

    # Cancel paused run succeeds
    cancelled = await client.post(f"/api/v1/workflows/runs/{p_data['id']}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["data"]["status"] == "CANCELLED"

    # Approve bound approval and re-run with exact same input -> SUCCEEDED
    assert (
        await client.post(
            f"/api/v1/workflows/approvals/{approval_id}/decide",
            headers=headers,
            json={"decision": "APPROVE", "reason": "Approved by admin"},
        )
    ).status_code == 200
    resumed = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_payload": {"tag": "ops"}, "approval_id": approval_id},
    )
    assert resumed.status_code == 201
    assert resumed.json()["data"]["status"] == "SUCCEEDED"

    # Replaying consumed approval fails cleanly (BLOCKED)
    replay = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_payload": {"tag": "ops"}, "approval_id": approval_id},
    )
    assert replay.status_code == 201
    assert replay.json()["data"]["status"] == "BLOCKED"

    # 9. Cross-tenant workflow access denied (404)
    org_b = await register_org_admin(client, email="wf-other@orgb.test", organization_name="Org B")
    cross = await client.get(f"/api/v1/workflows/{wf['id']}", headers=_auth_headers(org_b))
    assert cross.status_code == 404


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_workflow_failed_step_never_reports_succeeded(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="wf-fail@acme.test")
    headers = _auth_headers(admin)

    wf = (
        await client.post(
            "/api/v1/workflows",
            headers=headers,
            json={
                "name": "Failing Step Flow",
                "slug": "failing-step-flow",
                "steps": [
                    {
                        "step_id": "bad_transition",
                        "action_type": "ops_update_task_status",
                        "config": {"task_id": "nonexistent-task", "to_status": "DONE"},
                    },
                    {
                        "step_id": "should_not_run",
                        "action_type": "emit_notification_event",
                        "config": {"message": "Unreachable"},
                    },
                ],
            },
        )
    ).json()["data"]
    await client.post(f"/api/v1/workflows/{wf['id']}/versions/1/publish", headers=headers)

    run = await client.post(
        f"/api/v1/workflows/{wf['id']}/execute",
        headers=headers,
        json={"input_payload": {}},
    )
    assert run.status_code == 201
    rdata = run.json()["data"]
    assert rdata["status"] == "FAILED"
    assert len(rdata["steps"]) == 1
    assert rdata["steps"][0]["status"] == "FAILED"
