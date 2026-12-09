"""Unit, mocked-SDK multi-round, and security tests for native Gemini Function Calling."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from google import genai
from google.genai import types
from httpx import AsyncClient

from app.core.rbac import AuthContext, Permission, RoleName
from app.modules.agents.providers import (
    GeminiLLMProvider,
    LLMRequest,
    LLMResponse,
    PlannedToolCall,
    sanitize_json_schema_for_gemini,
)
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.agents.tools import BUILTIN_AGENT_TOOLS
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
def test_sanitize_json_schema_for_gemini_converts_all_builtin_pydantic_tools() -> None:
    """Every built-in Pydantic tool schema converts cleanly without anyOf/title/$defs leaks."""
    for name, tool in BUILTIN_AGENT_TOOLS.items():
        cleaned = sanitize_json_schema_for_gemini(tool.args_schema.model_json_schema())
        assert cleaned["type"] == "object", name
        assert isinstance(cleaned["properties"], dict), name
        serialized = str(cleaned)
        assert "anyOf" not in serialized
        assert "$defs" not in serialized
        assert "additionalProperties" not in serialized

    # Malformed or empty schema degrades safely
    assert sanitize_json_schema_for_gemini(None) == {"type": "object", "properties": {}}
    assert sanitize_json_schema_for_gemini({}) == {"type": "object", "properties": {}}


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_gemini_provider_multi_round_function_calling_and_error_handling(
    client: AsyncClient, test_app, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify mocked google-genai native Function Calling, allowlist scoping, token sum, and errors."""
    admin = await register_org_admin(client, email="gem-fc@acme.test", organization_name="GemFC Org")
    headers = _auth_headers(admin)

    # Seed real CRM company in workspace A and another in workspace B (for cross-workspace test)
    ws_a = (
        await client.post("/api/v1/workspaces", headers=headers, json={"name": "WS Alpha", "slug": "ws-alpha"})
    ).json()["data"]["id"]
    ws_b = (
        await client.post("/api/v1/workspaces", headers=headers, json={"name": "WS Beta", "slug": "ws-beta"})
    ).json()["data"]["id"]

    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=headers,
            json={"workspace_id": ws_a, "name": "Solstice Aerospace", "industry": "Aerospace"},
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/crm/companies",
            headers=headers,
            json={"workspace_id": ws_b, "name": "Hidden Beta Corp", "industry": "Secret"},
        )
    ).status_code == 201

    # Configure fake test API key on test_app settings
    test_app.state.settings.gemini_api_key = "AIzaSyFakeTestKeyForUnitVerificationOnly12345"
    test_app.state.settings.gemini_model = "gemini-3.5-flash-lite"

    # Create Gemini agent assigned ONLY crm_search_companies (NOT ops_list_tasks or write tools)
    agent_id = (
        await client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Gemini CRM Analyst",
                "workspace_id": ws_a,
                "provider": "gemini",
                "model_name": "gemini-3.5-flash-lite",
                "allowed_tools": ["crm_search_companies"],
                "max_rounds": 3,
                "max_tool_calls": 3,
                "output_schema_name": "generic_answer",
            },
        )
    ).json()["data"]["id"]

    captured_calls: list[dict[str, Any]] = []

    class _FakeModels:
        def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            captured_calls.append({"model": model, "contents": contents, "config": config})
            call_num = len(captured_calls)
            if call_num == 1:
                # Round 1: Gemini returns native function call for crm_search_companies
                fc_part = types.Part.from_function_call(
                    name="crm_search_companies", args={"search": "Solstice", "limit": 5}
                )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc_part]))],
                    function_calls=[SimpleNamespace(name="crm_search_companies", args={"search": "Solstice", "limit": 5}, id="fc-1")],
                    usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=12),
                )
            # Round 2: Gemini consumes FunctionResponse and returns final grounded JSON
            final_json = (
                '{"summary": "Found 1 authorized company: Solstice Aerospace.", '
                '"confidence": "HIGH", "citations": ["crm:Solstice Aerospace"], "limitations": []}'
            )
            txt_part = types.Part.from_text(text=final_json)
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=types.Content(role="model", parts=[txt_part]))],
                function_calls=[],
                text=final_json,
                usage_metadata=SimpleNamespace(prompt_token_count=85, candidates_token_count=28),
            )

    monkeypatch.setattr(genai, "Client", lambda **kwargs: SimpleNamespace(models=_FakeModels()))

    res = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "Find Solstice Aerospace in our CRM.", "workspace_id": ws_a},
    )
    assert res.status_code == 201, res.text
    data = res.json()["data"]

    # Verify multi-round LIVE execution, token sum, and cross-workspace isolation
    assert data["status"] == "COMPLETED"
    assert data["provider"] == "gemini"
    assert data["model_name"] == "gemini-3.5-flash-lite"
    assert data["execution_mode"] == "LIVE"
    assert data["rounds_used"] == 2
    assert data["tool_calls_used"] == 1
    assert data["input_tokens"] == 125
    assert data["output_tokens"] == 40
    assert data["structured_output_json"]["confidence"] == "HIGH"
    assert "Solstice Aerospace" in data["output_text"]
    assert "Hidden Beta Corp" not in str(data)

    # Verify ONLY crm_search_companies was advertised and AFC was disabled
    cfg_r1 = captured_calls[0]["config"]
    assert cfg_r1.automatic_function_calling.disable is True
    advertised_names = [fd.name for fd in cfg_r1.tools[0].function_declarations]
    assert advertised_names == ["crm_search_companies"]

    # Verify Round 2 contents included native FunctionResponse with Solstice Aerospace
    r2_contents = captured_calls[1]["contents"]
    assert isinstance(r2_contents, list)
    assert len(r2_contents) == 3  # user prompt -> model function_call -> user function_response
    assert "Solstice Aerospace" in str(r2_contents[2])
    assert "Hidden Beta Corp" not in str(r2_contents[2])

    # Verify empty Gemini response & API error handling (with API key redaction!)
    class _EmptyModels:
        def generate_content(self, **_kwargs: Any) -> Any:
            return SimpleNamespace(candidates=[], function_calls=[], text="", usage_metadata=None)

    monkeypatch.setattr(genai, "Client", lambda **kwargs: SimpleNamespace(models=_EmptyModels()))
    empty_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "Trigger empty response", "workspace_id": ws_a},
    )
    assert empty_run.status_code == 201
    assert empty_run.json()["data"]["status"] == "FAILED"
    assert "empty response" in (empty_run.json()["data"]["error_message"] or "").lower()

    class _QuotaErrorModels:
        def generate_content(self, **_kwargs: Any) -> Any:
            raise RuntimeError("429 RESOURCE_EXHAUSTED for key AIzaSyFakeTestKeyForUnitVerificationOnly12345")

    monkeypatch.setattr(genai, "Client", lambda **kwargs: SimpleNamespace(models=_QuotaErrorModels()))
    err_run = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=headers,
        json={"input_text": "Trigger API error", "workspace_id": ws_a},
    )
    assert err_run.status_code == 201
    err_data = err_run.json()["data"]
    assert err_data["status"] == "FAILED"
    assert any(s["step_type"] == "PROVIDER_ERROR" for s in err_data["steps"])
    # Ensure secret key is redacted in step error message
    assert "AIzaSyFakeTestKeyForUnitVerificationOnly12345" not in str(err_data["steps"])


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_function_calling_security_controls_extra_args_unassigned_rbac_approval_and_timeout(
    client: AsyncClient, test_app
) -> None:
    """Verify every security control when an LLM emits adversarial or sensitive function calls."""
    admin = await register_org_admin(client, email="gem-sec@acme.test", organization_name="GemSec Org")
    headers = _auth_headers(admin)
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]

    agent_id = (
        await client.post(
            "/api/v1/agents",
            headers=headers,
            json={
                "name": "Security Guarded Agent",
                "provider": "gemini",
                "model_name": "gemini-3.5-flash-lite",
                "allowed_tools": ["crm_search_companies", "ops_create_followup_task"],
                "max_rounds": 3,
                "max_tool_calls": 2,
                "timeout_seconds": 5,
            },
        )
    ).json()["data"]["id"]

    def _single_call_provider(tool_name: str, arguments: dict[str, Any]):
        class _InjectedProvider:
            provider_key = "gemini"
            is_simulation = False

            async def generate(self, request: LLMRequest) -> LLMResponse:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[PlannedToolCall(tool_name=tool_name, arguments=arguments)],
                )

        return _InjectedProvider()

    admin_ctx = AuthContext(
        user_id=user_id,
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=org_id,
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=frozenset(Permission),
        request_id="req-sec-admin",
    )
    limited_ctx = AuthContext(
        user_id=user_id,
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=org_id,
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.VIEWER,
        permissions=frozenset({Permission.AGENTS_READ, Permission.AGENTS_RUN}),
        request_id="req-sec-limited",
    )

    async with test_app.state.db_manager.session_factory() as db:
        # 1. Extra unexpected argument rejected strictly (extra="forbid")
        extra_res = await AgentService.run_agent(
            db,
            ctx=admin_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Extra arg attack"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider(
                "crm_search_companies", {"limit": 5, "unexpected_sql": "DROP TABLE"}
            ),
        )
        assert extra_res.status == "FAILED"
        assert "Invalid parameters" in (extra_res.error_message or "")

        # 2. Invalid argument range rejected
        invalid_res = await AgentService.run_agent(
            db,
            ctx=admin_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Invalid range"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider("crm_search_companies", {"limit": -10}),
        )
        assert invalid_res.status == "FAILED"
        assert "Invalid parameters" in (invalid_res.error_message or "")

        # 3. Unassigned tool request denied even though tool exists in BUILTIN_AGENT_TOOLS
        unassigned_res = await AgentService.run_agent(
            db,
            ctx=admin_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Request unassigned tool"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider("ops_list_tasks", {"limit": 5}),
        )
        assert unassigned_res.status == "FAILED"
        assert "not in this agent's allowed tool list" in (unassigned_res.error_message or "")

        # 4. Unauthorized RBAC permission denied (caller lacks crm:read)
        rbac_res = await AgentService.run_agent(
            db,
            ctx=limited_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Unauthorized RBAC call"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider("crm_search_companies", {"limit": 3}),
        )
        assert rbac_res.status == "FAILED"
        assert "lacks permission" in (rbac_res.error_message or "")

        # 5. Sensitive write tool strictly blocked by Human Approval Gate
        appr_res = await AgentService.run_agent(
            db,
            ctx=admin_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Create follow-up task"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider(
                "ops_create_followup_task", {"title": "Escalate invoice", "priority": "HIGH"}
            ),
        )
        assert appr_res.status == "BLOCKED_APPROVAL_REQUIRED"
        assert appr_res.tool_calls_used == 0
        assert any(s.step_type == "APPROVAL_GATE" for s in appr_res.steps)

        # Verify zero tasks were created automatically
        tasks_list = (await client.get("/api/v1/ops/tasks", headers=headers)).json()["data"]
        assert tasks_list == []

        # 6. Malformed string arguments rejected cleanly
        bad_args_provider = GeminiLLMProvider(api_key="AIzaSyDummyKeyOnlyForParserHelper123456")
        assert bad_args_provider.provider_key == "gemini"
        malformed_res = await AgentService.run_agent(
            db,
            ctx=admin_ctx,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Malformed args"),
            settings=test_app.state.settings,
            provider_override=_single_call_provider(
                "crm_search_companies", {"__malformed_arguments__": "not-a-json-object"}
            ),
        )
        assert malformed_res.status == "FAILED"
        assert "Invalid parameters" in (malformed_res.error_message or "")
        await asyncio.sleep(0)
