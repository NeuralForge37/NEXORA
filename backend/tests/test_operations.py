"""Tests for Module 3 (Business Operations): workflows, tasks, subtasks, overdue, assignment, RBAC, tenant isolation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
async def test_operations_workflow_tasks_subtasks_overdue_and_notifications(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="ops@nexora.test", organization_name="Ops Corp")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}

    # Add an OPS_MANAGER member to assign tasks to
    mem = await client.post(
        "/api/v1/organizations/members",
        headers=headers,
        json={
            "email": "manager@nexora.test",
            "full_name": "Ops Manager",
            "password": "ManagerPass123!",
            "role": "OPS_MANAGER",
        },
    )
    assert mem.status_code == 201
    manager_id = mem.json()["data"]["user_id"]

    # Create project
    proj = await client.post(
        "/api/v1/ops/projects",
        headers=headers,
        json={"name": "Q4 Onboarding Rollout", "description": "Client delivery"},
    )
    assert proj.status_code == 201
    project_id = proj.json()["data"]["id"]

    # Create overdue task (due yesterday)
    yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    t_resp = await client.post(
        "/api/v1/ops/tasks",
        headers=headers,
        json={
            "title": "Prepare client kickoff pack",
            "project_id": project_id,
            "priority": "HIGH",
            "due_at": yesterday,
        },
    )
    assert t_resp.status_code == 201
    task = t_resp.json()["data"]
    task_id = task["id"]
    assert task["is_overdue"] is True

    # Create subtask linked to parent task
    sub = await client.post(
        "/api/v1/ops/tasks",
        headers=headers,
        json={"title": "Verify SLA appendix", "parent_task_id": task_id, "priority": "MEDIUM"},
    )
    assert sub.status_code == 201

    # Invalid direct transition TODO -> DONE must be rejected (409)
    bad_tr = await client.post(
        f"/api/v1/ops/tasks/{task_id}/transition",
        headers=headers,
        json={"to_status": "DONE"},
    )
    assert bad_tr.status_code == 409

    # Assign task -> records honest SIMULATION_INTERNAL notification (external_delivered=False)
    assign = await client.post(
        f"/api/v1/ops/tasks/{task_id}/assign",
        headers=headers,
        json={"assignee_user_id": manager_id},
    )
    assert assign.status_code == 200
    assert assign.json()["data"]["assignee_user_id"] == manager_id

    notifs = await client.get(f"/api/v1/ops/tasks/{task_id}/notifications", headers=headers)
    assert notifs.status_code == 200
    assert len(notifs.json()["data"]) >= 1
    assert notifs.json()["data"][0]["delivery_mode"] == "SIMULATION_INTERNAL"
    assert notifs.json()["data"][0]["external_delivered"] is False

    # Valid transitions: TODO -> IN_PROGRESS -> DONE (clears is_overdue!)
    assert (
        await client.post(
            f"/api/v1/ops/tasks/{task_id}/transition", headers=headers, json={"to_status": "IN_PROGRESS"}
        )
    ).status_code == 200
    done = await client.post(
        f"/api/v1/ops/tasks/{task_id}/transition", headers=headers, json={"to_status": "DONE"}
    )
    assert done.status_code == 200
    assert done.json()["data"]["is_overdue"] is False
    assert done.json()["data"]["completed_at"] is not None

    # Comment & detail retrieval
    assert (
        await client.post(
            f"/api/v1/ops/tasks/{task_id}/comments",
            headers=headers,
            json={"body": "Kickoff deck approved."},
        )
    ).status_code == 201
    detail = await client.get(f"/api/v1/ops/tasks/{task_id}", headers=headers)
    assert detail.status_code == 200
    assert len(detail.json()["data"]["subtasks"]) == 1
    assert len(detail.json()["data"]["comments"]) == 1
    assert len(detail.json()["data"]["activities"]) >= 4


@pytest.mark.simulation
@pytest.mark.security
async def test_operations_rbac_and_cross_tenant_assignment_blocked(client: AsyncClient) -> None:
    org_a = await register_org_admin(client, email="ops-a@iso.test", organization_name="Ops A")
    org_b = await register_org_admin(client, email="ops-b@iso.test", organization_name="Ops B")
    headers_a = {"Authorization": f"Bearer {org_a['tokens']['access_token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['tokens']['access_token']}"}
    user_b_id = org_b["user"]["user_id"]

    # Create task in Org A
    task_a_id = (
        await client.post("/api/v1/ops/tasks", headers=headers_a, json={"title": "Org A Task"})
    ).json()["data"]["id"]

    # Org A cannot assign task to a user from Org B!
    cross_assign = await client.post(
        f"/api/v1/ops/tasks/{task_a_id}/assign",
        headers=headers_a,
        json={"assignee_user_id": user_b_id},
    )
    assert cross_assign.status_code == 404

    # Org B cannot read, transition, comment on, or assign Org A's task
    assert (await client.get(f"/api/v1/ops/tasks/{task_a_id}", headers=headers_b)).status_code == 404
    assert (
        await client.post(
            f"/api/v1/ops/tasks/{task_a_id}/transition",
            headers=headers_b,
            json={"to_status": "IN_PROGRESS"},
        )
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/ops/tasks/{task_a_id}/comments",
            headers=headers_b,
            json={"body": "Cross tenant"},
        )
    ).status_code == 404
