"""Unit, security, guardrail, and provider tests for Module 5 (AI Agent Engine & Multi-Agent)."""

from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient

from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.modules.agents.providers import LLMRequest, LLMResponse, PlannedToolCall
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


class _AlwaysToolCallProvider:
    provider_key = "simulation"
    is_simulation = True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            text="Requesting another tool call",
            provider="simulation",
            model_name="loop-test",
            execution_mode="SIMULATION",
            tool_calls=[PlannedToolCall(tool_name="ops_list_tasks", arguments={"limit": 2})],
        )


class _SlowTimeoutProvider:
    provider_key = "simulation"
    is_simulation = True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        await asyncio.sleep(2.5)
        return LLMResponse(
            text="Too late",
            provider="simulation",
            model_name="slow-test",
            execution_mode="SIMULATION",
        )


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_missing_gemini_credentials_fails_actionably_without_silent_fallback(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="agent-gemini@acme.test")
    headers = _auth_headers(admin)

    create = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={
            "name": "Gemini Agent Without Key",
            "provider": "gemini",
            "model_name": "gemini-2.5-flash",
            "allowed_tools": [],
        },
    )
    assert create.status_code == 201, create.text
    agent_id = create.json()["data"]["id"]

    run_resp = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "Summarize operations"},
    )
    assert run_resp.status_code == 422
    body = run_resp.json()
    assert "GEMINI_API_KEY" in body["detail"]

    # Confirm failure was logged honestly as FAILED / UNCONFIGURED (never faked as simulation)
    execs = await client.get(f"/api/v1/agents/executions?agent_id={agent_id}", headers=headers)
    assert execs.status_code == 200
    assert execs.json()["data"][0]["status"] == "FAILED"
    assert execs.json()["data"][0]["execution_mode"] == "UNCONFIGURED"


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_unregistered_tool_and_invalid_provider_rejected(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="agent-tools@acme.test")
    headers = _auth_headers(admin)

    bad_provider = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={"name": "Bad Provider", "provider": "openai_fake"},
    )
    assert bad_provider.status_code == 422

    bad_tool = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={"name": "Shell Tool Attempt", "provider": "simulation", "allowed_tools": ["run_bash"]},
    )
    assert bad_tool.status_code == 422
    assert "not registered" in bad_tool.json()["detail"].lower()


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_simulation_structured_output_tool_validation_and_approval_gate(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="agent-sim@acme.test")
    headers = _auth_headers(admin)

    # Create agent allowing both read-only and sensitive write tool
    created = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={
            "name": "Ops Assistant",
            "provider": "simulation",
            "allowed_tools": ["crm_search_companies", "ops_create_followup_task"],
            "output_schema_name": "generic_answer",
        },
    )
    assert created.status_code == 201
    agent_id = created.json()["data"]["id"]

    # 1. Valid structured output + authorized read-only tool
    ok_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "List our CRM companies for executive review"},
    )
    assert ok_run.status_code == 201, ok_run.text
    ok_data = ok_run.json()["data"]
    assert ok_data["status"] == "COMPLETED"
    assert ok_data["execution_mode"] == "SIMULATION"
    assert ok_data["tool_calls_used"] == 1
    assert ok_data["structured_output_json"]["confidence"] in {"LOW", "MEDIUM", "HIGH"}

    # 2. Sensitive write tool blocked by human approval gate
    approval_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={
            "input_text": '[CALL_TOOL:ops_create_followup_task {"title": "Call VIP", "priority": "HIGH"}]'
        },
    )
    assert approval_run.status_code == 201
    appr_data = approval_run.json()["data"]
    assert appr_data["status"] == "BLOCKED_APPROVAL_REQUIRED"
    assert any(s["step_type"] == "APPROVAL_GATE" for s in appr_data["steps"])

    # 3. Invalid tool arguments rejected cleanly
    invalid_args_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": '[CALL_TOOL:crm_search_companies {"limit": 9999}]'},
    )
    assert invalid_args_run.status_code == 201
    assert invalid_args_run.json()["data"]["status"] == "FAILED"
    assert "Invalid parameters" in invalid_args_run.json()["data"]["error_message"]

    # 4. Unregistered tool directive denied at runtime
    unreg_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "[CALL_TOOL:exec_python {}]"},
    )
    assert unreg_run.status_code == 201
    assert unreg_run.json()["data"]["status"] == "FAILED"
    assert "Unregistered tool" in unreg_run.json()["data"]["error_message"]


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_guardrails_max_tool_calls_max_rounds_and_timeout(
    client: AsyncClient, test_app
) -> None:
    admin = await register_org_admin(client, email="agent-limits@acme.test")
    headers = _auth_headers(admin)
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]

    # Agent with max_tool_calls=1, max_rounds=3
    a1 = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={
            "name": "Tight Tool Cap Agent",
            "allowed_tools": ["ops_list_tasks"],
            "max_rounds": 4,
            "max_tool_calls": 1,
            "timeout_seconds": 5,
        },
    )
    agent1_id = a1.json()["data"]["id"]

    # Agent with max_rounds=2, max_tool_calls=5
    a2 = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={
            "name": "Tight Rounds Cap Agent",
            "allowed_tools": ["ops_list_tasks"],
            "max_rounds": 2,
            "max_tool_calls": 5,
            "timeout_seconds": 5,
        },
    )
    agent2_id = a2.json()["data"]["id"]

    # Agent with timeout_seconds=1
    a3 = await client.post(
        "/api/v1/agents",
        headers=headers,
        json={
            "name": "Fast Timeout Agent",
            "allowed_tools": [],
            "max_rounds": 2,
            "max_tool_calls": 1,
            "timeout_seconds": 1,
        },
    )
    agent3_id = a3.json()["data"]["id"]

    ctx = AuthContext(
        user_id=user_id,
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=org_id,
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="req-guardrail-test",
    )

    async with test_app.state.db_manager.session_factory() as db:
        res_tool_cap = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=agent1_id,
            payload=AgentRunRequest(input_text="Loop tool calls"),
            settings=test_app.state.settings,
            provider_override=_AlwaysToolCallProvider(),
        )
        assert res_tool_cap.status == "FAILED"
        assert "Tool call limit exceeded" in (res_tool_cap.error_message or "")

        res_round_cap = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=agent2_id,
            payload=AgentRunRequest(input_text="Loop rounds"),
            settings=test_app.state.settings,
            provider_override=_AlwaysToolCallProvider(),
        )
        assert res_round_cap.status == "FAILED"
        assert "Maximum execution rounds exceeded" in (res_round_cap.error_message or "")

        res_timeout = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=agent3_id,
            payload=AgentRunRequest(input_text="Trigger timeout"),
            settings=test_app.state.settings,
            provider_override=_SlowTimeoutProvider(),
        )
        assert res_timeout.status == "TIMED_OUT"
        assert "timed out" in (res_timeout.error_message or "").lower()


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_agent_cross_tenant_isolation_and_multi_agent_safety(client: AsyncClient) -> None:
    org_a = await register_org_admin(client, email="agent-a@orga.test", organization_name="Org A")
    org_b = await register_org_admin(client, email="agent-b@orgb.test", organization_name="Org B")
    h_a = _auth_headers(org_a)
    h_b = _auth_headers(org_b)

    coord = (
        await client.post(
            "/api/v1/agents",
            headers=h_a,
            json={"name": "Coord A", "role_type": "COORDINATOR", "allowed_tools": []},
        )
    ).json()["data"]
    spec = (
        await client.post(
            "/api/v1/agents",
            headers=h_a,
            json={"name": "Spec A", "role_type": "SPECIALIST", "allowed_tools": ["ops_list_tasks"]},
        )
    ).json()["data"]

    # Org B cannot view or run Org A's agent
    cross_get = await client.get(f"/api/v1/agents/{coord['id']}", headers=h_b)
    assert cross_get.status_code == 404

    # Sensitive destructive request blocked for human approval
    blocked = await client.post(
        "/api/v1/agents/multi-run",
        headers=h_a,
        json={
            "coordinator_agent_id": coord["id"],
            "specialist_agent_ids": [spec["id"]],
            "task_input": "Please delete all customer records and deploy to production immediately.",
            "max_delegations": 2,
        },
    )
    assert blocked.status_code == 201
    bdata = blocked.json()["data"]
    assert bdata["status"] == "BLOCKED_APPROVAL_REQUIRED"
    assert bdata["delegations_used"] == 0
    assert len(bdata["final_result_json"]["blocked_actions"]) >= 1
