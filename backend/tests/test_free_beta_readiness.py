"""Comprehensive verification for Free Beta Readiness, Owner Full Access, Google OAuth PKCE,
BYOK Vault Isolation, Multi-Worker Redis Lua Rate Limiter, Usage Limits, Integrations Lifecycle,
Owner Analytics, and Support Diagnostics.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.exceptions import RateLimitError, ServiceUnavailableError
from app.core.rate_limit import RedisSlidingWindowLimiter
from app.main import create_app
from app.modules.auth.google_oauth import VerifiedGoogleIdentity
from app.modules.auth.models import OAuthLoginState
from app.modules.owner_admin.bootstrap import bootstrap_platform_owner
from app.modules.vault.models import VaultSecret, VaultSecretValue


class _StubGoogleVerifier:
    """Deterministic server-side Google OAuth verifier for zero-network security tests."""

    def __init__(self, identity: VerifiedGoogleIdentity | None = None, *, mismatch_nonce: bool = False):
        self.identity = identity
        self.mismatch_nonce = mismatch_nonce
        self.last_code_verifier: str | None = None

    async def exchange_and_verify(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        expected_nonce: str,
        settings: Settings,
    ) -> VerifiedGoogleIdentity:
        self.last_code_verifier = code_verifier
        assert len(code_verifier) >= 43
        assert redirect_uri
        assert settings.google_oauth_client_id
        ident = self.identity or VerifiedGoogleIdentity(
            sub=f"google-sub-{code}",
            email=f"{code}@beta-example.test",
            email_verified=True,
            full_name="Beta Google User",
            nonce=expected_nonce,
        )
        return VerifiedGoogleIdentity(
            sub=ident.sub,
            email=ident.email,
            email_verified=ident.email_verified,
            full_name=ident.full_name,
            nonce="wrong-nonce" if self.mismatch_nonce else expected_nonce,
        )


class _StubBYOKTester:
    """Deterministic zero-network BYOK tester that intentionally echoes key in failure to test redaction."""

    def __init__(self, *, ok: bool = True, fail_echo_key: bool = False):
        self.ok = ok
        self.fail_echo_key = fail_echo_key
        self.last_api_key: str | None = None

    async def test_credential(
        self, *, provider: str, api_key: str, model_name: str
    ) -> tuple[bool, str, str]:
        self.last_api_key = api_key
        if self.ok:
            return True, "VERIFIED", f"Verified {provider} ({model_name}) via stub tester."
        msg = f"Invalid credential {api_key} rejected by provider." if self.fail_echo_key else "Invalid key."
        return False, "INVALID_KEY", msg


async def _register_user(
    client: AsyncClient, *, email: str, org_name: str, password: str = "StrongPass!234"
) -> dict[str, Any]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": email.split("@")[0].replace(".", " ").title(),
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return {
        "headers": {"Authorization": f"Bearer {data['tokens']['access_token']}"},
        "tokens": data["tokens"],
        "user": data["user"],
        "org_id": data["user"]["active_organization"]["id"],
    }


async def _bootstrap_and_login_owner(
    app: Any,
    client: AsyncClient,
    *,
    email: str = "owner@nexora.test",
    org_name: str = "Owner HQ",
    password: str = "OwnerStrongPass!234",
) -> dict[str, Any]:
    async with app.state.db_manager.session_factory() as db:
        await bootstrap_platform_owner(
            db,
            settings=app.state.settings,
            email=email,
            password=password,
            full_name="Platform Owner",
            organization_name=org_name,
        )
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    return {
        "headers": {"Authorization": f"Bearer {data['tokens']['access_token']}"},
        "tokens": data["tokens"],
        "user": data["user"],
        "org_id": data["user"]["active_organization"]["id"],
    }


def _make_beta_settings(tmp_path: Any, **overrides: Any) -> Settings:
    db_file = tmp_path / "free_beta_test.db"
    base: dict[str, Any] = {
        "app_env": "test",
        "database_backend": "sqlite_dev_fallback",
        "database_url": f"sqlite+aiosqlite:///{db_file.as_posix()}",
        "jwt_secret_key": "test-only-super-long-random-jwt-secret-key-at-least-32-chars",
        "vault_master_key": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        "rate_limit_enabled": False,
        "google_oauth_client_id": "test-google-client-id.apps.googleusercontent.com",
        "google_oauth_client_secret": "test-google-client-secret-value",
        "google_oauth_redirect_uri": "http://localhost:5173/auth/google/callback",
        "owner_emails": ["owner@nexora.test"],
        "gemini_api_key": "AIzaSyOwnerPlatformOnlyKey0000000000000000",
    }
    base.update(overrides)
    return Settings(**base)


async def _init_app(settings: Settings):
    from app.core.database import Base

    app = create_app(settings)
    cm = app.router.lifespan_context(app)
    await cm.__aenter__()
    async with app.state.db_manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return app, cm


@pytest.mark.simulation
async def test_google_oauth_pkce_security_anti_ato_replay_and_beta_onboarding(tmp_path) -> None:
    settings = _make_beta_settings(tmp_path)
    app, cm = await _init_app(settings)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Public status must never expose client_secret
            st = await client.get("/api/v1/auth/google/status")
            assert st.status_code == 200
            st_data = st.json()["data"]
            assert st_data["configured"] is True
            assert st_data["pkce_required"] is True
            assert "test-google-client-secret-value" not in st.text

            # 2. Invalid redirect_uri blocked by allowlist
            bad_redir = await client.post(
                "/api/v1/auth/google/start",
                json={"redirect_uri": "https://evil.example.com/steal"},
            )
            assert bad_redir.status_code == 422

            # 3. Valid start returns PKCE S256 URL and stores encrypted verifier (not plaintext)
            start_resp = await client.post(
                "/api/v1/auth/google/start",
                json={"return_to": "/settings"},
            )
            assert start_resp.status_code == 200, start_resp.text
            start_data = start_resp.json()["data"]
            auth_url = start_data["authorization_url"]
            parsed = parse_qs(urlparse(auth_url).query)
            assert parsed["code_challenge_method"] == ["S256"]
            assert parsed["state"] == [start_data["state"]]
            assert "code_challenge" in parsed and len(parsed["code_challenge"][0]) >= 40
            assert "nonce" in parsed

            # Verify stored state hashes state & encrypts code_verifier
            async with app.state.db_manager.session_factory() as db:
                state_row = (await db.execute(select(OAuthLoginState))).scalars().first()
                assert state_row is not None
                assert state_row.state_hash != start_data["state"]
                assert "AES-256-GCM" in state_row.code_verifier_encrypted

            # 4. Unknown state rejected with 401
            bad_cb = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "abc12345", "state": "invalid-state-value-123456"},
            )
            assert bad_cb.status_code == 401

            # 5. Unverified email rejected with 403
            start_unv = (await client.post("/api/v1/auth/google/start", json={})).json()["data"]
            app.state.google_oauth_verifier = _StubGoogleVerifier(
                VerifiedGoogleIdentity(
                    sub="sub-unverified-1",
                    email="unverified@example.test",
                    email_verified=False,
                    full_name="Unverified User",
                    nonce="",
                )
            )
            unv_cb = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "code-unv", "state": start_unv["state"]},
            )
            assert unv_cb.status_code == 403

            # 6. Nonce mismatch rejected with 401
            start_nm = (await client.post("/api/v1/auth/google/start", json={})).json()["data"]
            app.state.google_oauth_verifier = _StubGoogleVerifier(mismatch_nonce=True)
            nm_cb = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "code-nm", "state": start_nm["state"]},
            )
            assert nm_cb.status_code == 401

            # 7. Valid callback onboards new isolated BETA user
            verifier = _StubGoogleVerifier(
                VerifiedGoogleIdentity(
                    sub="google-sub-beta-001",
                    email="beta.alice@example.test",
                    email_verified=True,
                    full_name="Beta Alice",
                    nonce="",
                )
            )
            app.state.google_oauth_verifier = verifier
            cb_ok = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "valid-auth-code", "state": start_data["state"]},
            )
            assert cb_ok.status_code == 200, cb_ok.text
            cb_data = cb_ok.json()["data"]
            assert cb_data["user"]["account_tier"] == "BETA"
            assert cb_data["user"]["auth_provider"] == "google"
            assert cb_data["user"]["email_verified"] is True
            assert cb_data["user"]["is_beta_user"] is True
            assert cb_data["user"]["is_platform_owner"] is False
            assert cb_data["return_to"] == "/settings"

            # 8. Replay of consumed state/code is strictly blocked with 401
            replay_cb = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "valid-auth-code", "state": start_data["state"]},
            )
            assert replay_cb.status_code == 401

            # 9. Returning Google user logs in seamlessly via google_sub
            start_ret = (await client.post("/api/v1/auth/google/start", json={})).json()["data"]
            cb_ret = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "returning-code", "state": start_ret["state"]},
            )
            assert cb_ret.status_code == 200
            assert cb_ret.json()["data"]["user"]["user_id"] == cb_data["user"]["user_id"]
            cb_refresh_cookie = client.cookies.get("nexora_refresh_token")
            assert cb_refresh_cookie

            # 10. Anti-ATO: existing password user email CANNOT be auto-linked via Google login
            pw_user = await _register_user(
                client, email="existing.pw@example.test", org_name="Existing Corp"
            )
            start_ato = (await client.post("/api/v1/auth/google/start", json={})).json()["data"]
            app.state.google_oauth_verifier = _StubGoogleVerifier(
                VerifiedGoogleIdentity(
                    sub="google-sub-attacker-attempt",
                    email="existing.pw@example.test",
                    email_verified=True,
                    full_name="Existing PW",
                    nonce="",
                )
            )
            ato_cb = await client.post(
                "/api/v1/auth/google/callback",
                json={"code": "ato-code", "state": start_ato["state"]},
            )
            assert ato_cb.status_code == 409

            # 11. Authenticated password user can EXPLICITLY link matching verified Google account
            start_link = (await client.post("/api/v1/auth/google/start", json={})).json()["data"]
            link_resp = await client.post(
                "/api/v1/auth/google/link",
                headers=pw_user["headers"],
                json={"code": "explicit-link-code", "state": start_link["state"]},
            )
            assert link_resp.status_code == 200, link_resp.text
            assert link_resp.json()["data"]["auth_provider"] == "hybrid"

            # 12. Logout revokes HttpOnly refresh cookie cleanly (no refresh_token in JSON)
            assert "refresh_token" not in cb_data["tokens"]
            client.cookies.set("nexora_refresh_token", cb_refresh_cookie, path="/api/v1/auth")
            logout_resp = await client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {cb_data['tokens']['access_token']}"},
            )
            assert logout_resp.status_code == 200
            client.cookies.set("nexora_refresh_token", cb_refresh_cookie, path="/api/v1/auth")
            ref_after = await client.post("/api/v1/auth/refresh")
            assert ref_after.status_code == 401
    finally:
        await cm.__aexit__(None, None, None)


@pytest.mark.simulation
async def test_byok_encryption_tenant_isolation_revocation_deletion_and_no_platform_fallback(
    tmp_path,
) -> None:
    settings = _make_beta_settings(tmp_path, beta_mode_enabled=True)
    app, cm = await _init_app(settings)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            owner = await _bootstrap_and_login_owner(app, client, email="owner@nexora.test", org_name="Owner HQ")
            beta_a = await _register_user(client, email="beta.a@example.test", org_name="Beta A Org")
            beta_b = await _register_user(client, email="beta.b@example.test", org_name="Beta B Org")

            assert owner["user"]["is_platform_owner"] is True
            assert beta_a["user"]["is_beta_user"] is True
            assert beta_b["user"]["is_beta_user"] is True

            # 1. Supported provider catalog lists Gemini, OpenAI, and Anthropic as SUPPORTED
            provs = await client.get("/api/v1/byok/providers", headers=beta_a["headers"])
            assert provs.status_code == 200
            by_key = {p["provider"]: p for p in provs.json()["data"]}
            assert by_key["gemini"]["support_status"] == "SUPPORTED"
            assert by_key["openai"]["support_status"] == "SUPPORTED"
            assert by_key["anthropic"]["support_status"] == "SUPPORTED"

            # Unsupported provider rejected
            bad_prov = await client.post(
                "/api/v1/byok/credentials",
                headers=beta_a["headers"],
                json={
                    "provider": "unsupported_llm",
                    "label": "Unknown Key",
                    "model_name": "unknown-1",
                    "api_key": "sk-fake-unknown-key-1234567890",
                },
            )
            assert bad_prov.status_code == 422

            # 2. Beta user WITHOUT BYOK cannot silently consume platform/owner Gemini key!
            ag_b = await client.post(
                "/api/v1/agents",
                headers=beta_b["headers"],
                json={
                    "name": "Beta B Gemini Agent",
                    "role_type": "SPECIALIST",
                    "provider": "gemini",
                    "model_name": "gemini-2.5-flash",
                },
            )
            assert ag_b.status_code == 201
            ag_b_id = ag_b.json()["data"]["id"]
            run_no_key = await client.post(
                f"/api/v1/agents/{ag_b_id}/run",
                headers=beta_b["headers"],
                json={"input_text": "Hello without BYOK"},
            )
            assert run_no_key.status_code == 422
            assert "BYOK" in run_no_key.text
            assert "AIzaSyOwnerPlatformOnlyKey" not in run_no_key.text

            # Simulation agent still works safely for Beta user without BYOK
            ag_sim = await client.post(
                "/api/v1/agents",
                headers=beta_b["headers"],
                json={
                    "name": "Beta B Sim Agent",
                    "role_type": "SPECIALIST",
                    "provider": "simulation",
                    "model_name": "nexora-sim-deterministic-v1",
                },
            )
            assert ag_sim.status_code == 201
            sim_run = await client.post(
                f"/api/v1/agents/{ag_sim.json()['data']['id']}/run",
                headers=beta_b["headers"],
                json={"input_text": "Safe simulation test"},
            )
            assert sim_run.status_code == 201
            assert sim_run.json()["data"]["execution_mode"] == "SIMULATION"

            # 3. Tenant A adds Gemini BYOK key -> AES-256-GCM encrypted, never returned plaintext
            raw_secret_a = "AIzaSyTenantAByokSecretValue9876543210"
            create_a = await client.post(
                "/api/v1/byok/credentials",
                headers=beta_a["headers"],
                json={
                    "provider": "gemini",
                    "label": "Tenant A Gemini",
                    "model_name": "gemini-2.5-flash",
                    "api_key": raw_secret_a,
                },
            )
            assert create_a.status_code == 201, create_a.text
            assert raw_secret_a not in create_a.text
            cred_a = create_a.json()["data"]
            assert cred_a["masked_preview"] != raw_secret_a
            assert cred_a["status"] == "ACTIVE"

            # Verify ciphertext in DB has zero plaintext
            async with app.state.db_manager.session_factory() as db:
                val_rows = (await db.execute(select(VaultSecretValue))).scalars().all()
                assert len(val_rows) >= 1
                for v in val_rows:
                    assert raw_secret_a not in v.ciphertext

            # 4. Explicit credential test verifies decryption + secret redaction on error
            app.state.byok_credential_tester = _StubBYOKTester(ok=False, fail_echo_key=True)
            test_fail = await client.post(
                f"/api/v1/byok/credentials/{cred_a['id']}/test",
                headers=beta_a["headers"],
            )
            assert test_fail.status_code == 200
            assert test_fail.json()["data"]["ok"] is False
            assert raw_secret_a not in test_fail.text
            assert "[REDACTED]" in test_fail.json()["data"]["message"]

            app.state.byok_credential_tester = _StubBYOKTester(ok=True)
            test_ok = await client.post(
                f"/api/v1/byok/credentials/{cred_a['id']}/test",
                headers=beta_a["headers"],
            )
            assert test_ok.status_code == 200
            assert test_ok.json()["data"]["ok"] is True
            assert raw_secret_a not in test_ok.text

            # 5. Cross-tenant isolation: Tenant B cannot view, update, test, revoke or delete Tenant A's key
            list_b = await client.get("/api/v1/byok/credentials", headers=beta_b["headers"])
            assert list_b.status_code == 200
            assert list_b.json()["data"] == []

            for method, path in [
                ("PUT", f"/api/v1/byok/credentials/{cred_a['id']}"),
                ("POST", f"/api/v1/byok/credentials/{cred_a['id']}/test"),
                ("POST", f"/api/v1/byok/credentials/{cred_a['id']}/revoke"),
                ("DELETE", f"/api/v1/byok/credentials/{cred_a['id']}"),
            ]:
                resp_x = await client.request(
                    method,
                    path,
                    headers=beta_b["headers"],
                    json={"label": "Hijack"} if method == "PUT" else None,
                )
                assert resp_x.status_code == 404

            # 6. Owner provider resolution is NOT overwritten by Tenant A's BYOK key
            from app.core.rbac import AuthContext, Permission, RoleName
            from app.modules.byok.service import BYOKService

            owner_ctx = AuthContext(
                user_id=owner["user"]["user_id"],
                email=owner["user"]["email"],
                full_name=owner["user"]["full_name"],
                organization_id=owner["org_id"],
                organization_name="Owner HQ",
                role=RoleName.SUPER_ADMIN,
                permissions=frozenset(Permission),
                request_id="req-owner-check",
                is_super_admin=True,
                account_tier="OWNER",
                is_platform_owner=True,
            )
            async with app.state.db_manager.session_factory() as db:
                key_used, _, source = await BYOKService.resolve_provider_api_key(
                    db,
                    ctx=owner_ctx,
                    provider_name="gemini",
                    settings=settings,
                    cipher=app.state.vault_cipher,
                )
                assert source == "OWNER_ENV"
                assert key_used == settings.gemini_api_key

            # 7. Rotate, Revoke, and Delete Tenant A credential
            rot = await client.put(
                f"/api/v1/byok/credentials/{cred_a['id']}",
                headers=beta_a["headers"],
                json={
                    "model_name": "gemini-2.5-flash-lite",
                    "api_key": "AIzaSyTenantARotatedSecret999999999999",
                },
            )
            assert rot.status_code == 200
            assert "AIzaSyTenantARotatedSecret999999999999" not in rot.text

            rev = await client.post(
                f"/api/v1/byok/credentials/{cred_a['id']}/revoke",
                headers=beta_a["headers"],
            )
            assert rev.status_code == 200
            assert rev.json()["data"]["status"] == "REVOKED"

            # Testing revoked key fails cleanly
            test_rev = await client.post(
                f"/api/v1/byok/credentials/{cred_a['id']}/test",
                headers=beta_a["headers"],
            )
            assert test_rev.status_code == 422

            # Delete removes credential cleanly
            del_resp = await client.delete(
                f"/api/v1/byok/credentials/{cred_a['id']}",
                headers=beta_a["headers"],
            )
            assert del_resp.status_code == 200
            assert del_resp.json()["data"]["deleted"] is True

            # Verify no plaintext ever leaked into audit logs
            audit_a = await client.get("/api/v1/audit/logs", headers=beta_a["headers"])
            assert audit_a.status_code == 200
            assert raw_secret_a not in audit_a.text
            assert "AIzaSyTenantARotatedSecret999999999999" not in audit_a.text
    finally:
        await cm.__aexit__(None, None, None)


@pytest.mark.simulation
async def test_owner_full_access_analytics_beta_quotas_concurrency_and_cross_tenant_audit(
    tmp_path,
) -> None:
    settings = _make_beta_settings(tmp_path, beta_mode_enabled=True)
    app, cm = await _init_app(settings)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            owner = await _bootstrap_and_login_owner(app, client, email="owner@nexora.test", org_name="Owner HQ")
            beta1 = await _register_user(client, email="beta1@example.test", org_name="Beta 1 Org")
            beta2 = await _register_user(client, email="beta2@example.test", org_name="Beta 2 Org")

            # 1. Non-owner is strictly forbidden from Owner Analytics & Beta Limits (even with header spoof)
            for path in ["/api/v1/owner/analytics", "/api/v1/owner/beta-limits", "/api/v1/owner/support/reports"]:
                r_forbid = await client.get(
                    path,
                    headers={**beta1["headers"], "X-Organization-ID": owner["org_id"]},
                )
                assert r_forbid.status_code == 403
                r_forbid_own = await client.get(path, headers=beta1["headers"])
                assert r_forbid_own.status_code == 403

            # 2. Owner configures strict beta quotas (daily=2, concurrency=1, max_beta_users=2)
            upd = await client.put(
                "/api/v1/owner/beta-limits",
                headers=owner["headers"],
                json={
                    "user_daily_agent_runs": 2,
                    "org_daily_agent_runs": 5,
                    "max_concurrent_executions": 1,
                    "max_beta_users": 2,
                },
            )
            assert upd.status_code == 200, upd.text
            assert upd.json()["data"]["user_daily_agent_runs"] == 2

            # 3. Third beta signup blocked because max_beta_users=2 reached
            beta3_resp = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "beta3@example.test",
                    "password": "StrongPass!234",
                    "full_name": "Beta Three",
                    "organization_name": "Beta 3 Org",
                },
            )
            assert beta3_resp.status_code == 403

            # 4. Beta user hits daily quota on 3rd agent run -> 429
            ag_beta = (
                await client.post(
                    "/api/v1/agents",
                    headers=beta1["headers"],
                    json={"name": "Beta1 Sim", "role_type": "SPECIALIST", "provider": "simulation"},
                )
            ).json()["data"]["id"]

            r1 = await client.post(
                f"/api/v1/agents/{ag_beta}/run",
                headers=beta1["headers"],
                json={"input_text": "Private beta prompt SECRET_PROMPT_BETA1 run 1"},
            )
            r2 = await client.post(
                f"/api/v1/agents/{ag_beta}/run",
                headers=beta1["headers"],
                json={"input_text": "Run 2"},
            )
            r3 = await client.post(
                f"/api/v1/agents/{ag_beta}/run",
                headers=beta1["headers"],
                json={"input_text": "Run 3 exceeds quota"},
            )
            assert r1.status_code == 201
            assert r2.status_code == 201
            assert r3.status_code == 429

            # User-visible usage summary accurately reports 2/2
            usage_beta = await client.get("/api/v1/usage/me", headers=beta1["headers"])
            assert usage_beta.status_code == 200
            u_data = usage_beta.json()["data"]
            assert u_data["beta_quotas_enforced"] is True
            agent_metric = next(m for m in u_data["metrics"] if m["metric_key"] == "agent_runs")
            assert agent_metric["user_used_today"] == 2
            assert agent_metric["user_daily_limit"] == 2

            # 5. OWNER FULL ACCESS REGRESSION: Owner is EXEMPT from daily beta quota (>2 runs succeed!)
            ag_owner = (
                await client.post(
                    "/api/v1/agents",
                    headers=owner["headers"],
                    json={"name": "Owner Sim", "role_type": "SPECIALIST", "provider": "simulation"},
                )
            ).json()["data"]["id"]
            for i in range(4):
                ro = await client.post(
                    f"/api/v1/agents/{ag_owner}/run",
                    headers=owner["headers"],
                    json={"input_text": f"Owner unrestricted run {i}"},
                )
                assert ro.status_code == 201

            owner_usage = await client.get("/api/v1/usage/me", headers=owner["headers"])
            assert owner_usage.status_code == 200
            assert owner_usage.json()["data"]["is_platform_owner"] is True
            assert owner_usage.json()["data"]["beta_quotas_enforced"] is False

            # 6. Concurrency limit enforcement test for beta user
            from app.modules.beta_controls.service import _CONCURRENCY_TRACKER

            await _CONCURRENCY_TRACKER.acquire(
                organization_id=beta2["org_id"],
                user_id=beta2["user"]["user_id"],
                max_concurrent=1,
                enforce=True,
            )
            try:
                with pytest.raises(RateLimitError):
                    await _CONCURRENCY_TRACKER.acquire(
                        organization_id=beta2["org_id"],
                        user_id=beta2["user"]["user_id"],
                        max_concurrent=1,
                        enforce=True,
                    )
            finally:
                await _CONCURRENCY_TRACKER.release(
                    organization_id=beta2["org_id"],
                    user_id=beta2["user"]["user_id"],
                )

            # 7. Owner Analytics Dashboard shows REAL aggregates & ZERO private tenant prompts
            analytics = await client.get("/api/v1/owner/analytics", headers=owner["headers"])
            assert analytics.status_code == 200, analytics.text
            an_data = analytics.json()["data"]
            assert an_data["users_and_orgs"]["total_users"] == 3
            assert an_data["users_and_orgs"]["total_organizations"] == 3
            assert an_data["users_and_orgs"]["beta_users"] == 2
            assert an_data["users_and_orgs"]["owner_users"] == 1
            assert an_data["users_and_orgs"]["daily_active_users"] >= 3
            assert an_data["executions"]["agent_total"] == 6
            assert an_data["executions"]["agent_succeeded"] == 6
            assert an_data["system_health"]["database_healthy"] is True
            assert an_data["system_health"]["cpu_count"] >= 1
            assert "SECRET_PROMPT_BETA1" not in analytics.text

            # 8. Cross-tenant negative check: Beta2 cannot read Beta1's agent or audit events
            cross_ag = await client.get(f"/api/v1/agents/{ag_beta}", headers=beta2["headers"])
            assert cross_ag.status_code == 404
            cross_hdr = await client.get(
                "/api/v1/agents",
                headers={**beta2["headers"], "X-Organization-ID": beta1["org_id"]},
            )
            assert cross_hdr.status_code == 403
    finally:
        await cm.__aexit__(None, None, None)


@pytest.mark.simulation
async def test_local_development_owner_experience_preserved(tmp_path) -> None:
    """Ensure TENANT_ADMIN never auto-escalates to Owner in dev, while bootstrapped Owner retains full access."""
    settings = _make_beta_settings(
        tmp_path,
        app_env="development",
        beta_mode_enabled=False,
        owner_emails=[],
    )
    app, cm = await _init_app(settings)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            tenant_admin = await _register_user(
                client, email="local.tenant@company.local", org_name="Local Tenant Org"
            )
            assert tenant_admin["user"]["is_platform_owner"] is False
            assert tenant_admin["user"]["is_beta_user"] is False
            an_forbid = await client.get("/api/v1/owner/analytics", headers=tenant_admin["headers"])
            assert an_forbid.status_code == 403

            owner = await _bootstrap_and_login_owner(
                app, client, email="bootstrapped.owner@company.local", org_name="Platform Ops"
            )
            assert owner["user"]["is_platform_owner"] is True
            an = await client.get("/api/v1/owner/analytics", headers=owner["headers"])
            assert an.status_code == 200
            env_resp = await client.get("/api/v1/system/environment", headers=owner["headers"])
            assert env_resp.status_code == 200
            assert env_resp.json()["data"]["database_connected"] is True
    finally:
        await cm.__aexit__(None, None, None)


class _MiniRespRedisServer:
    """In-process async TCP RESP2 server implementing atomic EVAL sliding-window for tests."""

    def __init__(self) -> None:
        self._zsets: dict[str, list[tuple[int, str]]] = {}
        self._server: asyncio.AbstractServer | None = None
        self.port: int = 0

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        sock = self._server.sockets[0]
        self.port = int(sock.getsockname()[1])

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()

    async def _read_command(self, reader: asyncio.StreamReader) -> list[str] | None:
        first = await reader.readline()
        if not first or not first.startswith(b"*"):
            return None
        argc = int(first[1:].strip())
        parts: list[str] = []
        for _ in range(argc):
            len_line = await reader.readline()
            length = int(len_line[1:].strip())
            data = await reader.readexactly(length + 2)
            parts.append(data[:-2].decode("utf-8"))
        return parts

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                cmd = await self._read_command(reader)
                if not cmd:
                    break
                op = cmd[0].upper()
                if op == "PING":
                    writer.write(b"+PONG\r\n")
                elif op == "EVAL":
                    # EVAL script numkeys key now_ms window_ms max_requests member
                    key = cmd[3]
                    now_ms = int(cmd[4])
                    window_ms = int(cmd[5])
                    max_req = int(cmd[6])
                    member = cmd[7]
                    cutoff = now_ms - window_ms
                    bucket = [item for item in self._zsets.get(key, []) if item[0] > cutoff]
                    if len(bucket) >= max_req:
                        oldest = bucket[0][0]
                        retry_ms = max(1000, window_ms - (now_ms - oldest))
                        retry_sec = (retry_ms + 999) // 1000
                        self._zsets[key] = bucket
                        writer.write(f"*3\r\n:0\r\n:0\r\n:{retry_sec}\r\n".encode("ascii"))
                    else:
                        bucket.append((now_ms, member))
                        self._zsets[key] = bucket
                        remaining = max(0, max_req - len(bucket))
                        writer.write(f"*3\r\n:1\r\n:{remaining}\r\n:0\r\n".encode("ascii"))
                else:
                    writer.write(b"+OK\r\n")
                await writer.drain()
        finally:
            writer.close()


@pytest.mark.simulation
async def test_redis_distributed_lua_rate_limiter_multi_worker_concurrency_and_fail_modes() -> None:
    server = _MiniRespRedisServer()
    await server.start()
    redis_url = f"redis://127.0.0.1:{server.port}/0"

    # Two independent worker limiter instances sharing the same Redis TCP endpoint
    worker_1 = RedisSlidingWindowLimiter(redis_url, connect_timeout=1.5)
    worker_2 = RedisSlidingWindowLimiter(redis_url, connect_timeout=1.5)

    assert await worker_1.ping() is True
    assert await worker_2.ping() is True

    # 1. Multi-worker atomic concurrency test: 12 concurrent requests across 2 workers, limit=5
    async def _hit(worker: RedisSlidingWindowLimiter) -> bool:
        try:
            await worker.check_async(
                key="auth_login:tenant-shared-ip",
                max_requests=5,
                window_seconds=60,
                fail_mode="closed",
            )
            return True
        except RateLimitError:
            return False

    results = await asyncio.gather(
        *[_hit(worker_1 if i % 2 == 0 else worker_2) for i in range(12)]
    )
    assert sum(1 for r in results if r) == 5
    assert sum(1 for r in results if not r) == 7

    # 2. Separate tenant/user bucket is unaffected
    lim, rem, _, backend = await worker_2.check_async(
        key="agent_run:user:user-other",
        max_requests=3,
        window_seconds=60,
        fail_mode="closed",
    )
    assert lim == 3 and rem == 2 and backend == "redis"

    # 3. Stop Redis -> verify fail-closed for auth/expensive (503) and fail-open for read-only
    await server.stop()
    await asyncio.sleep(0.05)

    with pytest.raises(ServiceUnavailableError):
        await worker_1.check_async(
            key="auth_login:outage-check",
            max_requests=5,
            window_seconds=60,
            fail_mode="closed",
        )

    lim_ro, rem_ro, reset_ro, backend_ro = await worker_1.check_async(
        key="read_catalog:outage-check",
        max_requests=100,
        window_seconds=60,
        fail_mode="open",
    )
    assert lim_ro == 100
    assert rem_ro == 100
    assert reset_ro >= int(time.time())
    assert backend_ro == "redis-degraded-open"


@pytest.mark.simulation
async def test_integration_lifecycle_reauthorize_disconnect_and_support_diagnostics(
    tmp_path,
) -> None:
    settings = _make_beta_settings(tmp_path)
    app, cm = await _init_app(settings)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            owner = await _bootstrap_and_login_owner(app, client, email="owner@nexora.test", org_name="Owner HQ")
            tenant_a = await _register_user(client, email="int.a@example.test", org_name="Int Org A")
            tenant_b = await _register_user(client, email="int.b@example.test", org_name="Int Org B")

            # 1. Integration lifecycle: register -> approve -> health -> reauthorize -> disconnect/revoke
            reg = await client.post(
                "/api/v1/marketplace/providers",
                headers=tenant_a["headers"],
                json={
                    "provider_key": "n8n",
                    "name": "Tenant A n8n Simulation",
                    "slug": "tenant-a-n8n",
                    "environment_mode": "SIMULATION",
                    "config": {"webhook_url": "https://n8n.example.test/webhook/demo"},
                },
            )
            assert reg.status_code == 201, reg.text
            prov = reg.json()["data"]
            assert prov["auth_type"] == "API_KEY_OR_WEBHOOK_VAULT"
            assert "workflows:trigger" in prov["required_permissions"]

            appr = await client.post(
                f"/api/v1/marketplace/providers/{prov['id']}/approve",
                headers=tenant_a["headers"],
            )
            assert appr.status_code == 200

            reauth_secret = "n8n_live_reauthorized_secret_987654321"
            reauth = await client.post(
                f"/api/v1/marketplace/providers/{prov['id']}/reauthorize",
                headers=tenant_a["headers"],
                json={"api_credential": reauth_secret, "reactivate": True},
            )
            assert reauth.status_code == 200, reauth.text
            assert reauth_secret not in reauth.text
            reauth_data = reauth.json()["data"]
            assert reauth_data["vault_secret_id"] is not None
            secret_id = reauth_data["vault_secret_id"]

            # Cross-tenant reauthorize / disconnect blocked
            cross_reauth = await client.post(
                f"/api/v1/marketplace/providers/{prov['id']}/reauthorize",
                headers=tenant_b["headers"],
                json={"api_credential": "hijack-key-123456"},
            )
            assert cross_reauth.status_code == 404
            cross_del = await client.delete(
                f"/api/v1/marketplace/providers/{prov['id']}",
                headers=tenant_b["headers"],
            )
            assert cross_del.status_code == 404

            # Disconnect destroys connection & revokes underlying Vault secret
            disc = await client.delete(
                f"/api/v1/marketplace/providers/{prov['id']}?revoke_secret=true",
                headers=tenant_a["headers"],
            )
            assert disc.status_code == 200
            assert disc.json()["data"]["disconnected"] is True
            assert disc.json()["data"]["secret_revoked"] is True

            async with app.state.db_manager.session_factory() as db:
                gone = await db.get(VaultSecret, secret_id)
                assert gone is None

            # 2. Support & Diagnostics: secret redaction, tenant isolation, and owner triage
            st_resp = await client.get("/api/v1/support/status", headers=tenant_a["headers"])
            assert st_resp.status_code == 200
            assert st_resp.json()["data"]["overall_status"] == "OPERATIONAL"
            assert len(st_resp.json()["data"]["troubleshooting"]) >= 3

            leaked_key = "AIzaSyAccidentalLeakedKeyInTicket123456789"
            rep = await client.post(
                "/api/v1/support/reports",
                headers=tenant_a["headers"],
                json={
                    "category": "BYOK_CREDENTIAL",
                    "severity": "HIGH",
                    "title": "Gemini test failed with key",
                    "description": f"I pasted my key {leaked_key} and got an error.",
                    "execution_reference_id": "exec-ref-999",
                    "route_path": "/settings",
                },
            )
            assert rep.status_code == 201, rep.text
            assert leaked_key not in rep.text
            rep_data = rep.json()["data"]
            assert "[REDACTED_SECRET]" in rep_data["description"]
            assert rep_data["safe_diagnostics"]["redaction_applied"] is True
            assert rep_data["safe_diagnostics"]["execution_reference_id"] == "exec-ref-999"

            # Tenant B cannot see Tenant A's support reports
            b_reports = await client.get("/api/v1/support/reports", headers=tenant_b["headers"])
            assert b_reports.status_code == 200
            assert b_reports.json()["data"] == []

            # Owner views and resolves the report
            o_list = await client.get("/api/v1/owner/support/reports", headers=owner["headers"])
            assert o_list.status_code == 200
            assert len(o_list.json()["data"]) == 1

            o_upd = await client.patch(
                f"/api/v1/owner/support/reports/{rep_data['id']}",
                headers=owner["headers"],
                json={"status": "RESOLVED", "admin_notes": "Guided user to rotate key in BYOK panel."},
            )
            assert o_upd.status_code == 200
            assert o_upd.json()["data"]["status"] == "RESOLVED"
    finally:
        await cm.__aexit__(None, None, None)
