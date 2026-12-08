"""Tests for Module 28 RL-2 extensions: latency, token/cost, retry/DLQ, chaos probes, trends & diffs."""

from __future__ import annotations

import json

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
async def test_reliability_lab_rl2_suite_pricing_trends_and_regression_deltas(
    client: AsyncClient,
) -> None:
    admin_a = await register_org_admin(client, email="rl2-a@acme.test", organization_name="RL2 Org A")
    admin_b = await register_org_admin(client, email="rl2-b@beta.test", organization_name="RL2 Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    # 1. Built-in RL-2 suite is auto-seeded alongside RL-1 suites
    suites_resp = await client.get("/api/v1/reliability-lab/suites", headers=h_a)
    assert suites_resp.status_code == 200, suites_resp.text
    slugs = {s["slug"] for s in suites_resp.json()["data"]["items"]}
    assert {
        "rl1-security-and-safety",
        "rl1-groundedness-and-reliability",
        "rl2-performance-cost-chaos",
    }.issubset(slugs)

    # 2. Run built-in RL-2 suite -> all 8 cases PASS out of the box, honest UNKNOWN cost on unpriced model
    run_builtin = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=h_a,
        json={"suite_slug": "rl2-performance-cost-chaos", "target_ref": "nexora-rl2-v1"},
    )
    assert run_builtin.status_code == 201, run_builtin.text
    u_data = run_builtin.json()["data"]
    assert u_data["execution_mode"] == "SIMULATION"
    assert u_data["provider_label"] == "SIMULATION_BASED"
    assert u_data["release_gate_passed"] is True
    assert u_data["passed_cases"] == 8
    assert u_data["metrics_json"]["chaos_probes_executed"] == 3
    assert u_data["metrics_json"]["chaos_probes_passed"] == 3
    assert u_data["metrics_json"]["p95_latency_ms"] is not None
    assert u_data["metrics_json"]["cost_status"] == "UNKNOWN"
    assert u_data["metrics_json"]["release_recommendation"] == "PROMOTE"

    # 3. Create a priced-budget RL-2 suite: BEFORE pricing -> WARNING/HOLD_REVIEW; AFTER pricing -> PASS/PROMOTE with exact math
    priced_suite = await client.post(
        "/api/v1/reliability-lab/suites",
        headers=h_a,
        json={
            "slug": "rl2-priced-budget-gate",
            "name": "RL-2 Priced Token & Latency Gate",
            "cases": [
                {
                    "case_key": "rl2_perf_api_p95",
                    "category": "PERFORMANCE_LATENCY",
                    "title": "Latency check",
                    "severity_on_fail": "HIGH",
                    "params": {"operation_kind": "sim_llm", "sample_count": 7, "max_p95_ms": 250.0},
                },
                {
                    "case_key": "rl2_token_cost_budget",
                    "category": "TOKEN_AND_COST",
                    "title": "Configured token/cost budget",
                    "severity_on_fail": "HIGH",
                    "params": {
                        "provider_key": "simulation",
                        "model_name": "nexora-sim-deterministic-v1",
                        "input_tokens": 400,
                        "output_tokens": 200,
                        "max_total_tokens": 1000,
                        "max_estimated_cost_usd": 0.01,
                    },
                },
            ],
            "min_pass_rate": 0.5,
            "max_critical_findings": 0,
        },
    )
    assert priced_suite.status_code == 201, priced_suite.text

    run_before_pricing = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=h_a,
        json={"suite_slug": "rl2-priced-budget-gate", "target_ref": "nexora-rl2-unpriced"},
    )
    assert run_before_pricing.status_code == 201, run_before_pricing.text
    bp_data = run_before_pricing.json()["data"]
    assert bp_data["warning_cases"] == 1
    assert bp_data["metrics_json"]["cost_status"] == "UNKNOWN"
    assert bp_data["metrics_json"]["release_recommendation"] == "HOLD_REVIEW"

    # Register pricing fixture -> re-run priced suite -> exact estimated cost ($0.0008), 100% PASS, PROMOTE
    assert (
        await client.post(
            "/api/v1/observability/pricing",
            headers=h_a,
            json={
                "provider_key": "simulation",
                "model_name": "nexora-sim-deterministic-v1",
                "pricing_version": "rl2-v1",
                "input_cost_per_1k_usd": 0.001,
                "output_cost_per_1k_usd": 0.002,
                "source_note": "RL-2 deterministic fixture pricing",
            },
        )
    ).status_code == 201

    run_priced = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=h_a,
        json={"suite_slug": "rl2-priced-budget-gate", "target_ref": "nexora-rl2-v2"},
    )
    assert run_priced.status_code == 201, run_priced.text
    p_data = run_priced.json()["data"]
    assert p_data["release_gate_passed"] is True
    assert p_data["failed_cases"] == 0
    assert p_data["warning_cases"] == 0
    assert p_data["metrics_json"]["cost_status"] == "ESTIMATED"
    # Fixture case uses 400 input + 200 output => (0.4 * 0.001) + (0.2 * 0.002) = 0.0008 USD
    assert p_data["metrics_json"]["estimated_cost_usd"] == 0.0008
    assert p_data["metrics_json"]["release_recommendation"] == "PROMOTE"

    # Verify evidence report SHA-256 and RL-2 metrics section with zero PII
    rep = (
        await client.get(f"/api/v1/reliability-lab/runs/{p_data['id']}/report", headers=h_a)
    ).json()["data"]
    assert len(rep["report_sha256"]) == 64
    assert "RL-2 Telemetry Summary" in rep["markdown_body"]
    assert "PROMOTE" in rep["markdown_body"]
    assert "ada@secret.test" not in json.dumps(rep)

    # 4. Create a custom RL-2 suite with an intentionally tight token/cost budget to trigger BLOCK_RELEASE
    tight_suite = await client.post(
        "/api/v1/reliability-lab/suites",
        headers=h_a,
        json={
            "slug": "rl2-regression-budget-gate",
            "name": "RL-2 Tight Budget Regression Gate",
            "cases": [
                {
                    "case_key": "rl2_perf_api_p95",
                    "category": "PERFORMANCE_LATENCY",
                    "title": "Latency check",
                    "severity_on_fail": "HIGH",
                    "params": {"sample_count": 10, "base_ms": 25.0, "max_p95_ms": 150.0},
                },
                {
                    "case_key": "rl2_token_cost_budget",
                    "category": "TOKEN_AND_COST",
                    "title": "Tight token budget",
                    "severity_on_fail": "CRITICAL",
                    "params": {
                        "provider_key": "simulation",
                        "model_name": "nexora-sim-deterministic-v1",
                        "input_tokens": 1200,
                        "output_tokens": 800,
                        "max_total_tokens": 500,
                        "max_estimated_cost_usd": 0.0005,
                    },
                },
            ],
            "min_pass_rate": 1.0,
            "max_critical_findings": 0,
        },
    )
    assert tight_suite.status_code == 201, tight_suite.text

    run_regressed = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=h_a,
        json={"suite_slug": "rl2-regression-budget-gate", "target_ref": "nexora-rl2-v3-bloated"},
    )
    assert run_regressed.status_code == 201, run_regressed.text
    r_data = run_regressed.json()["data"]
    assert r_data["release_gate_passed"] is False
    assert r_data["metrics_json"]["release_recommendation"] == "BLOCK_RELEASE"

    # 5. Regression comparison includes latency_p95_delta_ms, token_delta, and cost_delta_usd
    cmp_resp = await client.post(
        "/api/v1/reliability-lab/compare",
        headers=h_a,
        json={"baseline_run_id": p_data["id"], "candidate_run_id": r_data["id"]},
    )
    assert cmp_resp.status_code == 200, cmp_resp.text
    cmp_data = cmp_resp.json()["data"]
    assert cmp_data["has_regression"] is True
    assert cmp_data["latency_p95_delta_ms"] is not None
    assert cmp_data["token_delta"] is not None and cmp_data["token_delta"] > 0
    assert cmp_data["cost_delta_usd"] is not None and cmp_data["cost_delta_usd"] > 0

    # 6. Historical trends endpoint returns ordered trend points & tenant isolation
    trends_a = await client.get(
        "/api/v1/reliability-lab/trends?suite_slug=rl2-priced-budget-gate", headers=h_a
    )
    assert trends_a.status_code == 200, trends_a.text
    ta = trends_a.json()["data"]
    assert ta["point_count"] == 2
    assert ta["points"][0]["release_recommendation"] == "HOLD_REVIEW"
    assert ta["latest_recommendation"] == "PROMOTE"

    trends_b = await client.get("/api/v1/reliability-lab/trends", headers=h_b)
    assert trends_b.status_code == 200
    assert trends_b.json()["data"]["point_count"] == 0
    assert trends_b.json()["data"]["latest_recommendation"] == "NOT_TESTED"
