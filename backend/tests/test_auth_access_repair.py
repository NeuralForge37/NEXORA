"""P0 Auth & Account Access Repair acceptance tests (Scenarios 1-13 + 0008->0013 copy upgrade).

Covers:
1. New organization + user + default workspace registration with first_name/last_name & @gmail.com.
2. Duplicate email registration rejected (409) with atomic rollback (zero orphan orgs).
3. Login with correct password, wrong password, non-existent user, and disabled account.
4. HttpOnly cookie-only refresh rotation, logout, and post-logout refresh rejection.
5. Password reset status (honest SMTP_NOT_CONFIGURED), non-enumerating request, SHA-256 hash-only DB storage.
6. Reset token expiration rejection, single-use replay rejection, refresh session revocation, and login with new password.
7. Normal email/password auth working independently when Google OAuth is unconfigured.
8. Safe actionable 503 + correlation_id when hitting a legacy 0008 schema DB (zero raw SQL/traceback leak).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.database import Base, utcnow
from app.core.security import hash_token
from app.main import create_app
from app.modules.auth.models import (
    Organization,
    PasswordResetToken,
    RefreshToken,
    User,
    UserStatus,
)
from app.modules.auth.service import AuthService
from app.modules.workspaces.models import Workspace
from tests.conftest import make_test_settings


@pytest.mark.asyncio
async def test_p0_register_login_refresh_logout_without_google_oauth(tmp_path: Path) -> None:
    """Verify full normal @gmail.com registration, duplicate rejection, login, disabled account, refresh & logout."""
    settings = make_test_settings(tmp_path / "auth_repair_core.db").model_copy(
        update={
            "google_oauth_client_id": "",
            "google_oauth_client_secret": "",
            "cors_origins": ["http://localhost:5173", "http://testserver"],
        }
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Confirm Google OAuth is explicitly unconfigured
        g_status = await client.get("/api/v1/auth/google/status")
        assert g_status.status_code == 200
        assert g_status.json()["data"]["configured"] is False

        # 1) Register with first_name + last_name + @gmail.com email (no Google OAuth needed)
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Anatolia Ops Ltd",
                "first_name": "Deniz",
                "last_name": "Kaya",
                "email": "deniz.kaya@gmail.com",
                "password": "StrongPass!2026",
            },
        )
        assert reg.status_code == 201, reg.text
        reg_data = reg.json()["data"]
        assert "refresh_token" not in reg_data
        assert "refresh_token" not in reg_data["tokens"]
        assert reg_data["user"]["full_name"] == "Deniz Kaya"
        assert reg_data["user"]["email"] == "deniz.kaya@gmail.com"
        assert reg_data["user"]["active_organization"]["name"] == "Anatolia Ops Ltd"
        assert reg.cookies.get("nexora_refresh_token")

        # Verify default workspace created & accessible
        access_tok = reg_data["tokens"]["access_token"]
        ws_resp = await client.get(
            "/api/v1/workspaces",
            headers={"Authorization": f"Bearer {access_tok}"},
        )
        assert ws_resp.status_code == 200
        assert len(ws_resp.json()["data"]) == 1
        assert ws_resp.json()["data"][0]["slug"] == "general"

        # 2) Duplicate email registration -> 409 Conflict AND zero orphan org created
        dup = await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Orphan Org Should Not Exist",
                "first_name": "Other",
                "last_name": "User",
                "email": "DENIZ.KAYA@gmail.com",
                "password": "AnotherPass!2026",
            },
        )
        assert dup.status_code == 409
        assert "already exists" in dup.json()["detail"].lower()

        async with app.state.db_manager.session_factory() as db:
            org_count = (await db.execute(select(func.count(Organization.id)))).scalar_one()
            ws_count = (await db.execute(select(func.count(Workspace.id)))).scalar_one()
            assert org_count == 1
            assert ws_count == 1

        # 3) Wrong password & non-existent email -> safe 401
        bad_pw = await client.post(
            "/api/v1/auth/login",
            json={"email": "deniz.kaya@gmail.com", "password": "WrongPassword!99"},
        )
        assert bad_pw.status_code == 401
        assert bad_pw.json()["detail"] == "Invalid email or password."

        missing_user = await client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@gmail.com", "password": "WrongPassword!99"},
        )
        assert missing_user.status_code == 401
        assert missing_user.json()["detail"] == "Invalid email or password."

        # 4) Correct password login -> 200 + HttpOnly refresh cookie + access token
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "deniz.kaya@gmail.com", "password": "StrongPass!2026"},
        )
        assert login_resp.status_code == 200
        login_data = login_resp.json()["data"]
        assert "refresh_token" not in login_data["tokens"]
        cookie_before = login_resp.cookies.get("nexora_refresh_token")
        assert cookie_before

        # 5) Refresh cookie continuity (simulates browser reload hydration)
        ref = await client.post(
            "/api/v1/auth/refresh",
            headers={"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"},
        )
        assert ref.status_code == 200
        ref_data = ref.json()["data"]
        assert "refresh_token" not in ref_data
        cookie_after = ref.cookies.get("nexora_refresh_token")
        assert cookie_after and cookie_after != cookie_before

        # 6) Logout revokes refresh session
        logout_resp = await client.post(
            "/api/v1/auth/logout",
            headers={
                "Authorization": f"Bearer {ref_data['access_token']}",
                "Origin": "http://testserver",
                "Sec-Fetch-Site": "same-origin",
            },
        )
        assert logout_resp.status_code == 200

        # 7) Post-logout refresh token MUST be rejected (401)
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            cookies={"nexora_refresh_token": cookie_after},
        ) as replay_client:
            post_logout_ref = await replay_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://testserver"},
            )
            assert post_logout_ref.status_code == 401

        # 8) Disabled account -> clear explanation
        async with app.state.db_manager.session_factory() as db:
            user = (
                await db.execute(select(User).where(User.email == "deniz.kaya@gmail.com"))
            ).scalar_one()
            user.status = UserStatus.INACTIVE.value
            await db.commit()

        disabled_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "deniz.kaya@gmail.com", "password": "StrongPass!2026"},
        )
        assert disabled_login.status_code == 401
        assert "disabled or locked" in disabled_login.json()["detail"].lower()


@pytest.mark.asyncio
async def test_p0_password_reset_lifecycle_expiry_replay_and_session_revocation(
    tmp_path: Path,
) -> None:
    """Verify CSPRNG hashed reset token, honest SMTP status, expiry, single-use, session revocation, and new login."""
    settings = make_test_settings(tmp_path / "auth_reset.db").model_copy(
        update={"smtp_host": "", "smtp_from_email": "", "cors_origins": ["http://testserver"]}
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        # Honest SMTP status check
        status_resp = await client.get("/api/v1/auth/password-reset/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()["data"]
        assert status_data["smtp_configured"] is False
        assert status_data["delivery_mode"] == "SMTP_NOT_CONFIGURED"

        # Register user & hold an active refresh cookie
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Reset Ops Co",
                "first_name": "Ece",
                "last_name": "Demir",
                "email": "ece.demir@gmail.com",
                "password": "OldPassword!2026",
            },
        )
        assert reg.status_code == 201
        old_refresh_cookie = reg.cookies.get("nexora_refresh_token")
        assert old_refresh_cookie

        # Non-enumerating request for unknown email vs existing email returns identical safe status
        req_unknown = await client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "does-not-exist@gmail.com"},
        )
        assert req_unknown.status_code == 200
        assert req_unknown.json()["data"]["email_delivery_status"] == "SMTP_NOT_CONFIGURED"

        req_known = await client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "ece.demir@gmail.com"},
        )
        assert req_known.status_code == 200
        assert req_known.json()["data"]["email_delivery_status"] == "SMTP_NOT_CONFIGURED"
        assert req_known.json()["data"]["message"] == req_unknown.json()["data"]["message"]
        # Raw reset token MUST NEVER be leaked in HTTP response
        assert "token" not in req_known.json()["data"]

        # Verify DB stores SHA-256 hash only (64 hex chars)
        async with app.state.db_manager.session_factory() as db:
            user = (
                await db.execute(select(User).where(User.email == "ece.demir@gmail.com"))
            ).scalar_one()
            rows = list(
                (
                    await db.execute(
                        select(PasswordResetToken).where(PasswordResetToken.user_id == user.id)
                    )
                )
                .scalars()
                .all()
            )
            assert len(rows) == 1
            assert len(rows[0].token_hash) == 64

            # Issue an explicit token to test expiry & confirmation end-to-end
            expired_raw, expired_rec = await AuthService.create_password_reset_token(
                db, settings=settings, user=user, request_id="test-exp"
            )
            assert expired_rec.token_hash == hash_token(expired_raw)
            assert expired_rec.token_hash != expired_raw
            expired_rec.expires_at = utcnow() - timedelta(minutes=1)
            await db.commit()

        # 9) Expired reset token MUST be rejected
        exp_resp = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": expired_raw, "new_password": "BrandNewPass!2026"},
        )
        assert exp_resp.status_code == 422
        assert "expired" in exp_resp.json()["detail"].lower()

        # Issue fresh valid reset token
        async with app.state.db_manager.session_factory() as db:
            user = (
                await db.execute(select(User).where(User.email == "ece.demir@gmail.com"))
            ).scalar_one()
            valid_raw, _ = await AuthService.create_password_reset_token(
                db, settings=settings, user=user, request_id="test-valid"
            )

        # Confirm password reset succeeds and revokes all prior refresh tokens
        confirm_resp = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": valid_raw, "new_password": "BrandNewPass!2026"},
        )
        assert confirm_resp.status_code == 200, confirm_resp.text
        assert confirm_resp.json()["data"]["reset_completed"] is True
        assert confirm_resp.json()["data"]["revoked_sessions"] >= 1

        # 10) Reusing the same reset token MUST be rejected
        reuse_resp = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": valid_raw, "new_password": "AnotherNewPass!2026"},
        )
        assert reuse_resp.status_code == 422
        assert "already been used" in reuse_resp.json()["detail"].lower()

        # Prior refresh token cookie MUST now be revoked (401)
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            cookies={"nexora_refresh_token": old_refresh_cookie},
        ) as old_sess_client:
            old_ref = await old_sess_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://testserver"},
            )
            assert old_ref.status_code == 401

        async with app.state.db_manager.session_factory() as db:
            unrevoked = (
                await db.execute(
                    select(func.count(RefreshToken.id)).where(RefreshToken.revoked_at.is_(None))
                )
            ).scalar_one()
            assert unrevoked == 0

        # 11) Old password fails; new password succeeds
        old_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "ece.demir@gmail.com", "password": "OldPassword!2026"},
        )
        assert old_login.status_code == 401

        new_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "ece.demir@gmail.com", "password": "BrandNewPass!2026"},
        )
        assert new_login.status_code == 200
        assert new_login.json()["data"]["user"]["email"] == "ece.demir@gmail.com"


@pytest.mark.asyncio
async def test_p0_legacy_schema_drift_returns_safe_actionable_503_with_correlation_id(
    tmp_path: Path,
) -> None:
    """Verify outdated DB schema returns safe 503 Migration Required + correlation_id (no SQL leak)."""
    import sqlite3

    legacy_db = tmp_path / "legacy_0008.db"
    conn = sqlite3.connect(legacy_db)
    # Create minimal 0008-style users table missing account_tier/auth_provider
    conn.execute(
        "CREATE TABLE users ("
        "id VARCHAR(36) PRIMARY KEY, email VARCHAR(255), full_name VARCHAR(120), "
        "password_hash VARCHAR(512), status VARCHAR(32), is_super_admin BOOLEAN, "
        "created_at DATETIME, updated_at DATETIME)"
    )
    conn.commit()
    conn.close()

    settings = make_test_settings(legacy_db)
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client,
    ):
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "organization_name": "Drift Test Org",
                "first_name": "Test",
                "last_name": "User",
                "email": "drift@gmail.com",
                "password": "StrongPass!2026",
            },
        )
        assert resp.status_code == 503
        body = resp.json()
        assert body["title"] == "Database Migration Required"
        assert "pending migrations" in body["detail"].lower()
        assert body["correlation_id"]
        # Must NOT leak raw SQL or column names to end users
        assert "select users" not in body["detail"].lower()
        assert "account_tier" not in body["detail"].lower()
