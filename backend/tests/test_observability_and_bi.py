"""Tests for Module 21 (Observability), Dashboard reliability metrics, and Reliability/AI BI report."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.modules.observability.telemetry import compute_latency_stats
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.simulation
def test_latency_percentile_honesty_threshold() -> None:
    """Percentiles MUST be None/UNAVAILABLE when sample count < 5, and CALCULATED when >= 5."""
    empty = compute_latency_stats([])
    assert empty["sample_count"] == 0
    assert empty["avg_ms"] is None
    assert empty["p95_ms"] is None
    assert empty["provenance"] == "UNAVAILABLE"

    small = compute_latency_stats([10.0, 20.0, 30.0, 40.0])
    assert small["sample_count"] == 4
    assert small["avg_ms"] == 25.0
    assert small["p50_ms"] == 25.0
    assert small["p95_ms"] is None
    assert small["p99_ms"] is None
    assert small["provenance"] == "CALCULATED"

    enough = compute_latency_stats([10.0, 20.0, 30.0, 40.0, 100.0])
    assert enough["sample_count"] == 5
    assert enough["p50_ms"] == 30.0
    assert enough["p95_ms"] == 88.0
    assert enough["p99_ms"] == 97.6
    assert enough["provenance"] == "CALCULATED"


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_observability_telemetry_ai_pricing_dashboard_and_reports(
    client: AsyncClient,
) -> None:
    admin_a = await register_org_admin(client, email="obs-a@acme.test", organization_name="Obs Org A")
    admin_b = await register_org_admin(client, email="obs-b@beta.test", organization_name="Obs Org B")
    h_a = _auth_headers(admin_a)
    h_b = _auth_headers(admin_b)

    # Add VIEWER for RBAC verification
    assert (
        await client.post(
            "/api/v1/organizations/members",
            headers=h_a,
            json={
                "email": "obs-viewer@acme.test",
                "password": "StrongPassword!123",
                "full_name": "Obs Viewer",
                "role": "VIEWER",
            },
        )
    ).status_code == 201
    viewer = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "obs-viewer@acme.test", "password": "StrongPassword!123"},
        )
    ).json()["data"]
    h_viewer = _auth_headers(viewer)

    # VIEWER can read observability endpoints, cannot register pricing (403)
    assert (await client.get("/api/v1/observability/summary", headers=h_viewer)).status_code == 200
    assert (
        await client.post(
            "/api/v1/observability/pricing",
            headers=h_viewer,
            json={
                "provider_key": "simulation",
                "model_name": "nexora-sim-deterministic-v1",
                "input_cost_per_1k_usd": 0.001,
                "output_cost_per_1k_usd": 0.002,
            },
        )
    ).status_code == 403

    # 1. Create & execute a deterministic simulation AI agent to generate real measured tokens
    agent_resp = await client.post(
        "/api/v1/agents",
        headers=h_a,
        json={
            "name": "Observability Test Agent",
            "role_type": "GENERAL",
            "provider": "simulation",
            "model_name": "nexora-sim-deterministic-v1",
            "system_instructions": "Summarize operational status concisely.",
        },
    )
    assert agent_resp.status_code == 201, agent_resp.text
    agent_id = agent_resp.json()["data"]["id"]

    exec_resp = await client.post(
        f"/api/v1/agents/{agent_id}/run",
        headers=h_a,
        json={"input_text": "Provide a concise operational summary for Q4."},
    )
    assert exec_resp.status_code == 201, exec_resp.text

    # 2. Before pricing is configured, tokens are MEASURED and cost MUST be UNKNOWN
    ai_before = await client.get("/api/v1/observability/ai-usage?window_hours=24", headers=h_a)
    assert ai_before.status_code == 200, ai_before.text
    ab_data = ai_before.json()["data"]
    assert ab_data["total_executions"] >= 1
    assert ab_data["tokens"]["total_tokens"] > 0
    assert ab_data["tokens"]["provenance"] == "MEASURED"
    assert ab_data["estimated_cost"]["status"] == "UNKNOWN"
    assert ab_data["estimated_cost"]["estimated_cost_usd"] is None
    assert ab_data["estimated_cost"]["provenance"] == "UNAVAILABLE"

    # 3. Configure deterministic model pricing -> cost becomes ESTIMATED with exact formula
    pr_resp = await client.post(
        "/api/v1/observability/pricing",
        headers=h_a,
        json={
            "provider_key": "simulation",
            "model_name": "nexora-sim-deterministic-v1",
            "pricing_version": "fixture-v1",
            "input_cost_per_1k_usd": 0.001,
            "output_cost_per_1k_usd": 0.002,
            "source_note": "Unit test fixture rate",
        },
    )
    assert pr_resp.status_code == 201, pr_resp.text

    ai_after = await client.get("/api/v1/observability/ai-usage?window_hours=24", headers=h_a)
    assert ai_after.status_code == 200, ai_after.text
    aa_data = ai_after.json()["data"]
    expected_cost = round(
        (aa_data["tokens"]["input_tokens"] / 1000.0) * 0.001
        + (aa_data["tokens"]["output_tokens"] / 1000.0) * 0.002,
        6,
    )
    assert aa_data["estimated_cost"]["status"] == "ESTIMATED"
    assert aa_data["estimated_cost"]["provenance"] == "ESTIMATED"
    assert aa_data["estimated_cost"]["estimated_cost_usd"] == expected_cost

    # 4. Generate >= 5 authenticated API calls so p50/p95/p99 latency is populated honestly
    for _ in range(5):
        r = await client.get("/api/v1/observability/endpoints?window_hours=24", headers=h_a)
        assert r.status_code == 200
    ep_data = (
        await client.get("/api/v1/observability/endpoints?window_hours=24", headers=h_a)
    ).json()["data"]
    assert ep_data["total_requests"] >= 5
    assert ep_data["latency"]["p50_ms"] is not None
    assert ep_data["latency"]["p95_ms"] is not None
    assert ep_data["latency"]["provenance"] == "CALCULATED"

    # 5. Executive Dashboard wires real reliability_and_ai metrics & preserves Stage 3 keys
    dash = await client.get("/api/v1/dashboard/summary", headers=h_a)
    assert dash.status_code == 200, dash.text
    dash_data = dash.json()["data"]
    assert "crm" in dash_data and "operations" in dash_data
    rel_ai = dash_data["reliability_and_ai"]
    assert rel_ai["ai_total_executions"] >= 1
    assert rel_ai["ai_total_tokens"] == aa_data["tokens"]["total_tokens"]
    assert rel_ai["estimated_ai_cost_usd"] == expected_cost
    assert rel_ai["ai_cost_status"] == "ESTIMATED"
    assert rel_ai["metric_provenance"]["estimated_ai_cost_usd"] == "ESTIMATED"
    assert rel_ai["metric_provenance"]["open_dlq_jobs"] == "MEASURED"

    # 6. Business Reporting adds reliability-and-ai JSON & CSV export with zero fabricated ROI
    rep_json = await client.get("/api/v1/reports/reliability-and-ai", headers=h_a)
    assert rep_json.status_code == 200, rep_json.text
    rj = rep_json.json()["data"]
    assert rj["report_key"] == "reliability-and-ai"
    assert len(rj["rows"]) >= 6
    assert any("ROI" in u for u in rj["unavailable_metrics"])

    rep_csv = await client.get("/api/v1/reports/reliability-and-ai/export", headers=h_a)
    assert rep_csv.status_code == 200, rep_csv.text
    assert "ai_total_tokens" in rep_csv.text
    assert "estimated_ai_cost_usd" in rep_csv.text

    # 7. Cross-tenant isolation: Org B sees zero of Org A's pricing or AI tokens
    org_b_ai = (await client.get("/api/v1/observability/ai-usage", headers=h_b)).json()["data"]
    assert org_b_ai["total_executions"] == 0
    assert org_b_ai["tokens"]["total_tokens"] == 0
    org_b_pricing = (await client.get("/api/v1/observability/pricing", headers=h_b)).json()["data"]["items"]
    assert org_b_pricing == []
