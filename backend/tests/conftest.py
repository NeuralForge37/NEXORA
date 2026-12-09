"""Shared pytest fixtures using isolated temporary SQLite databases."""

from __future__ import annotations

import base64
import os
import pathlib
import sys
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

BACKEND_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings
from app.core.database import Base
from app.main import create_app


def make_test_settings(
    db_path: pathlib.Path,
    *,
    rate_limit_enabled: bool = True,
    auth_rate_limit_max_requests: int = 100,
) -> Settings:
    """Create isolated test settings with a fresh random 256-bit AES-GCM key."""
    random_master_key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    return Settings(
        _env_file=None,
        app_env="test",
        app_debug=False,
        default_execution_mode="SIMULATION",
        database_backend="sqlite_dev_fallback",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
        jwt_secret_key="test-only-jwt-secret-key-at-least-32-bytes-long",
        vault_master_key=random_master_key,
        vault_key_version="v1",
        gemini_api_key="",
        gemini_mode="SIMULATION",
        llm_provider="simulation",
        rate_limit_enabled=rate_limit_enabled,
        rate_limiter_backend="memory",
        auth_rate_limit_max_requests=auth_rate_limit_max_requests,
        auth_rate_limit_window_seconds=60,
        log_format="json",
    )


@pytest.fixture
async def test_app(tmp_path: pathlib.Path):
    """Create a FastAPI app backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "nexora_test.db"
    settings = make_test_settings(db_file)
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield app


@pytest.fixture
async def client(test_app) -> AsyncIterator[AsyncClient]:
    """Async HTTPX ASGI client bound to the isolated test app."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client


async def register_org_admin(
    client: AsyncClient,
    *,
    email: str,
    password: str = "StrongPass123!",
    full_name: str = "Admin User",
    organization_name: str = "Acme Ops",
) -> dict:
    """Helper to register a fresh organization + TENANT_ADMIN user."""
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": organization_name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]
