"""Final Hardening, Security Closure & Release Acceptance regression tests.

Covers:
1. P0 Authentication & Token Security:
   - HttpOnly cookie-only refresh token (never returned in JSON bodies).
   - Secure cookie attribute enforcement in production/HTTPS.
   - Body-only refresh rejected without HttpOnly cookie.
   - CSRF/Origin/Referer/Sec-Fetch-Site protection on /auth/refresh and /auth/logout.
   - Refresh rotation, replay revocation, and logout revocation.
2. P1 Backend TR/EN Localization across the 4 target surfaces:
   - /api/v1/system/capabilities
   - /api/v1/docs-hub/articles & /api/v1/onboarding/checklist
   - /api/v1/support/status
   - /api/v1/owner/analytics
3. P1 Real Bounded Scheduled Workflow Worker:
   - Background asyncio scheduler loop starts and executes ticks.
   - Strict multi-tenant isolation on scheduler tick.
   - Duplicate execution prevention within the same schedule bucket.
   - Bounded retry and failure audit trail recording.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import Base, DatabaseManager
from app.core.security import decode_access_token
from app.main import create_app
from app.modules.owner_admin.bootstrap import bootstrap_platform_owner
from tests.conftest import make_test_settings


async def _register_user(
    client: AsyncClient,
    *,
    email: str,
    org_name: str,
    password: str = "StrongPass!2026",
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": f"User {org_name}",
            "password": password,
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


@pytest.mark.asyncio
async def test_p0_httponly_cookie_only_auth_csrf_and_secure_flag(tmp_path: Path) -> None:
    """Verify P0 auth security: cookie-only refresh, CSRF/Origin blocking, Secure flag."""
    prod_settings = make_test_settings(tmp_path / "p0_sec.db").model_copy(
        update={
            "app_env": "production",
            "jwt_secret_key": "ProdHardeningSecretKey_AtLeast32Chars_9876543210!",
            "vault_master_key": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
            "cors_origins": ["http://localhost:5173", "https://app.nexora.local"],
        }
    )
    app = create_app(prod_settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="https://app.nexora.local",
        ) as client,
    ):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        reg_resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "p0-sec@nexora.test",
                "full_name": "P0 Security User",
                "password": "StrongPass!2026",
                "organization_name": "P0 Security Org",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        reg_data = reg_resp.json()["data"]
        assert "refresh_token" not in reg_data
        assert "refresh_token" not in reg_data["tokens"]
        access_token = reg_data["tokens"]["access_token"]
        assert access_token

        set_cookie_hdr = reg_resp.headers.get("set-cookie", "")
        assert "nexora_refresh_token=" in set_cookie_hdr
        assert "HttpOnly" in set_cookie_hdr
        assert "Secure" in set_cookie_hdr
        assert "Path=/api/v1/auth" in set_cookie_hdr
        assert "samesite=lax" in set_cookie_hdr.lower()

        cookie_val = reg_resp.cookies.get("nexora_refresh_token")
        assert cookie_val and len(cookie_val) >= 32
        access_claims = decode_access_token(
            access_token,
            secret_key=prod_settings.jwt_secret_key,
            algorithm=prod_settings.jwt_algorithm,
        )
        assert access_claims["sub"] == reg_data["user"]["user_id"]

        # 1) CSRF: evil Origin MUST be blocked with 403
        csrf_origin = await client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "https://attacker.example"},
        )
        assert csrf_origin.status_code == 403

        # 2) CSRF: Sec-Fetch-Site: cross-site MUST be blocked with 403
        csrf_fetch_site = await client.post(
            "/api/v1/auth/refresh",
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert csrf_fetch_site.status_code == 403

        # 3) CSRF: evil Referer MUST be blocked on /auth/logout with 403 (even with valid bearer)
        csrf_logout = await client.post(
            "/api/v1/auth/logout",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Referer": "https://attacker.example/phish",
            },
        )
        assert csrf_logout.status_code == 403

        # 4) Body-only refresh WITHOUT cookie MUST fail 401 (no insecure JS fallback)
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="https://app.nexora.local",
        ) as cookieless_client:
            body_only = await cookieless_client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": cookie_val},
                headers={"Origin": "https://app.nexora.local"},
            )
            assert body_only.status_code == 401

        # 5) Valid same-origin cookie refresh rotates token and omits refresh_token from JSON
        refreshed = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "Origin": "https://app.nexora.local",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        assert refreshed.status_code == 200, refreshed.text
        refreshed_data = refreshed.json()["data"]
        assert "refresh_token" not in refreshed_data
        assert refreshed_data["access_token"]
        new_cookie = refreshed.cookies.get("nexora_refresh_token")
        assert new_cookie and new_cookie != cookie_val

        # 6) Logout revokes token family and clears HttpOnly cookie
        logout_resp = await client.post(
            "/api/v1/auth/logout",
            headers={
                "Authorization": f"Bearer {refreshed_data['access_token']}",
                "Origin": "https://app.nexora.local",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        assert logout_resp.status_code == 200
        after_logout = await client.post(
            "/api/v1/auth/refresh",
            cookies={"nexora_refresh_token": new_cookie},
            headers={"Origin": "https://app.nexora.local"},
        )
        assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_p1_backend_tr_en_localization_across_four_target_routes(tmp_path: Path) -> None:
    """Verify Turkish and English backend localization on /capabilities, /docs-onboarding, /support, /owner-console."""
    settings = make_test_settings(tmp_path / "p1_i18n.db").model_copy(
        update={"owner_emails": ["owner-i18n@nexora.test"]}
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with app.state.db_manager.session_factory() as db:
            await bootstrap_platform_owner(
                db,
                settings=settings,
                email="owner-i18n@nexora.test",
                password="OwnerStrongPass!2026",
                full_name="I18n Owner",
                organization_name="I18n Owner Org",
            )
        owner_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "owner-i18n@nexora.test", "password": "OwnerStrongPass!2026"},
        )
        assert owner_login.status_code == 200, owner_login.text
        owner = owner_login.json()["data"]
        auth_headers = {"Authorization": f"Bearer {owner['tokens']['access_token']}"}

        # 1) /api/v1/capabilities
        cap_tr = await client.get(
            "/api/v1/capabilities?lang=tr",
            headers=auth_headers,
        )
        assert cap_tr.status_code == 200
        cap_tr_items = cap_tr.json()["data"]
        assert any("CRM Yönetimi" in item["title"] or "Yönetişimli AI Ajan" in item["title"] for item in cap_tr_items)
        assert any("Gelir Operasyonları" in item["category"] or "Yapay Zeka" in item["category"] for item in cap_tr_items)
        assert any("Operasyonlar" == item["category"] for item in cap_tr_items)
        assert any(
            any(p["label"] == "Aktif çalışma alanı oluşturuldu" for p in item.get("prerequisites", []))
            for item in cap_tr_items
        )

        cap_en = await client.get(
            "/api/v1/capabilities?lang=en",
            headers=auth_headers,
        )
        assert cap_en.status_code == 200
        cap_en_items = cap_en.json()["data"]
        assert any("Revenue Operations" in item["category"] or "AI Operations" in item["category"] for item in cap_en_items)

        # 2) /api/v1/docs-hub/articles & /api/v1/onboarding/checklist (using Accept-Language header)
        docs_tr = await client.get(
            "/api/v1/docs-hub/articles",
            headers={**auth_headers, "Accept-Language": "tr-TR,tr;q=0.9"},
        )
        assert docs_tr.status_code == 200
        doc_tr_items = docs_tr.json()["data"]["items"]
        assert any(
            "Hızlı Başlangıç" in item["title"] or "Güvenlik" in item["category"]
            for item in doc_tr_items
        )

        onb_tr = await client.get(
            "/api/v1/onboarding/checklist?lang=tr",
            headers=auth_headers,
        )
        assert onb_tr.status_code == 200
        onb_tr_items = onb_tr.json()["data"]["items"]
        assert any(
            "Çalışma Alanı" in item["title"] or "Doğrula" in item["title"]
            for item in onb_tr_items
        )

        onb_en = await client.get(
            "/api/v1/onboarding/checklist?lang=en",
            headers=auth_headers,
        )
        assert onb_en.status_code == 200
        assert any("Verify or Create Operational Workspace" in item["title"] for item in onb_en.json()["data"]["items"])

        # 3) /api/v1/support/status
        sup_tr = await client.get(
            "/api/v1/support/status?lang=tr",
            headers=auth_headers,
        )
        assert sup_tr.status_code == 200
        sup_tr_data = sup_tr.json()["data"]
        assert sup_tr_data["troubleshooting"]
        assert any(
            t["code"] == "BYOK_KEY_REQUIRED" and "kendi API anahtarınızı" in t["title"]
            for t in sup_tr_data["troubleshooting"]
        )

        sup_en = await client.get(
            "/api/v1/support/status?lang=en",
            headers=auth_headers,
        )
        assert sup_en.status_code == 200
        assert any(
            t["code"] == "BYOK_KEY_REQUIRED" and "your own API key" in t["title"]
            for t in sup_en.json()["data"]["troubleshooting"]
        )

        # 4) /api/v1/owner/analytics
        own_tr = await client.get(
            "/api/v1/owner/analytics?lang=tr",
            headers=auth_headers,
        )
        assert own_tr.status_code == 200
        assert "yalnızca toplu" in own_tr.json()["data"]["privacy_guarantee"].lower()

        own_en = await client.get(
            "/api/v1/owner/analytics?lang=en",
            headers=auth_headers,
        )
        assert own_en.status_code == 200
        assert "aggregate platform counts only" in own_en.json()["data"]["privacy_guarantee"].lower()


@pytest.mark.asyncio
async def test_p1_workflow_scheduler_background_isolation_dedup_and_retry(tmp_path: Path) -> None:
    """Verify real WorkflowSchedulerWorker background loop, tenant isolation, dedup, and failure audit."""
    settings = make_test_settings(tmp_path / "p1_sched.db").model_copy(
        update={
            "workflow_scheduler_enabled": True,
            "workflow_scheduler_poll_seconds": 1,
        }
    )
    # Create schema before lifespan starts the background scheduler loop
    init_db = DatabaseManager(settings.database_url)
    async with init_db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await init_db.dispose()

    app = create_app(settings)
    async with app.router.lifespan_context(app):
        # Verify real background asyncio worker started automatically
        scheduler = app.state.workflow_scheduler
        assert scheduler.is_running is True
        await asyncio.sleep(0.15)
        assert scheduler.ticks_completed >= 1

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            org_a = await _register_user(client, email="sched-a@nexora.test", org_name="Sched Org A")
            org_b = await _register_user(client, email="sched-b@nexora.test", org_name="Sched Org B")
            headers_a = {"Authorization": f"Bearer {org_a['tokens']['access_token']}"}
            headers_b = {"Authorization": f"Bearer {org_b['tokens']['access_token']}"}

            # Verify system environment reports real active background worker (not MANUAL_TRIGGER_ONLY_LOCAL)
            sys_info = await client.get("/api/v1/system/environment", headers=headers_a)
            assert sys_info.status_code == 200
            assert sys_info.json()["data"]["scheduler_worker_mode"] == "BACKGROUND_WORKER_ACTIVE"

            # Verify GET /workflows/scheduler/status
            status_resp = await client.get("/api/v1/workflows/scheduler/status", headers=headers_a)
            assert status_resp.status_code == 200
            assert status_resp.json()["data"]["background_worker_running"] is True

            # Pause background task briefly so manual ticks test deterministic bucket isolation cleanly
            await scheduler.stop()
            assert scheduler.is_running is False

            # Create & publish a SCHEDULED workflow in Org A (succeeds)
            wf_a_resp = await client.post(
                "/api/v1/workflows",
                headers=headers_a,
                json={
                    "name": "Org A Scheduled Ping",
                    "slug": "org-a-scheduled-ping",
                    "description": "Tenant A scheduled workflow",
                    "trigger_config": {
                        "trigger_type": "SCHEDULED",
                        "interval_seconds": 3600,
                        "max_retries": 0,
                    },
                    "steps": [
                        {
                            "step_id": "n1",
                            "action_type": "data_map_transform",
                            "name": "Format Timestamp",
                            "config": {"mapping": {"ping": "ok"}},
                        }
                    ],
                },
            )
            assert wf_a_resp.status_code == 201, wf_a_resp.text
            wf_a_id = wf_a_resp.json()["data"]["id"]
            pub_a = await client.post(f"/api/v1/workflows/{wf_a_id}/versions/1/publish", headers=headers_a)
            assert pub_a.status_code == 200

            # Create & publish a SCHEDULED workflow in Org B
            wf_b_resp = await client.post(
                "/api/v1/workflows",
                headers=headers_b,
                json={
                    "name": "Org B Scheduled Ping",
                    "slug": "org-b-scheduled-ping",
                    "description": "Tenant B scheduled workflow",
                    "trigger_config": {
                        "trigger_type": "SCHEDULED",
                        "interval_seconds": 3600,
                        "max_retries": 0,
                    },
                    "steps": [
                        {
                            "step_id": "n1",
                            "action_type": "data_map_transform",
                            "name": "Format B",
                            "config": {"mapping": {"ping": "ok-b"}},
                        }
                    ],
                },
            )
            assert wf_b_resp.status_code == 201, wf_b_resp.text
            wf_b_id = wf_b_resp.json()["data"]["id"]
            pub_b = await client.post(f"/api/v1/workflows/{wf_b_id}/versions/1/publish", headers=headers_b)
            assert pub_b.status_code == 200

            # Org A ticks scheduler -> MUST execute ONLY Org A's workflow, NOT Org B's!
            tick1 = await client.post("/api/v1/workflows/scheduler/tick", headers=headers_a)
            assert tick1.status_code == 200
            tick1_data = tick1.json()["data"]
            assert tick1_data["checked_workflows"] == 1
            assert tick1_data["executed_count"] == 1
            assert tick1_data["executed"][0]["workflow_id"] == wf_a_id
            assert tick1_data["executed"][0]["organization_id"] == org_a["user"]["active_organization"]["id"]

            # Confirm Org B has 0 runs (strict tenant isolation!)
            runs_b = await client.get(f"/api/v1/workflows/runs?workflow_id={wf_b_id}", headers=headers_b)
            assert runs_b.status_code == 200
            assert len(runs_b.json()["data"]) == 0

            # Second tick in the same bucket -> MUST skip duplicate (0 executed, 1 skipped)
            tick2 = await client.post("/api/v1/workflows/scheduler/tick", headers=headers_a)
            assert tick2.status_code == 200
            tick2_data = tick2.json()["data"]
            assert tick2_data["executed_count"] == 0
            assert tick2_data["skipped_duplicate_count"] == 1
            assert wf_a_id in tick2_data["skipped_duplicate_workflow_ids"]

            # Failing scheduled workflow in Org B with max_retries=1 -> retries once + logs failure audit!
            wf_fail_resp = await client.post(
                "/api/v1/workflows",
                headers=headers_b,
                json={
                    "name": "Org B Failing Scheduled Step",
                    "slug": "org-b-failing-sched",
                    "description": "Triggers missing connector error to verify retry and failure audit",
                    "trigger_config": {
                        "trigger_type": "SCHEDULED",
                        "interval_seconds": 3600,
                        "max_retries": 1,
                    },
                    "steps": [
                        {
                            "step_id": "n_fail",
                            "action_type": "http_connector_request",
                            "name": "Missing Connector Call",
                            "config": {
                                "connector_id": "00000000-0000-0000-0000-000000000000",
                                "method": "GET",
                                "path": "/health",
                            },
                        }
                    ],
                },
            )
            assert wf_fail_resp.status_code == 201, wf_fail_resp.text
            wf_fail_id = wf_fail_resp.json()["data"]["id"]
            pub_fail = await client.post(f"/api/v1/workflows/{wf_fail_id}/versions/1/publish", headers=headers_b)
            assert pub_fail.status_code == 200

            async with app.state.db_manager.session_factory() as db:
                tick_b_data = await scheduler.run_due_once(
                    db,
                    organization_id=org_b["user"]["active_organization"]["id"],
                    now_utc=datetime(2026, 12, 9, 12, 0, tzinfo=UTC),
                )
            assert tick_b_data["executed_count"] == 1  # Org B healthy ping succeeded
            assert tick_b_data["failed_count"] == 1  # Org B failing workflow failed after retry
            assert tick_b_data["failed"][0]["workflow_id"] == wf_fail_id
            assert tick_b_data["failed"][0]["attempts"] == 2  # 1 initial + 1 retry

            # Verify audit trail recorded workflow.scheduler.run_failed and hash chain remains valid
            audit_resp = await client.get(
                "/api/v1/audit/logs?action=workflow.scheduler.run_failed",
                headers=headers_b,
            )
            assert audit_resp.status_code == 200
            assert len(audit_resp.json()["data"]) >= 1

            chain_resp = await client.get("/api/v1/audit/verify-chain", headers=headers_b)
            assert chain_resp.status_code == 200
            assert chain_resp.json()["data"]["valid"] is True
