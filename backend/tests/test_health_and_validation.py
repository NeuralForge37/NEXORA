"""Health, readiness, RFC 7807 validation, security headers, and capability catalog tests."""

from __future__ import annotations

import pathlib

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import make_test_settings, register_org_admin


@pytest.mark.simulation
async def test_health_and_security_headers(client: AsyncClient) -> None:
    live = await client.get("/api/v1/health/live")
    assert live.status_code == 200
    body = live.json()
    assert body["data"]["status"] == "alive"
    assert body["meta"]["execution_mode"] == "SIMULATION"
    assert live.headers["X-Request-ID"].startswith("req_")
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert live.headers["X-Frame-Options"] == "DENY"

    ready = await client.get("/api/v1/health/ready", headers={"X-Request-ID": "custom-corr-42"})
    assert ready.status_code == 200
    assert ready.headers["X-Request-ID"] == "custom-corr-42"
    assert ready.json()["data"]["status"] == "ready"
    assert ready.json()["data"]["database_backend"] == "sqlite_dev_fallback"


@pytest.mark.simulation
async def test_validation_error_uses_rfc7807(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/auth/register", json={"email": "bad"})
    assert resp.status_code == 422
    assert resp.headers["content-type"].startswith("application/problem+json")
    err = resp.json()
    assert err["status"] == 422
    assert err["title"] == "Request Validation Failed"
    assert "correlation_id" in err
    assert len(err["errors"]) >= 1


@pytest.mark.simulation
async def test_production_config_fails_fast_on_weak_secrets(tmp_path: pathlib.Path) -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'prod.db').as_posix()}",
            jwt_secret_key="CHANGE_ME_MIN_32_CHARS_RANDOM_SECRET",
            vault_master_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        )

    with pytest.raises(ValueError, match="VAULT_MASTER_KEY"):
        Settings(
            app_env="production",
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'prod.db').as_posix()}",
            jwt_secret_key="a" * 40,
            vault_master_key="CHANGE_ME_FERNET_32BYTE_BASE64_KEY",
        )


@pytest.mark.simulation
async def test_health_ready_returns_503_when_db_unreachable(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import OperationalError

    settings = make_test_settings(tmp_path / "broken.db")
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        def _broken_connect(_self):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

        monkeypatch.setattr(type(app.state.db_manager.engine), "connect", _broken_connect)
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as c:
            resp = await c.get("/api/v1/health/ready")
            assert resp.status_code == 503
            assert resp.json()["status"] == 503


@pytest.mark.simulation
async def test_capabilities_catalog_reflects_vault_and_workspace_prerequisites(
    client: AsyncClient,
) -> None:
    session = await register_org_admin(client, email="cap@acme.test", organization_name="Cap Org")
    headers = {"Authorization": f"Bearer {session['tokens']['access_token']}"}

    caps_before = await client.get("/api/v1/capabilities", headers=headers)
    assert caps_before.status_code == 200
    items = caps_before.json()["data"]
    assert len(items) >= 6
    ai_cap = next(c for c in items if c["key"] == "ai-customer-support")
    assert ai_cap["active_mode"] == "SIMULATION"
    assert ai_cap["prerequisites"][0]["met"] is True  # Default workspace exists
    assert ai_cap["prerequisites"][1]["met"] is False  # No gemini key in vault yet

    # Store a gemini credential in Vault and confirm capability prerequisite updates
    secret_resp = await client.post(
        "/api/v1/vault/secrets",
        headers=headers,
        json={
            "name": "GEMINI_DEV_KEY",
            "provider": "gemini",
            "secret_value": "fake-sim-key-1234567890",
            "description": "Simulation placeholder",
        },
    )
    assert secret_resp.status_code == 201

    caps_after = await client.get("/api/v1/capabilities", headers=headers)
    ai_cap_after = next(c for c in caps_after.json()["data"] if c["key"] == "ai-customer-support")
    assert ai_cap_after["prerequisites"][1]["met"] is True
