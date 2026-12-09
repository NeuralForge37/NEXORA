"""Acceptance tests for Platform Owner Console Separation & Secure Bootstrap.

Verifies all backend security boundaries:
1. Normal user cannot access Owner endpoints (403).
2. Organization admin (TENANT_ADMIN) cannot gain Owner privileges (even in development or with owner_emails set).
3. Public /auth/register NEVER creates an OWNER or SUPER_ADMIN account.
4. Unauthorized / unauthenticated Owner API calls return 401/403.
5. Secure bootstrap creates Owner with Argon2id hash (never plaintext), supports login, /owner/session,
   /owner/analytics, /owner/beta-limits, HttpOnly refresh cookie rotation, and logout revocation.
6. Customer app registration, login, and dashboard remain 100% functional.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import Base
from app.main import create_app
from app.modules.auth.models import User
from app.modules.owner_admin.bootstrap import bootstrap_platform_owner
from tests.conftest import make_test_settings


@pytest.mark.asyncio
async def test_owner_console_separation_rbac_bootstrap_and_session_lifecycle(tmp_path: Path) -> None:
    """Verify strict separation between customer tenants and bootstrapped Platform Owner."""
    settings = make_test_settings(tmp_path / "owner_sep.db").model_copy(
        update={
            "app_env": "development",
            "beta_mode_enabled": False,
            # Even if an email is listed here, public registration MUST NEVER elevate to Owner!
            "owner_emails": ["spoof-owner@example.test"],
            "cors_origins": [
                "http://localhost:5173",
                "http://localhost:5174",
                "http://testserver",
            ],
        }
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # 1) Public registration with an organization admin (TENANT_ADMIN) MUST NOT receive Owner role
        reg_admin = await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Customer Corp",
                "first_name": "Alice",
                "last_name": "TenantAdmin",
                "email": "spoof-owner@example.test",
                "password": "CustomerPass!2026",
            },
        )
        assert reg_admin.status_code == 201, reg_admin.text
        admin_data = reg_admin.json()["data"]
        assert admin_data["user"]["is_platform_owner"] is False
        assert admin_data["user"]["account_tier"] != "OWNER"
        assert admin_data["user"]["active_organization"]["role"] == "TENANT_ADMIN"
        assert "owner:admin" not in admin_data["user"]["permissions"]
        admin_headers = {"Authorization": f"Bearer {admin_data['tokens']['access_token']}"}

        # Add a normal VIEWER member inside Customer Corp
        add_viewer = await client.post(
            "/api/v1/organizations/members",
            headers=admin_headers,
            json={
                "email": "viewer@example.test",
                "full_name": "Bob Viewer",
                "password": "ViewerPass!2026",
                "role": "VIEWER",
            },
        )
        assert add_viewer.status_code == 201, add_viewer.text
        viewer_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@example.test", "password": "ViewerPass!2026"},
        )
        assert viewer_login.status_code == 200
        viewer_headers = {
            "Authorization": f"Bearer {viewer_login.json()['data']['tokens']['access_token']}"
        }

        # 2) Both normal VIEWER and organization TENANT_ADMIN MUST get 403 on ALL Owner endpoints
        owner_paths = [
            "/api/v1/owner/session",
            "/api/v1/owner/analytics",
            "/api/v1/owner/beta-limits",
            "/api/v1/owner/support/reports",
        ]
        for path in owner_paths:
            r_unauth = await client.get(path)
            assert r_unauth.status_code == 401
            r_viewer = await client.get(path, headers=viewer_headers)
            assert r_viewer.status_code == 403
            r_admin = await client.get(path, headers=admin_headers)
            assert r_admin.status_code == 403

        # Customer app dashboard MUST continue working normally for Customer Corp
        dash = await client.get("/api/v1/dashboard/summary", headers=admin_headers)
        assert dash.status_code == 200

        # 3) Provision Platform Owner strictly via secure bootstrap helper (Argon2id hashed)
        raw_owner_pw = "UltraSecureOwnerPass!2026"
        async with app.state.db_manager.session_factory() as db:
            boot_res = await bootstrap_platform_owner(
                db,
                settings=settings,
                email="platform.owner@internal.test",
                password=raw_owner_pw,
                full_name="Platform Owner",
                organization_name="NEXORA Platform Ops",
                min_password_length=12,
            )
            assert boot_res["created_new"] is True
            assert boot_res["account_tier"] == "OWNER"
            assert boot_res["role"] == "SUPER_ADMIN"

            # Verify password stored as Argon2id hash (never plaintext)
            db_owner = (
                await db.execute(select(User).where(User.email == "platform.owner@internal.test"))
            ).scalar_one()
            assert db_owner.password_hash.startswith("$argon2id$")
            assert raw_owner_pw not in db_owner.password_hash
            assert db_owner.is_super_admin is True

        # 4) Owner logs in cleanly from dedicated Owner Console origin (http://localhost:5174)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as owner_client:
            login_resp = await owner_client.post(
                "/api/v1/auth/login",
                json={"email": "platform.owner@internal.test", "password": raw_owner_pw},
                headers={"Origin": "http://localhost:5174"},
            )
            assert login_resp.status_code == 200, login_resp.text
            login_data = login_resp.json()["data"]
            assert "refresh_token" not in login_data["tokens"]
            assert login_data["user"]["is_platform_owner"] is True
            owner_cookie_1 = login_resp.cookies.get("nexora_refresh_token")
            assert owner_cookie_1

            owner_headers = {"Authorization": f"Bearer {login_data['tokens']['access_token']}"}
            for path in owner_paths:
                ok_resp = await owner_client.get(path, headers=owner_headers)
                assert ok_resp.status_code == 200, f"{path}: {ok_resp.text}"

            # 5) Owner session refresh from dedicated Owner Console origin rotates HttpOnly cookie
            ref_resp = await owner_client.post(
                "/api/v1/auth/refresh",
                headers={
                    "Origin": "http://localhost:5174",
                    "Sec-Fetch-Site": "same-origin",
                },
            )
            assert ref_resp.status_code == 200, ref_resp.text
            ref_data = ref_resp.json()["data"]
            assert "refresh_token" not in ref_data
            owner_cookie_2 = ref_resp.cookies.get("nexora_refresh_token")
            assert owner_cookie_2 and owner_cookie_2 != owner_cookie_1

            # 6) Owner logout revokes refresh token; post-logout refresh MUST fail 401
            logout_resp = await owner_client.post(
                "/api/v1/auth/logout",
                headers={
                    "Authorization": f"Bearer {ref_data['access_token']}",
                    "Origin": "http://localhost:5174",
                    "Sec-Fetch-Site": "same-origin",
                },
            )
            assert logout_resp.status_code == 200

            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://testserver",
                cookies={"nexora_refresh_token": owner_cookie_2},
            ) as replay_client:
                post_logout = await replay_client.post(
                    "/api/v1/auth/refresh",
                    headers={"Origin": "http://localhost:5174"},
                )
                assert post_logout.status_code == 401
