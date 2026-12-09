"""Focused tests for Competitive Intelligence Gap Closures:
1. Multi-provider BYOK LLM adapters (OpenAI + Anthropic REST with tool calling & redaction)
2. Persistent tenant-scoped Agent Conversation Memory (multi-turn, isolation, redaction, clear)
3. Workflow Failed-Run Replay from failed step without duplicating earlier side effects
4. OpenTelemetry OTLP/JSON Trace Export (gen_ai.* conventions, privacy, tenant isolation)
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from app.modules.agents.providers import (
    AnthropicLLMProvider,
    LLMRequest,
    OpenAILLMProvider,
    ProviderExecutionError,
    ToolDeclarationSpec,
)
from app.modules.byok.service import LiveGeminiBYOKTester


async def _register(client: AsyncClient, *, email: str, org_name: str) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPass!234",
            "full_name": email.split("@")[0].title(),
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return {
        "headers": {"Authorization": f"Bearer {data['tokens']['access_token']}"},
        "org_id": data["user"]["active_organization"]["id"],
        "user": data["user"],
    }


async def _make_app(tmp_path: Any, **overrides: Any):
    from app.core.database import Base

    db_file = tmp_path / "competitive_gaps.db"
    cfg: dict[str, Any] = {
        "app_env": "test",
        "database_backend": "sqlite_dev_fallback",
        "database_url": f"sqlite+aiosqlite:///{db_file.as_posix()}",
        "jwt_secret_key": "test-only-super-long-random-jwt-secret-key-at-least-32-chars",
        "vault_master_key": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        "rate_limit_enabled": False,
        "owner_emails": ["owner@nexora.test"],
    }
    cfg.update(overrides)
    settings = Settings(**cfg)
    app = create_app(settings)
    cm = app.router.lifespan_context(app)
    await cm.__aenter__()
    async with app.state.db_manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return app, cm


@pytest.mark.simulation
async def test_openai_and_anthropic_byok_providers_tool_calling_structured_output_and_redaction(
    tmp_path,
) -> None:
    # 1. OpenAI native tool_calls + conversation_history + structured output + secret redaction
    seen_openai_payloads: list[dict[str, Any]] = []

    def _openai_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET" and "/v1/models/" in str(req.url):
            return httpx.Response(200, json={"id": "gpt-4o-mini"})
        payload = json.loads(req.content.decode("utf-8"))
        seen_openai_payloads.append(payload)
        if payload.get("tools"):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "crm_search_companies",
                                            "arguments": json.dumps({"limit": 3}),
                                        },
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 42, "completion_tokens": 11},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                {
                                    "summary": "Found 2 CRM companies.",
                                    "confidence": "HIGH",
                                    "citations": [],
                                    "limitations": [],
                                }
                            ),
                        }
                    }
                ],
                "usage": {"prompt_tokens": 55, "completion_tokens": 20},
            },
        )

    openai_secret = "sk-openai-fake-secret-9988776655"
    openai_provider = OpenAILLMProvider(
        api_key=openai_secret,
        default_model="gpt-4o-mini",
        transport=httpx.MockTransport(_openai_handler),
    )
    r_tool = await openai_provider.generate(
        LLMRequest(
            system_prompt="Ops helper",
            user_prompt="Search companies",
            model_name="gpt-4o-mini",
            conversation_history=[{"role": "user", "content": "Prior turn context"}],
            tool_declarations=[
                ToolDeclarationSpec(
                    name="crm_search_companies",
                    description="Search CRM companies",
                    parameters_json_schema={"type": "object", "properties": {"limit": {"type": "integer"}}},
                )
            ],
        )
    )
    assert r_tool.provider == "openai"
    assert r_tool.execution_mode == "LIVE"
    assert len(r_tool.tool_calls) == 1
    assert r_tool.tool_calls[0].tool_name == "crm_search_companies"
    assert r_tool.input_tokens == 42 and r_tool.output_tokens == 11
    assert any(m["content"] == "Prior turn context" for m in seen_openai_payloads[0]["messages"])

    r_struct = await openai_provider.generate(
        LLMRequest(
            system_prompt="Ops helper",
            user_prompt="Summarize",
            model_name="gpt-4o-mini",
            output_schema_name="generic_answer",
        )
    )
    assert r_struct.structured_data is not None
    assert r_struct.structured_data["confidence"] == "HIGH"

    # Error redaction check on OpenAI 401 echoing API key
    err_openai = OpenAILLMProvider(
        api_key=openai_secret,
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(401, text=f"Invalid key {openai_secret}")
        ),
    )
    with pytest.raises(ProviderExecutionError) as exc_info:
        await err_openai.generate(
            LLMRequest(system_prompt="s", user_prompt="u", model_name="gpt-4o-mini")
        )
    assert openai_secret not in exc_info.value.detail
    assert exc_info.value.status_code == 502

    # OpenAI 429 rate-limit status mapping
    rl_openai = OpenAILLMProvider(
        api_key=openai_secret,
        transport=httpx.MockTransport(lambda _r: httpx.Response(429, text="Rate limited")),
    )
    with pytest.raises(ProviderExecutionError) as rl_exc:
        await rl_openai.generate(
            LLMRequest(system_prompt="s", user_prompt="u", model_name="gpt-4o-mini")
        )
    assert rl_exc.value.status_code == 429

    # 2. Anthropic native tool_use + conversation history + token usage + redaction
    anthropic_secret = "sk-ant-api03-fake-secret-1122334455"

    def _anthropic_handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET" and "/v1/models" in str(req.url):
            return httpx.Response(200, json={"data": [{"id": "claude-3-5-haiku-latest"}]})
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "Checking tasks now."},
                    {
                        "type": "tool_use",
                        "id": "toolu_01",
                        "name": "ops_list_tasks",
                        "input": {"limit": 5},
                    },
                ],
                "usage": {"input_tokens": 35, "output_tokens": 18},
            },
        )

    anth_provider = AnthropicLLMProvider(
        api_key=anthropic_secret,
        default_model="claude-3-5-haiku-latest",
        transport=httpx.MockTransport(_anthropic_handler),
    )
    a_resp = await anth_provider.generate(
        LLMRequest(
            system_prompt="Ops assistant",
            user_prompt="List tasks",
            model_name="claude-3-5-haiku-latest",
            tool_declarations=[
                ToolDeclarationSpec(name="ops_list_tasks", description="List tasks")
            ],
        )
    )
    assert a_resp.provider == "anthropic"
    assert a_resp.tool_calls[0].tool_name == "ops_list_tasks"
    assert a_resp.input_tokens == 35 and a_resp.output_tokens == 18

    # Error redaction + 429 mapping on Anthropic provider
    err_anth = AnthropicLLMProvider(
        api_key=anthropic_secret,
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(429, text=f"Quota exceeded for {anthropic_secret}")
        ),
    )
    with pytest.raises(ProviderExecutionError) as anth_exc:
        await err_anth.generate(
            LLMRequest(system_prompt="s", user_prompt="u", model_name="claude-3-5-haiku-latest")
        )
    assert anth_exc.value.status_code == 429
    assert anthropic_secret not in anth_exc.value.detail

    # Non-generative BYOK tester verifies OpenAI & Anthropic via mock transport
    tester_o = LiveGeminiBYOKTester(transport=httpx.MockTransport(_openai_handler))
    ok_o, st_o, _ = await tester_o.test_credential(
        provider="openai", api_key=openai_secret, model_name="gpt-4o-mini"
    )
    assert ok_o is True and st_o == "VERIFIED"

    tester_a = LiveGeminiBYOKTester(transport=httpx.MockTransport(_anthropic_handler))
    ok_a, st_a, _ = await tester_a.test_credential(
        provider="anthropic", api_key=anthropic_secret, model_name="claude-3-5-haiku-latest"
    )
    assert ok_a is True and st_a == "VERIFIED"

    # 3. End-to-end API: tenant creates OpenAI & Anthropic BYOK keys (encrypted, never plaintext)
    app, cm = await _make_app(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            t1 = await _register(client, email="byok.multi@example.test", org_name="MultiLLM Org")
            c_o = await client.post(
                "/api/v1/byok/credentials",
                headers=t1["headers"],
                json={
                    "provider": "openai",
                    "label": "Team OpenAI",
                    "model_name": "gpt-4o-mini",
                    "api_key": openai_secret,
                },
            )
            assert c_o.status_code == 201, c_o.text
            assert openai_secret not in c_o.text

            c_a = await client.post(
                "/api/v1/byok/credentials",
                headers=t1["headers"],
                json={
                    "provider": "anthropic",
                    "label": "Team Claude",
                    "model_name": "claude-3-5-haiku-latest",
                    "api_key": anthropic_secret,
                },
            )
            assert c_a.status_code == 201, c_a.text
            assert anthropic_secret not in c_a.text

            # Running OpenAI or Anthropic agent without a BYOK key (in another org) fails with 422 (zero platform fallback)
            t2 = await _register(client, email="nokey@example.test", org_name="NoKey Org")
            for prov_name, mdl in [("openai", "gpt-4o-mini"), ("anthropic", "claude-3-5-haiku-latest")]:
                ag = await client.post(
                    "/api/v1/agents",
                    headers=t2["headers"],
                    json={
                        "name": f"{prov_name} Agent",
                        "role_type": "SPECIALIST",
                        "provider": prov_name,
                        "model_name": mdl,
                    },
                )
                assert ag.status_code == 201, ag.text
                run_no_key = await client.post(
                    f"/api/v1/agents/{ag.json()['data']['id']}/run",
                    headers=t2["headers"],
                    json={"input_text": "Hello"},
                )
                assert run_no_key.status_code == 422
                assert "BYOK" in run_no_key.text

            # Cross-tenant Vault isolation & real BYOK Vault decryption check
            from app.core.rbac import AuthContext, Permission, RoleName
            from app.modules.byok.service import BYOKService

            t1_ctx = AuthContext(
                user_id=t1["user"]["user_id"],
                email=t1["user"]["email"],
                full_name=t1["user"]["full_name"],
                organization_id=t1["org_id"],
                organization_name="MultiLLM Org",
                role=RoleName.TENANT_ADMIN,
                permissions=frozenset(Permission),
                request_id="req-byok-verify",
            )
            async with app.state.db_manager.session_factory() as db:
                dec_o, mdl_o, src_o = await BYOKService.resolve_provider_api_key(
                    db,
                    ctx=t1_ctx,
                    provider_name="openai",
                    settings=app.state.settings,
                    cipher=app.state.vault_cipher,
                )
                assert dec_o == openai_secret and mdl_o == "gpt-4o-mini" and src_o == "BYOK_VAULT"
                dec_a, mdl_a, src_a = await BYOKService.resolve_provider_api_key(
                    db,
                    ctx=t1_ctx,
                    provider_name="anthropic",
                    settings=app.state.settings,
                    cipher=app.state.vault_cipher,
                )
                assert (
                    dec_a == anthropic_secret
                    and mdl_a == "claude-3-5-haiku-latest"
                    and src_a == "BYOK_VAULT"
                )

            # Tenant 2 cannot touch Tenant 1's OpenAI/Anthropic credentials
            assert (
                await client.delete(
                    f"/api/v1/byok/credentials/{c_o.json()['data']['id']}",
                    headers=t2["headers"],
                )
            ).status_code == 404
            assert (
                await client.delete(
                    f"/api/v1/byok/credentials/{c_a.json()['data']['id']}",
                    headers=t2["headers"],
                )
            ).status_code == 404
    finally:
        await cm.__aexit__(None, None, None)


@pytest.mark.simulation
async def test_persistent_agent_conversation_memory_isolation_redaction_and_clear(tmp_path) -> None:
    app, cm = await _make_app(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            t_a = await _register(client, email="mem.a@example.test", org_name="Memory Org A")
            t_b = await _register(client, email="mem.b@example.test", org_name="Memory Org B")

            ag_id = (
                await client.post(
                    "/api/v1/agents",
                    headers=t_a["headers"],
                    json={"name": "Memory Ops Agent", "role_type": "GENERAL", "provider": "simulation"},
                )
            ).json()["data"]["id"]

            # Stateless run creates zero memory sessions
            stateless = await client.post(
                f"/api/v1/agents/{ag_id}/run",
                headers=t_a["headers"],
                json={"input_text": "One-off stateless query"},
            )
            assert stateless.status_code == 201
            empty_sess = await client.get(f"/api/v1/agents/{ag_id}/sessions", headers=t_a["headers"])
            assert empty_sess.status_code == 200
            assert empty_sess.json()["data"] == []

            # Turn 1 with session_id + fake secret (must be redacted!)
            leaked_tok = "sk-memory-leak-secret-999999999"
            turn1 = await client.post(
                f"/api/v1/agents/{ag_id}/run",
                headers=t_a["headers"],
                json={
                    "input_text": f"Track Acme SLA renewal with token {leaked_tok}",
                    "session_id": "ops-thread-1",
                },
            )
            assert turn1.status_code == 201, turn1.text

            # Turn 2 in same session receives prior turn context!
            turn2 = await client.post(
                f"/api/v1/agents/{ag_id}/run",
                headers=t_a["headers"],
                json={
                    "input_text": "What did we discuss in turn 1?",
                    "session_id": "ops-thread-1",
                },
            )
            assert turn2.status_code == 201, turn2.text
            out2 = turn2.json()["data"]["output_text"]
            assert "Session memory: 2 prior message(s)" in out2
            assert "Acme SLA renewal" in out2
            assert leaked_tok not in out2

            # Session inspection verifies 4 messages & zero plaintext secret
            sess_list = await client.get(f"/api/v1/agents/{ag_id}/sessions", headers=t_a["headers"])
            assert sess_list.status_code == 200
            sessions = sess_list.json()["data"]
            assert len(sessions) == 1
            assert sessions[0]["session_key"] == "ops-thread-1"
            assert sessions[0]["message_count"] == 4
            assert leaked_tok not in sess_list.text

            # Session isolation: a different session_id on the SAME agent must NOT see ops-thread-1
            other_sess = await client.post(
                f"/api/v1/agents/{ag_id}/run",
                headers=t_a["headers"],
                json={"input_text": "Separate thread check", "session_id": "ops-thread-2"},
            )
            assert other_sess.status_code == 201
            assert "Acme SLA renewal" not in other_sess.json()["data"]["output_text"]

            # RBAC negative check: VIEWER in the same org can read sessions (200) but CANNOT clear (403)
            add_v = await client.post(
                "/api/v1/organizations/members",
                headers=t_a["headers"],
                json={
                    "email": "viewer.mem@example.test",
                    "full_name": "Memory Viewer",
                    "password": "StrongPass!234",
                    "role": "VIEWER",
                },
            )
            assert add_v.status_code == 201
            v_login = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"email": "viewer.mem@example.test", "password": "StrongPass!234"},
                )
            ).json()["data"]
            v_headers = {"Authorization": f"Bearer {v_login['tokens']['access_token']}"}
            assert (await client.get(f"/api/v1/agents/{ag_id}/sessions", headers=v_headers)).status_code == 200
            assert (
                await client.delete(f"/api/v1/agents/{ag_id}/sessions/ops-thread-1", headers=v_headers)
            ).status_code == 403

            # Cross-tenant isolation: Tenant B gets 404 reading or clearing Tenant A's sessions
            cross_get = await client.get(f"/api/v1/agents/{ag_id}/sessions", headers=t_b["headers"])
            assert cross_get.status_code == 404
            cross_del = await client.delete(
                f"/api/v1/agents/{ag_id}/sessions/ops-thread-1", headers=t_b["headers"]
            )
            assert cross_del.status_code == 404

            # Authorized clear resets memory and audits
            cleared = await client.delete(
                f"/api/v1/agents/{ag_id}/sessions/ops-thread-1", headers=t_a["headers"]
            )
            assert cleared.status_code == 200
            assert cleared.json()["data"]["cleared"] is True
            assert cleared.json()["data"]["deleted_messages"] == 4

            after_clear = await client.get(f"/api/v1/agents/{ag_id}/sessions", headers=t_a["headers"])
            remaining_keys = [s["session_key"] for s in after_clear.json()["data"]]
            assert "ops-thread-1" not in remaining_keys
            assert "ops-thread-2" in remaining_keys
    finally:
        await cm.__aexit__(None, None, None)


@pytest.mark.simulation
async def test_workflow_failed_run_replay_and_otel_trace_export(tmp_path) -> None:
    app, cm = await _make_app(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            t_a = await _register(client, email="wf.a@example.test", org_name="Replay Org A")
            t_b = await _register(client, email="wf.b@example.test", org_name="Replay Org B")

            # Create 2-step workflow: Step 1 creates an Ops task; Step 2 creates a CRM company requiring valid name
            wf_resp = await client.post(
                "/api/v1/workflows",
                headers=t_a["headers"],
                json={
                    "name": "Replayable Two-Step Flow",
                    "slug": "replayable-two-step",
                    "environment_mode": "SIMULATION",
                    "trigger_config": {"trigger_type": "MANUAL"},
                    "steps": [
                        {
                            "step_id": "step_create_task",
                            "action_type": "ops_create_task",
                            "config": {"title": "{{input.task_title}}", "priority": "HIGH"},
                        },
                        {
                            "step_id": "step_create_company",
                            "action_type": "crm_create_company",
                            "config": {"name": "{{input.company_name}}", "industry": "SaaS"},
                        },
                    ],
                },
            )
            assert wf_resp.status_code == 201, wf_resp.text
            wf_id = wf_resp.json()["data"]["id"]

            pub = await client.post(
                f"/api/v1/workflows/{wf_id}/versions/1/publish", headers=t_a["headers"]
            )
            assert pub.status_code == 200

            # Run 1: Step 1 SUCCEEDS (creates 1 task), Step 2 FAILS (empty company_name fails validation)
            run1 = await client.post(
                f"/api/v1/workflows/{wf_id}/execute",
                headers=t_a["headers"],
                json={"input_payload": {"task_title": "Verify Onboarding Task", "company_name": ""}},
            )
            assert run1.status_code == 201, run1.text
            r1_data = run1.json()["data"]
            assert r1_data["status"] == "FAILED"
            assert len(r1_data["steps"]) == 2
            assert r1_data["steps"][0]["status"] == "SUCCEEDED"
            assert r1_data["steps"][1]["status"] == "FAILED"

            # Verify 1 task exists before replay
            tasks_before = (await client.get("/api/v1/ops/tasks", headers=t_a["headers"])).json()["data"]
            assert len(tasks_before) == 1

            # RBAC negative check: VIEWER in Org A CANNOT replay a failed workflow run (403)
            add_v = await client.post(
                "/api/v1/organizations/members",
                headers=t_a["headers"],
                json={
                    "email": "viewer.wf@example.test",
                    "full_name": "Workflow Viewer",
                    "password": "StrongPass!234",
                    "role": "VIEWER",
                },
            )
            assert add_v.status_code == 201
            v_tok = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"email": "viewer.wf@example.test", "password": "StrongPass!234"},
                )
            ).json()["data"]["tokens"]["access_token"]
            v_replay = await client.post(
                f"/api/v1/workflows/runs/{r1_data['id']}/replay",
                headers={"Authorization": f"Bearer {v_tok}"},
                json={"mode": "from_failed_step", "input_override": {"company_name": "Denied"}},
            )
            assert v_replay.status_code == 403

            # Cross-tenant replay blocked (404)
            cross_rep = await client.post(
                f"/api/v1/workflows/runs/{r1_data['id']}/replay",
                headers=t_b["headers"],
                json={"mode": "from_failed_step", "input_override": {"company_name": "Hijack"}},
            )
            assert cross_rep.status_code == 404

            # Replay from_failed_step with patched company_name -> executes ONLY Step 2, does NOT duplicate Step 1!
            replay = await client.post(
                f"/api/v1/workflows/runs/{r1_data['id']}/replay",
                headers=t_a["headers"],
                json={"mode": "from_failed_step", "input_override": {"company_name": "Acme Recovered Corp"}},
            )
            assert replay.status_code == 201, replay.text
            rep_data = replay.json()["data"]
            assert rep_data["status"] == "SUCCEEDED"
            assert rep_data["trigger_type"] == "REPLAY"
            assert rep_data["retry_count"] == 1
            assert len(rep_data["steps"]) == 1
            assert rep_data["steps"][0]["step_id"] == "step_create_company"
            assert "step_create_task" in rep_data["output_payload"]

            # Critical guarantee: Step 1 was NOT re-executed (still exactly 1 OpsTask!)
            tasks_after = (await client.get("/api/v1/ops/tasks", headers=t_a["headers"])).json()["data"]
            assert len(tasks_after) == 1

            # Replaying an already SUCCEEDED run is blocked with 409
            replay_ok = await client.post(
                f"/api/v1/workflows/runs/{rep_data['id']}/replay",
                headers=t_a["headers"],
                json={"mode": "from_failed_step"},
            )
            assert replay_ok.status_code == 409

            # OpenTelemetry OTLP/JSON Trace Export verification (with privacy & tenant isolation)
            ag_id = (
                await client.post(
                    "/api/v1/agents",
                    headers=t_a["headers"],
                    json={"name": "OTel Agent", "role_type": "GENERAL", "provider": "simulation"},
                )
            ).json()["data"]["id"]
            await client.post(
                f"/api/v1/agents/{ag_id}/run",
                headers=t_a["headers"],
                json={
                    "input_text": "PRIVATE_PROMPT_DO_NOT_EXPORT_OTEL sk-otel-secret-9988776655"
                },
            )

            # Unauthenticated & cross-org spoofed OTel requests rejected (401 / 403)
            assert (await client.get("/api/v1/observability/traces/otel")).status_code == 401
            assert (
                await client.get(
                    "/api/v1/observability/traces/otel",
                    headers={**t_b["headers"], "X-Organization-ID": t_a["org_id"]},
                )
            ).status_code == 403

            otel_a = await client.get("/api/v1/observability/traces/otel", headers=t_a["headers"])
            assert otel_a.status_code == 200, otel_a.text
            assert "PRIVATE_PROMPT_DO_NOT_EXPORT_OTEL" not in otel_a.text
            assert "sk-otel-secret-9988776655" not in otel_a.text
            otel_data = otel_a.json()["data"]
            assert otel_data["otlp_format"] == "opentelemetry.proto.trace.v1.TracesData"
            spans = otel_data["resourceSpans"][0]["scopeSpans"][0]["spans"]
            assert len(spans) >= 3  # agent root + child step + 2 workflow runs
            agent_span = next(s for s in spans if s["name"] == "agent.execute.simulation")
            import re

            assert re.fullmatch(r"[0-9a-f]{32}", agent_span["traceId"])
            assert re.fullmatch(r"[0-9a-f]{16}", agent_span["spanId"])
            assert agent_span["traceId"] != "0" * 32
            child_spans = [s for s in spans if s.get("parentSpanId") == agent_span["spanId"]]
            assert len(child_spans) >= 1
            assert child_spans[0]["traceId"] == agent_span["traceId"]
            attr_keys = {a["key"] for a in agent_span["attributes"]}
            assert {
                "gen_ai.system",
                "gen_ai.request.model",
                "gen_ai.usage.input_tokens",
                "gen_ai.usage.output_tokens",
                "nexora.execution_mode",
            }.issubset(attr_keys)

            # Tenant B OTel export contains ZERO spans from Tenant A
            otel_b = await client.get("/api/v1/observability/traces/otel", headers=t_b["headers"])
            assert otel_b.status_code == 200
            assert otel_b.json()["data"]["span_count"] == 0
    finally:
        await cm.__aexit__(None, None, None)
