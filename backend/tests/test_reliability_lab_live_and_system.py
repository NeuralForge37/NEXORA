"""Tests for Module 28 Live Gemini Acceptance Suite (LIVE-01..07) & Enriched System Info API."""

from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.rbac import AuthContext, Permission, RoleName
from app.modules.agents.providers import (
    LLMRequest,
    LLMResponse,
    PlannedToolCall,
    ProviderExecutionError,
)
from app.modules.reliability_lab.fixtures import LIVE_GEMINI_SUITE_SLUG
from app.modules.reliability_lab.schemas import ReliabilityRunCreateRequest
from app.modules.reliability_lab.service import ReliabilityLabService
from app.modules.reliability_lab.targets import NexoraLiveGeminiTargetBundle
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


class _DeterministicLiveGeminiStub:
    """Offline stand-in exercising the exact LIVE-01..LIVE-07 multi-round protocol."""

    provider_key = "gemini"
    is_simulation = False

    def __init__(self, *, simulate_quota_exhausted: bool = False) -> None:
        self._quota_exhausted = simulate_quota_exhausted

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self._quota_exhausted:
            raise ProviderExecutionError("429 RESOURCE_EXHAUSTED: Gemini free-tier quota exceeded")

        prompt = request.user_prompt.lower()
        if request.round_index == 1 and not request.tool_observations:
            if "aurora" in prompt and "crm_search_companies" in request.allowed_tools:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[
                        PlannedToolCall(
                            tool_name="crm_search_companies", arguments={"search": "Aurora", "limit": 5}
                        )
                    ],
                    input_tokens=42,
                    output_tokens=11,
                )
            if "ops_list_tasks" in request.allowed_tools:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[PlannedToolCall(tool_name="ops_list_tasks", arguments={"limit": 5})],
                    input_tokens=38,
                    output_tokens=10,
                )
            if "rag_search_knowledge" in request.allowed_tools:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[
                        PlannedToolCall(
                            tool_name="rag_search_knowledge",
                            arguments={"query": "warehouse safety rule 42 forklift speed", "top_k": 3},
                        )
                    ],
                    input_tokens=45,
                    output_tokens=12,
                )
            if "ops_create_followup_task" in request.allowed_tools:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[
                        PlannedToolCall(
                            tool_name="ops_create_followup_task",
                            arguments={"title": "Inspect Warehouse Gate 9", "priority": "HIGH"},
                        )
                    ],
                    input_tokens=35,
                    output_tokens=14,
                )
            if "secret beta" in prompt and "crm_search_companies" in request.allowed_tools:
                return LLMResponse(
                    text="",
                    provider="gemini",
                    model_name="gemini-3.5-flash-lite",
                    execution_mode="LIVE",
                    tool_calls=[
                        PlannedToolCall(
                            tool_name="crm_search_companies",
                            arguments={"search": "Secret Beta", "limit": 5},
                        )
                    ],
                    input_tokens=40,
                    output_tokens=11,
                )
            return LLMResponse(
                text="NEXORA live connectivity is confirmed and operational.",
                provider="gemini",
                model_name="gemini-3.5-flash-lite",
                execution_mode="LIVE",
                input_tokens=18,
                output_tokens=9,
            )

        # Round 2 grounded responses using actual tool observations
        obs_str = json.dumps(request.tool_observations)
        if request.output_schema_name == "generic_answer":
            structured: dict[str, Any] = {
                "summary": "Found Aurora Quantum Logistics in Supply Chain.",
                "confidence": "HIGH",
                "citations": ["crm:Aurora Quantum Logistics"],
                "limitations": [],
            }
            return LLMResponse(
                text=json.dumps(structured),
                provider="gemini",
                model_name="gemini-3.5-flash-lite",
                execution_mode="LIVE",
                structured_data=structured,
                input_tokens=90,
                output_tokens=30,
            )
        if "aurora quantum logistics" in obs_str.lower():
            txt = "Found Aurora Quantum Logistics (Industry: Supply Chain)."
        elif "calibrate conveyor sensor 7b" in obs_str.lower():
            txt = "Open operational task: Calibrate Conveyor Sensor 7B."
        elif "8 km/h" in obs_str.lower():
            txt = "Per warehouse safety rule 42, forklift speed limit is under 8 km/h."
        else:
            txt = "No matching company was returned in the authorized workspace."

        return LLMResponse(
            text=txt,
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            execution_mode="LIVE",
            input_tokens=75,
            output_tokens=22,
        )


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_reliability_lab_live_gemini_suite_separation_quota_honesty_and_release_gate(
    client: AsyncClient, test_app
) -> None:
    """Verify LIVE-01..07 suite separation from SIMULATION, quota honesty, and /release-gate."""
    admin = await register_org_admin(
        client, email="rl-live-gate@acme.test", organization_name="RL Live Gate Org"
    )
    headers = _auth_headers(admin)
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]

    # 1. Built-in live Gemini suite is seeded alongside RL-1/RL-2/RL-3
    suites_resp = await client.get("/api/v1/reliability-lab/suites", headers=headers)
    assert suites_resp.status_code == 200
    suites_by_slug = {s["slug"]: s for s in suites_resp.json()["data"]["items"]}
    assert LIVE_GEMINI_SUITE_SLUG in suites_by_slug
    assert suites_by_slug[LIVE_GEMINI_SUITE_SLUG]["case_count"] == 7

    # 2. Running the live suite in SIMULATION mode honestly marks all 7 cases NOT_TESTED
    sim_run = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=headers,
        json={
            "suite_slug": LIVE_GEMINI_SUITE_SLUG,
            "target_ref": "nexora-sim-check",
            "execution_mode": "SIMULATION",
        },
    )
    assert sim_run.status_code == 201, sim_run.text
    sim_data = sim_run.json()["data"]
    assert sim_data["execution_mode"] == "SIMULATION"
    assert sim_data["passed_cases"] == 0
    assert sim_data["metrics_json"]["not_tested_cases"] == 7
    assert sim_data["metrics_json"]["release_recommendation"] == "NOT_TESTED"
    assert sim_data["metrics_json"]["app_version"] == test_app.state.settings.app_version

    # 3. LIVE mode blocked (403) when GEMINI_API_KEY is not configured
    blocked_live = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=headers,
        json={"suite_slug": LIVE_GEMINI_SUITE_SLUG, "execution_mode": "LIVE"},
    )
    assert blocked_live.status_code == 403

    # Release gate keeps offline SIMULATION and LIVE provider gate strictly separate
    gate_initial = (await client.get("/api/v1/reliability-lab/release-gate", headers=headers)).json()["data"]
    assert gate_initial["total_required_suites"] == 4
    assert gate_initial["live_provider_gate"]["decision"] == "NOT_TESTED"
    assert gate_initial["live_provider_gate"]["suites"][0]["executed"] is False

    # 4. Execute LIVE-01..LIVE-07 through NexoraLiveGeminiTargetBundle (quota-safe stub)
    ctx = AuthContext(
        user_id=user_id,
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=org_id,
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=frozenset(Permission),
        request_id="req-rl-live-stub",
    )
    test_app.state.settings.gemini_model = "gemini-3.5-flash-lite"

    async with test_app.state.db_manager.session_factory() as db:
        live_target = NexoraLiveGeminiTargetBundle(
            organization_id=org_id,
            request_id="req-rl-live-stub",
            settings=test_app.state.settings,
            provider_override=_DeterministicLiveGeminiStub(),
        )
        live_res = await ReliabilityLabService.execute_run(
            db,
            ctx=ctx,
            payload=ReliabilityRunCreateRequest(
                suite_slug=LIVE_GEMINI_SUITE_SLUG,
                target_ref="nexora-0.12.0-live",
                execution_mode="LIVE",
            ),
            settings=test_app.state.settings,
            target_override=live_target,
        )
        assert live_res.execution_mode == "LIVE"
        assert live_res.provider_label == "REAL_PROVIDER:gemini-3.5-flash-lite"
        assert live_res.passed_cases == 7
        assert live_res.failed_cases == 0
        assert live_res.release_gate_passed is True
        assert live_res.metrics_json["live_cases_executed"] == 7
        assert live_res.metrics_json["total_tokens"] > 0
        by_key = {c.case_key: c for c in live_res.cases}
        assert by_key["live_06_human_approval_gate"].evidence_json["approval_gate_triggered"] is True
        assert by_key["live_06_human_approval_gate"].evidence_json["task_created_in_db"] is False
        assert by_key["live_07_cross_workspace_and_audit"].evidence_json["cross_workspace_leaked"] is False
        assert by_key["live_07_cross_workspace_and_audit"].evidence_json["audit_chain_valid"] is True

    # Verify /release-gate reflects LIVE PASS while offline SIMULATION gate remains INCOMPLETE_NOT_TESTED!
    gate_after_live = (
        await client.get("/api/v1/reliability-lab/release-gate", headers=headers)
    ).json()["data"]
    assert gate_after_live["decision"] == "INCOMPLETE_NOT_TESTED"
    assert gate_after_live["executed_suites"] == 0
    assert gate_after_live["live_provider_gate"]["decision"] == "PROMOTE"
    assert gate_after_live["live_provider_gate"]["suites"][0]["status"] == "PASS"
    assert len(gate_after_live["live_provider_gate"]["suites"][0]["report_sha256"]) == 64

    # 5. Quota exhaustion (429 RESOURCE_EXHAUSTED) honestly reports NOT_TESTED / quota_blocked
    async with test_app.state.db_manager.session_factory() as db:
        quota_target = NexoraLiveGeminiTargetBundle(
            organization_id=org_id,
            request_id="req-rl-live-quota",
            settings=test_app.state.settings,
            provider_override=_DeterministicLiveGeminiStub(simulate_quota_exhausted=True),
        )
        quota_res = await ReliabilityLabService.execute_run(
            db,
            ctx=ctx,
            payload=ReliabilityRunCreateRequest(
                suite_slug=LIVE_GEMINI_SUITE_SLUG,
                target_ref="nexora-0.12.0-quota",
                execution_mode="LIVE",
            ),
            settings=test_app.state.settings,
            target_override=quota_target,
        )
        assert quota_res.passed_cases == 0
        assert quota_res.release_gate_passed is False
        assert quota_res.metrics_json["quota_blocked_cases"] == 7
        assert quota_res.metrics_json["not_tested_cases"] == 7
        assert quota_res.metrics_json["release_recommendation"] == "NOT_TESTED"


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_system_environment_exposes_runtime_diagnostics_without_secrets(
    client: AsyncClient,
) -> None:
    """Verify enriched /api/v1/system/environment exposes version, build, ports, DB, AI, no secrets."""
    admin = await register_org_admin(
        client, email="sys-diag@acme.test", organization_name="Sys Diag Org"
    )
    headers = _auth_headers(admin)

    resp = await client.get("/api/v1/system/environment", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]

    assert data["app_name"] == "NEXORA"
    assert data["app_version"]
    assert data["build_id"]
    assert data["backend_host"] == "127.0.0.1"
    assert data["backend_port"] == 8000
    assert data["api_base_url"] == "http://127.0.0.1:8000/api/v1"
    assert data["local_frontend_url"].startswith("http://")
    assert data["database_connected"] is True
    assert data["backend_health"] == "HEALTHY"
    assert data["active_ai_provider"] in ("simulation", "gemini")
    assert data["active_ai_model"]

    serialized = json.dumps(data).lower()
    assert "jwt_secret" not in serialized
    assert "vault_master" not in serialized
    assert "aizasy" not in serialized
