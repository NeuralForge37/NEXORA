"""Tests for Module 4 (Workspace Management)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
async def test_workspace_lifecycle_settings_members_and_activities(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="wsadmin@nexora.test", organization_name="WS Org")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}

    # Default workspace should already exist
    initial_list = await client.get("/api/v1/workspaces", headers=headers)
    assert initial_list.status_code == 200
    assert len(initial_list.json()["data"]) == 1
    assert initial_list.json()["data"][0]["slug"] == "general"

    # Create a new workspace
    create_resp = await client.post(
        "/api/v1/workspaces",
        headers=headers,
        json={
            "name": "Customer Support Ops",
            "description": "Handles support triage",
            "settings_json": {"approval_required": True},
        },
    )
    assert create_resp.status_code == 201
    ws = create_resp.json()["data"]
    ws_id = ws["id"]
    assert ws["slug"] == "customer-support-ops"
    assert ws["status"] == "ACTIVE"
    assert ws["settings_json"]["approval_required"] is True

    # Duplicate slug rejected with 409
    dup_resp = await client.post(
        "/api/v1/workspaces",
        headers=headers,
        json={"name": "Customer Support Ops"},
    )
    assert dup_resp.status_code == 409

    # Update workspace settings & status
    patch_resp = await client.patch(
        f"/api/v1/workspaces/{ws_id}",
        headers=headers,
        json={"status": "ARCHIVED", "settings_json": {"approval_required": False}},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["status"] == "ARCHIVED"
    assert patch_resp.json()["data"]["settings_json"]["approval_required"] is False

    # Add an org member to the workspace, then remove them
    mem_create = await client.post(
        "/api/v1/organizations/members",
        headers=headers,
        json={
            "email": "ops@nexora.test",
            "full_name": "Ops Teammate",
            "password": "OpsPassword123!",
            "role": "OPS_MANAGER",
        },
    )
    assert mem_create.status_code == 201
    ops_user_id = mem_create.json()["data"]["user_id"]

    ws_add = await client.post(
        f"/api/v1/workspaces/{ws_id}/members",
        headers=headers,
        json={"user_id": ops_user_id, "access_level": "EDITOR"},
    )
    assert ws_add.status_code == 201
    assert ws_add.json()["data"]["access_level"] == "EDITOR"

    ws_members = await client.get(f"/api/v1/workspaces/{ws_id}/members", headers=headers)
    assert len(ws_members.json()["data"]) == 2

    ws_remove = await client.delete(
        f"/api/v1/workspaces/{ws_id}/members/{ops_user_id}", headers=headers
    )
    assert ws_remove.status_code == 200

    # Activity feed records creation, update, add, remove
    activities = await client.get(f"/api/v1/workspaces/{ws_id}/activities", headers=headers)
    assert activities.status_code == 200
    actions = [a["action"] for a in activities.json()["data"]]
    assert "WORKSPACE_CREATED" in actions
    assert "WORKSPACE_UPDATED" in actions
    assert "WORKSPACE_MEMBER_ADDED" in actions
    assert "WORKSPACE_MEMBER_REMOVED" in actions
