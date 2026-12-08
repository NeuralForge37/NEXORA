"""Authentication, Argon2id password handling, refresh rotation/replay, rate limiting, and RBAC tests."""

from __future__ import annotations

import pathlib

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import Base
from app.core.security import create_access_token
from app.main import create_app
from app.modules.auth.models import User
from tests.conftest import make_test_settings, register_org_admin


@pytest.mark.simulation
@pytest.mark.security
async def test_register_login_password_hashing_and_me(test_app, client: AsyncClient) -> None:
    session = await register_org_admin(
        client,
        email="founder@nexora.test",
        password="SuperSecretPassword!99",
        full_name="Ada Lovelace",
        organization_name="Lovelace Labs",
    )
    access_token = session["tokens"]["access_token"]
    assert session["user"]["email"] == "founder@nexora.test"
    assert session["user"]["active_organization"]["role"] == "TENANT_ADMIN"

    # Verify password is NEVER stored in plaintext in DB and uses Argon2id
    async with test_app.state.db_manager.session_factory() as db:
        user = (await db.execute(select(User).where(User.email == "founder@nexora.test"))).scalar_one()
        assert user.password_hash != "SuperSecretPassword!99"
        assert user.password_hash.startswith("$argon2id$")

    # Valid login
    login_ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "founder@nexora.test", "password": "SuperSecretPassword!99"},
    )
    assert login_ok.status_code == 200

    # Invalid login (wrong password) & nonexistent email return identical generic 401
    bad_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "founder@nexora.test", "password": "WrongPassword!"},
    )
    bad_email = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@nexora.test", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401
    assert bad_email.status_code == 401
    assert bad_pw.json()["detail"] == bad_email.json()["detail"]

    # /auth/me works with valid Bearer token and rejects missing/tampered token
    me_ok = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me_ok.status_code == 200
    assert me_ok.json()["data"]["email"] == "founder@nexora.test"

    me_unauth = await client.get("/api/v1/auth/me")
    assert me_unauth.status_code == 401

    # Expired access token rejected
    expired_jwt = create_access_token(
        user_id=session["user"]["user_id"],
        organization_id=session["user"]["active_organization"]["id"],
        role="TENANT_ADMIN",
        secret_key=test_app.state.settings.jwt_secret_key,
        expires_minutes=-5,
    )
    me_expired = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_jwt}"})
    assert me_expired.status_code == 401


@pytest.mark.simulation
@pytest.mark.security
async def test_refresh_token_rotation_replay_detection_and_logout(client: AsyncClient) -> None:
    session = await register_org_admin(client, email="rotate@nexora.test")
    access_1 = session["tokens"]["access_token"]
    refresh_1 = session["tokens"]["refresh_token"]

    # Rotate refresh_1 -> refresh_2
    rot_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert rot_resp.status_code == 200
    tokens_2 = rot_resp.json()["data"]
    refresh_2 = tokens_2["refresh_token"]
    assert refresh_2 != refresh_1

    # Replay attack: reuse already-rotated refresh_1 -> MUST reject AND revoke refresh_2!
    replay_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert replay_resp.status_code == 401
    assert "reuse detected" in replay_resp.json()["detail"].lower()

    # Subsequent attempt with refresh_2 must ALSO fail because entire family was revoked
    after_replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert after_replay.status_code == 401

    # Fresh login + explicit logout revokes session
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "rotate@nexora.test", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    fresh_tokens = login_resp.json()["data"]["tokens"]

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {fresh_tokens['access_token']}"},
        json={"refresh_token": fresh_tokens["refresh_token"]},
    )
    assert logout_resp.status_code == 200
    assert logout_resp.json()["data"]["revoked_tokens"] >= 1

    post_logout_refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": fresh_tokens["refresh_token"]}
    )
    assert post_logout_refresh.status_code == 401
    assert access_1 != fresh_tokens["access_token"]


@pytest.mark.simulation
@pytest.mark.security
async def test_rbac_centralized_permissions_and_last_admin_guard(client: AsyncClient) -> None:
    admin_session = await register_org_admin(
        client, email="admin@rbac.test", organization_name="RBAC Org"
    )
    admin_headers = {"Authorization": f"Bearer {admin_session['tokens']['access_token']}"}
    admin_id = admin_session["user"]["user_id"]

    # Create a VIEWER and an AUDITOR inside the same organization
    viewer_resp = await client.post(
        "/api/v1/organizations/members",
        headers=admin_headers,
        json={
            "email": "viewer@rbac.test",
            "full_name": "Viewer User",
            "password": "ViewerPass123!",
            "role": "VIEWER",
        },
    )
    assert viewer_resp.status_code == 201
    viewer_id = viewer_resp.json()["data"]["user_id"]

    auditor_resp = await client.post(
        "/api/v1/organizations/members",
        headers=admin_headers,
        json={
            "email": "auditor@rbac.test",
            "full_name": "Auditor User",
            "password": "AuditorPass123!",
            "role": "AUDITOR",
        },
    )
    assert auditor_resp.status_code == 201

    # Admin cannot demote the last active TENANT_ADMIN
    demote_self = await client.patch(
        f"/api/v1/organizations/members/{admin_id}",
        headers=admin_headers,
        json={"role": "VIEWER"},
    )
    assert demote_self.status_code == 409

    # Login as VIEWER: allowed to read workspaces & capabilities, DENIED workspace write, vault, audit, users
    viewer_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@rbac.test", "password": "ViewerPass123!"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['data']['tokens']['access_token']}"}

    assert (await client.get("/api/v1/workspaces", headers=viewer_headers)).status_code == 200
    assert (await client.get("/api/v1/capabilities", headers=viewer_headers)).status_code == 200
    assert (
        await client.post("/api/v1/workspaces", headers=viewer_headers, json={"name": "Blocked WS"})
    ).status_code == 403
    assert (await client.get("/api/v1/vault/secrets", headers=viewer_headers)).status_code == 403
    assert (await client.get("/api/v1/audit/logs", headers=viewer_headers)).status_code == 403
    assert (await client.get("/api/v1/organizations/members", headers=viewer_headers)).status_code == 403

    # Login as AUDITOR: allowed to read & verify audit, read vault metadata, DENIED mutating vault/workspaces
    auditor_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "auditor@rbac.test", "password": "AuditorPass123!"},
    )
    auditor_headers = {"Authorization": f"Bearer {auditor_login.json()['data']['tokens']['access_token']}"}

    assert (await client.get("/api/v1/audit/logs", headers=auditor_headers)).status_code == 200
    assert (await client.get("/api/v1/audit/verify-chain", headers=auditor_headers)).status_code == 200
    assert (await client.get("/api/v1/vault/secrets", headers=auditor_headers)).status_code == 200
    assert (
        await client.post(
            "/api/v1/vault/secrets",
            headers=auditor_headers,
            json={"name": "NOPE", "provider": "gemini", "secret_value": "123456"},
        )
    ).status_code == 403

    # Admin can update viewer role to OPS_MANAGER
    promote = await client.patch(
        f"/api/v1/organizations/members/{viewer_id}",
        headers=admin_headers,
        json={"role": "OPS_MANAGER"},
    )
    assert promote.status_code == 200
    assert promote.json()["data"]["role"] == "OPS_MANAGER"


@pytest.mark.simulation
@pytest.mark.security
async def test_auth_endpoint_rate_limiting(tmp_path: pathlib.Path) -> None:
    settings = make_test_settings(
        tmp_path / "ratelimit.db",
        rate_limit_enabled=True,
        auth_rate_limit_max_requests=3,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as c:
            for i in range(3):
                r = await c.post(
                    "/api/v1/auth/login",
                    json={"email": f"u{i}@test.local", "password": "invalid"},
                )
                assert r.status_code == 401
                assert r.headers["X-RateLimit-Limit"] == "3"

            blocked = await c.post(
                "/api/v1/auth/login",
                json={"email": "u4@test.local", "password": "invalid"},
            )
            assert blocked.status_code == 429
            assert "Retry-After" in blocked.headers
