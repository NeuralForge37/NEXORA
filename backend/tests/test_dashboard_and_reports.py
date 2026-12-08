"""Tests for Module 1 (Executive Dashboard) and Module 25 (Business Reporting & Analytics)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


@pytest.mark.simulation
async def test_dashboard_empty_state_and_accurate_live_aggregates(client: AsyncClient) -> None:
    admin = await register_org_admin(client, email="dash@nexora.test", organization_name="Dash Org")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}

    # Empty state honesty
    empty = await client.get("/api/v1/dashboard/summary", headers=headers)
    assert empty.status_code == 200
    edata = empty.json()["data"]
    assert edata["crm"]["total_companies"] == 0
    assert edata["crm"]["pipeline_value"] == "0.00"
    assert edata["crm"]["win_rate_pct"] is None
    assert edata["period_comparison"]["available"] is False

    # Populate real records
    comp = (
        await client.post("/api/v1/crm/companies", headers=headers, json={"name": "Helios Corp"})
    ).json()["data"]
    await client.post(
        "/api/v1/crm/contacts",
        headers=headers,
        json={"first_name": "Sam", "last_name": "Lee", "email": "sam@helios.test", "company_id": comp["id"]},
    )
    await client.post(
        "/api/v1/crm/leads",
        headers=headers,
        json={"full_name": "Lead One", "source": "web", "email": "l1@helios.test"},
    )
    opp_open = (
        await client.post(
            "/api/v1/crm/opportunities",
            headers=headers,
            json={"title": "Open Deal", "company_id": comp["id"], "amount": "15000.50", "probability": 50},
        )
    ).json()["data"]
    opp_won = (
        await client.post(
            "/api/v1/crm/opportunities",
            headers=headers,
            json={"title": "Won Deal", "company_id": comp["id"], "stage": "PROPOSAL", "amount": "10000.00"},
        )
    ).json()["data"]
    await client.post(
        f"/api/v1/crm/opportunities/{opp_won['id']}/stage",
        headers=headers,
        json={"stage": "CLOSED_WON"},
    )

    past = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    await client.post(
        "/api/v1/ops/tasks",
        headers=headers,
        json={"title": "Overdue Task", "priority": "URGENT", "due_at": past},
    )
    t_done = (
        await client.post("/api/v1/ops/tasks", headers=headers, json={"title": "Done Task"})
    ).json()["data"]
    await client.post(
        f"/api/v1/ops/tasks/{t_done['id']}/transition", headers=headers, json={"to_status": "IN_PROGRESS"}
    )
    await client.post(
        f"/api/v1/ops/tasks/{t_done['id']}/transition", headers=headers, json={"to_status": "DONE"}
    )

    # Verify exact dashboard numbers
    live = await client.get("/api/v1/dashboard/summary", headers=headers)
    assert live.status_code == 200
    d = live.json()["data"]
    assert d["crm"]["active_companies"] == 1
    assert d["crm"]["total_contacts"] == 1
    assert d["crm"]["new_leads"] == 1
    assert d["crm"]["open_opportunities"] == 1
    assert d["crm"]["pipeline_value"] == "15000.50"
    assert d["crm"]["won_opportunities"] == 1
    assert d["crm"]["won_value"] == "10000.00"
    assert d["crm"]["win_rate_pct"] == 100.0
    assert d["operations"]["total_tasks"] == 2
    assert d["operations"]["open_tasks"] == 1
    assert d["operations"]["completed_tasks"] == 1
    assert d["operations"]["overdue_tasks"] == 1
    assert opp_open["id"] is not None

    # Verify all 5 reports + date validation + CSV export
    for rkey in [
        "sales-pipeline",
        "lead-conversion",
        "accounts",
        "task-performance",
        "operational-summary",
    ]:
        r = await client.get(f"/api/v1/reports/{rkey}", headers=headers)
        assert r.status_code == 200
        body = r.json()["data"]
        assert body["report_key"] == rkey
        assert len(body["unavailable_metrics"]) >= 1

    # Sales pipeline weighted value check: 15000.50*50% + 10000.00*100% = 17500.25
    sp = (await client.get("/api/v1/reports/sales-pipeline", headers=headers)).json()["data"]
    assert sp["summary"]["total_value"] == "25000.50"
    assert sp["summary"]["weighted_pipeline_value"] == "17500.25"

    # Invalid date range rejected with 422
    bad_dates = await client.get(
        "/api/v1/reports/sales-pipeline?date_from=2026-12-10&date_to=2026-12-01", headers=headers
    )
    assert bad_dates.status_code == 422

    too_wide = await client.get(
        "/api/v1/reports/sales-pipeline?date_from=2024-01-01&date_to=2026-12-01", headers=headers
    )
    assert too_wide.status_code == 422

    # CSV export works and creates audit log
    csv_exp = await client.get("/api/v1/reports/sales-pipeline/export", headers=headers)
    assert csv_exp.status_code == 200
    assert "weighted_value" in csv_exp.text
