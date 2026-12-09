"""Comprehensive security, SSRF, stdio, policy, approval, reliability & agent tests for Module 9."""

from __future__ import annotations

import asyncio
import pathlib
import sys
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from app.core.config import Settings
from app.core.database import utcnow
from app.core.exceptions import ForbiddenError, ValidationDomainError
from app.modules.mcp_gateway.models import MCPApprovalRequest
from app.modules.mcp_gateway.security import (
    validate_redirect_destination,
    validate_remote_mcp_url,
    validate_stdio_config,
    validate_tool_input_schema,
)
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.security
@pytest.mark.simulation
def test_remote_ssrf_dns_rebinding_redirect_tls_and_unsafe_urls() -> None:
    settings = Settings(
        app_env="test",
        mcp_remote_allowed_hosts=["mcp.trusted-partner.example", "rebind.trusted-partner.example"],
        mcp_allow_trusted_local_http=False,
    )

    # 1. Unsafe schemes rejected
    for bad_url in ("file:///etc/passwd", "ftp://mcp.trusted-partner.example", "javascript:alert(1)"):
        with pytest.raises(ValidationDomainError):
            validate_remote_mcp_url(bad_url, environment_mode="LIVE", settings=settings)

    # 2. Plain HTTP rejected in LIVE & by default
    with pytest.raises(ValidationDomainError):
        validate_remote_mcp_url(
            "http://mcp.trusted-partner.example/mcp",
            environment_mode="LIVE",
            settings=settings,
        )

    # 3. Embedded credentials rejected
    with pytest.raises(ValidationDomainError):
        validate_remote_mcp_url(
            "https://user:pass@mcp.trusted-partner.example/mcp",
            environment_mode="LIVE",
            settings=settings,
        )

    # 4. Unallowlisted external host denied
    with pytest.raises(ForbiddenError):
        validate_remote_mcp_url(
            "https://evil-unapproved.example/mcp",
            environment_mode="LIVE",
            settings=settings,
            dns_resolver=lambda _h, _p: ["93.184.216.34"],
        )

    # 5. Private / loopback / cloud metadata IPs blocked (SSRF)
    for ssrf_ip in ("127.0.0.1", "169.254.169.254", "10.0.0.5", "192.168.1.50", "::1"):
        with pytest.raises(ForbiddenError):
            validate_remote_mcp_url(
                "https://rebind.trusted-partner.example/mcp",
                environment_mode="LIVE",
                settings=settings,
                dns_resolver=lambda _h, _p, ip=ssrf_ip: [ip],
            )

    # 6. Redirect to unauthorized or private destination blocked
    with pytest.raises(ForbiddenError):
        validate_redirect_destination(
            "https://169.254.169.254/latest/meta-data/",
            environment_mode="LIVE",
            settings=settings,
        )

    # 7. Valid allowlisted HTTPS resolving to public IP passes
    ok = validate_remote_mcp_url(
        "https://mcp.trusted-partner.example/mcp",
        environment_mode="LIVE",
        settings=settings,
        dns_resolver=lambda _h, _p: ["93.184.216.34"],
    )
    assert ok == "https://mcp.trusted-partner.example/mcp"


@pytest.mark.security
@pytest.mark.simulation
def test_stdio_disabled_by_default_and_command_injection_prevention(tmp_path: pathlib.Path) -> None:
    # Disabled by default
    default_settings = Settings(app_env="test")
    with pytest.raises(ForbiddenError):
        validate_stdio_config({"command": sys.executable, "args": []}, settings=default_settings)

    enabled_settings = Settings(
        app_env="test",
        mcp_stdio_enabled=True,
        mcp_stdio_allowed_executables=[sys.executable],
    )

    # Relative / implicit PATH lookup denied
    with pytest.raises(ValidationDomainError):
        validate_stdio_config({"command": "python", "args": []}, settings=enabled_settings)

    # Shell interpreter denied even if passed as absolute path
    shell_bin = r"C:\Windows\System32\cmd.exe" if sys.platform.startswith("win") else "/bin/sh"
    shell_args = ["/c", "dir"] if sys.platform.startswith("win") else ["-c", "ls"]
    shell_settings = Settings(
        app_env="test",
        mcp_stdio_enabled=True,
        mcp_stdio_allowed_executables=[shell_bin],
    )
    with pytest.raises(ForbiddenError):
        validate_stdio_config(
            {"command": shell_bin, "args": shell_args},
            settings=shell_settings,
        )

    # Shell metacharacter injection in args denied
    with pytest.raises(ValidationDomainError):
        validate_stdio_config(
            {"command": sys.executable, "args": ["server.py; whoami"]},
            settings=enabled_settings,
        )

    # Secrets in CLI arguments denied
    with pytest.raises(ValidationDomainError):
        validate_stdio_config(
            {"command": sys.executable, "args": ["--api-key=sk-12345678901234567890"]},
            settings=enabled_settings,
        )

    # Directory traversal in cwd denied
    with pytest.raises(ValidationDomainError):
        validate_stdio_config(
            {"command": sys.executable, "args": [], "cwd": str(tmp_path / ".." / "other")},
            settings=enabled_settings,
        )

    # Valid explicitly allowlisted executable passes
    cmd, args, cwd, env = validate_stdio_config(
        {"command": sys.executable, "args": ["-m", "my_local_mcp"], "cwd": str(tmp_path), "env": {"MODE": "LOCAL"}},
        settings=enabled_settings,
    )
    assert cmd == sys.executable
    assert args == ["-m", "my_local_mcp"]
    assert cwd == str(tmp_path)
    assert env == {"MODE": "LOCAL"}


@pytest.mark.security
@pytest.mark.simulation
def test_tool_schema_validation_rejects_malformed_constructs() -> None:
    with pytest.raises(ValidationDomainError):
        validate_tool_input_schema("not-a-dict")
    with pytest.raises(ValidationDomainError):
        validate_tool_input_schema({"type": "array"})
    with pytest.raises(ValidationDomainError):
        validate_tool_input_schema({"type": "object", "properties": {"x": {"$ref": "https://evil/s.json"}}})
    with pytest.raises(ValidationDomainError):
        validate_tool_input_schema({"type": "object", "properties": {"x": {"type": "executable"}}})


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_auth_rbac_plaintext_secrets_collision_and_all_six_risk_classes(
    client: AsyncClient,
) -> None:
    # Unauthenticated server registration rejected (401)
    unauth = await client.post(
        "/api/v1/mcp/servers",
        json={"name": "Anon", "slug": "anon", "transport_type": "LOCAL_IN_MEMORY_TEST"},
    )
    assert unauth.status_code == 401

    admin = await register_org_admin(client, email="mcp-sec-admin@acme.test")
    h_admin = _auth_headers(admin)

    # Create an AI_ENGINEER (can register/discover, CANNOT approve servers!)
    ai_eng_resp = await client.post(
        "/api/v1/organizations/members",
        headers=h_admin,
        json={
            "email": "mcp-ai-eng@acme.test",
            "password": "StrongPassword123!",
            "full_name": "AI Engineer",
            "role": "AI_ENGINEER",
        },
    )
    assert ai_eng_resp.status_code == 201, ai_eng_resp.text
    eng_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "mcp-ai-eng@acme.test", "password": "StrongPassword123!"},
    )
    h_eng = _auth_headers(eng_login.json()["data"])

    # Plaintext secret in connection_config rejected (422)
    secret_reg = await client.post(
        "/api/v1/mcp/servers",
        headers=h_admin,
        json={
            "name": "Bad Secret Server",
            "slug": "bad-secret-srv",
            "transport_type": "LOCAL_IN_MEMORY_TEST",
            "connection_config": {"api_key": "sk-12345678901234567890"},
        },
    )
    assert secret_reg.status_code == 422

    # Disabling TLS verification rejected (422)
    no_tls = await client.post(
        "/api/v1/mcp/servers",
        headers=h_admin,
        json={
            "name": "No TLS",
            "slug": "no-tls",
            "transport_type": "STREAMABLE_HTTP",
            "environment_mode": "LIVE",
            "connection_config": {"url": "https://example.com/mcp", "verify_tls": False},
        },
    )
    assert no_tls.status_code == 422

    # AI_ENGINEER registers server A, but CANNOT approve it (403)
    srv_a = (
        await client.post(
            "/api/v1/mcp/servers",
            headers=h_eng,
            json={
                "name": "Local Governance A",
                "slug": "gov-a",
                "transport_type": "LOCAL_IN_MEMORY_TEST",
                "environment_mode": "LOCAL",
                "connection_config": {"test_profile": "standard_governance_fixture"},
            },
        )
    ).json()["data"]
    assert srv_a["status"] == "DRAFT"
    assert srv_a["approval_status"] == "PENDING"

    unauth_approve = await client.post(
        f"/api/v1/mcp/servers/{srv_a['id']}/approve",
        headers=h_eng,
        json={"trust_classification": "LOCAL_TEST"},
    )
    assert unauth_approve.status_code == 403

    # Register server B with colliding raw tool name `search_customer_notes`
    srv_b = (
        await client.post(
            "/api/v1/mcp/servers",
            headers=h_admin,
            json={
                "name": "Collision Server B",
                "slug": "gov-b",
                "transport_type": "LOCAL_IN_MEMORY_TEST",
                "environment_mode": "LOCAL",
                "connection_config": {"test_profile": "collision_fixture"},
            },
        )
    ).json()["data"]

    # Approve both and discover tools
    assert (
        await client.post(
            f"/api/v1/mcp/servers/{srv_a['id']}/approve",
            headers=h_admin,
            json={"trust_classification": "LOCAL_TEST"},
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/mcp/servers/{srv_b['id']}/approve",
            headers=h_admin,
            json={"trust_classification": "LOCAL_TEST"},
        )
    ).status_code == 200

    disc_a = (await client.post(f"/api/v1/mcp/servers/{srv_a['id']}/discover", headers=h_admin)).json()["data"]
    disc_b = (await client.post(f"/api/v1/mcp/servers/{srv_b['id']}/discover", headers=h_admin)).json()["data"]
    assert disc_a["discovered_resources_count"] >= 1
    assert disc_a["discovered_prompts_count"] >= 1

    # Verify collision prevention: both `gov-a::search_customer_notes` and `gov-b::search_customer_notes` exist cleanly!
    all_tools = (await client.get("/api/v1/mcp/tools", headers=h_admin)).json()["data"]
    by_ns = {t["namespaced_name"]: t for t in all_tools}
    assert "gov-a::search_customer_notes" in by_ns
    assert "gov-b::search_customer_notes" in by_ns
    assert disc_b["discovered_tools_count"] == 1

    # Enable all 6 risk-class tools on gov-a and verify exact policy decisions!
    for tool_name in (
        "gov-a::search_customer_notes",
        "gov-a::create_internal_draft",
        "gov-a::update_customer_tier",
        "gov-a::delete_business_records",
        "gov-a::send_customer_whatsapp",
        "gov-a::transfer_funds",
    ):
        t = by_ns[tool_name]
        patch_r = await client.patch(
            f"/api/v1/mcp/tools/{t['id']}/policy",
            headers=h_admin,
            json={"is_enabled": True, "approve_current_schema": True},
        )
        assert patch_r.status_code == 200, patch_r.text

    # 1. READ_ONLY -> COMPLETED
    r_read = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::search_customer_notes']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"query": "acme"}},
    )
    assert r_read.status_code == 201
    assert r_read.json()["data"]["status"] == "COMPLETED"

    # Invalid arguments rejected (422)
    r_bad_args = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::search_customer_notes']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"wrong_key": 123}},
    )
    assert r_bad_args.status_code == 422

    # Unregistered tool ID denied (404)
    r_unreg = await client.post(
        "/api/v1/mcp/tools/nonexistent-tool-id/execute",
        headers=h_admin,
        json={"arguments": {}},
    )
    assert r_unreg.status_code == 404

    # 2. LOW_RISK_WRITE -> COMPLETED
    r_low = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::create_internal_draft']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"title": "Weekly", "body": "Notes"}},
    )
    assert r_low.status_code == 201
    assert r_low.json()["data"]["status"] == "COMPLETED"

    # 3. SENSITIVE_WRITE -> BLOCKED_APPROVAL_REQUIRED
    r_sens = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::update_customer_tier']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"customer_id": "c-1", "tier": "GOLD"}},
    )
    assert r_sens.status_code == 201
    assert r_sens.json()["data"]["status"] == "BLOCKED_APPROVAL_REQUIRED"

    # 4. EXTERNAL_COMMUNICATION -> BLOCKED_APPROVAL_REQUIRED
    r_ext = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::send_customer_whatsapp']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"phone": "+905551112233", "message": "Hello"}},
    )
    assert r_ext.status_code == 201
    assert r_ext.json()["data"]["status"] == "BLOCKED_APPROVAL_REQUIRED"

    # 5. DESTRUCTIVE -> DENIED (403)
    r_dest = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::delete_business_records']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"table_name": "crm_companies"}},
    )
    assert r_dest.status_code == 403

    # 6. FINANCIAL_OR_HIGH_IMPACT -> DENIED (403)
    r_fin = await client.post(
        f"/api/v1/mcp/tools/{by_ns['gov-a::transfer_funds']['id']}/execute",
        headers=h_admin,
        json={"arguments": {"amount": 5000, "account": "TR00"}},
    )
    assert r_fin.status_code == 403


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_approval_tampering_replay_expiry_and_permission_revocation(
    client: AsyncClient, test_app
) -> None:
    admin = await register_org_admin(client, email="mcp-appr-admin@acme.test")
    h_admin = _auth_headers(admin)

    # Create AGENT_OPERATOR who can execute tools (with approval)
    op_resp = await client.post(
        "/api/v1/organizations/members",
        headers=h_admin,
        json={
            "email": "mcp-operator@acme.test",
            "password": "StrongPassword123!",
            "full_name": "Operator",
            "role": "AGENT_OPERATOR",
        },
    )
    assert op_resp.status_code == 201
    op_user_id = op_resp.json()["data"]["user_id"]
    h_op = _auth_headers(
        (
            await client.post(
                "/api/v1/auth/login",
                json={"email": "mcp-operator@acme.test", "password": "StrongPassword123!"},
            )
        ).json()["data"]
    )

    srv = (
        await client.post(
            "/api/v1/mcp/servers",
            headers=h_admin,
            json={
                "name": "Approval Test Server",
                "slug": "appr-srv",
                "transport_type": "LOCAL_IN_MEMORY_TEST",
                "environment_mode": "LOCAL",
            },
        )
    ).json()["data"]
    await client.post(
        f"/api/v1/mcp/servers/{srv['id']}/approve",
        headers=h_admin,
        json={"trust_classification": "LOCAL_TEST"},
    )
    disc = (await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_admin)).json()["data"]
    sens_tool = next(t for t in disc["tools"] if t["raw_tool_name"] == "update_customer_tier")
    await client.patch(
        f"/api/v1/mcp/tools/{sens_tool['id']}/policy",
        headers=h_admin,
        json={"is_enabled": True, "approve_current_schema": True},
    )

    # 1. Request approval for customer_id="c-100", tier="GOLD"
    req1 = (
        await client.post(
            f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
            headers=h_op,
            json={"arguments": {"customer_id": "c-100", "tier": "GOLD"}},
        )
    ).json()["data"]
    appr_id = req1["approval_request_id"]
    assert req1["status"] == "BLOCKED_APPROVAL_REQUIRED"
    assert appr_id is not None

    # Admin approves it
    dec = await client.post(
        f"/api/v1/mcp/approvals/{appr_id}/decide",
        headers=h_admin,
        json={"decision": "APPROVE", "reason": "Verified customer upgrade"},
    )
    assert dec.status_code == 200

    # 2. Argument tampering MUST fail (403)
    tampered = await client.post(
        f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
        headers=h_op,
        json={
            "arguments": {"customer_id": "c-100", "tier": "ENTERPRISE_UNAPPROVED"},
            "approval_request_id": appr_id,
        },
    )
    assert tampered.status_code == 403
    assert "tampering" in tampered.json()["detail"].lower()

    # 3. Exact approved arguments succeed once!
    ok_exec = await client.post(
        f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
        headers=h_op,
        json={
            "arguments": {"customer_id": "c-100", "tier": "GOLD"},
            "approval_request_id": appr_id,
        },
    )
    assert ok_exec.status_code == 201
    assert ok_exec.json()["data"]["status"] == "COMPLETED"

    # 4. Replay of already-consumed approval MUST fail (403)
    replay = await client.post(
        f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
        headers=h_op,
        json={
            "arguments": {"customer_id": "c-100", "tier": "GOLD"},
            "approval_request_id": appr_id,
        },
    )
    assert replay.status_code == 403
    assert "replay" in replay.json()["detail"].lower()

    # 5. Expired approval MUST fail (403)
    req2 = (
        await client.post(
            f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
            headers=h_op,
            json={"arguments": {"customer_id": "c-200", "tier": "SILVER"}},
        )
    ).json()["data"]
    appr2_id = req2["approval_request_id"]
    await client.post(
        f"/api/v1/mcp/approvals/{appr2_id}/decide",
        headers=h_admin,
        json={"decision": "APPROVE"},
    )
    # Backdate expires_at in DB to simulate expiration
    async with test_app.state.db_manager.session_factory() as db:
        await db.execute(
            update(MCPApprovalRequest)
            .where(MCPApprovalRequest.id == appr2_id)
            .values(expires_at=utcnow() - timedelta(minutes=5))
        )
        await db.commit()
    expired = await client.post(
        f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
        headers=h_op,
        json={
            "arguments": {"customer_id": "c-200", "tier": "SILVER"},
            "approval_request_id": appr2_id,
        },
    )
    assert expired.status_code == 403
    assert "expired" in expired.json()["detail"].lower()

    # 6. Permission revocation before execution MUST deny (403)
    req3 = (
        await client.post(
            f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
            headers=h_op,
            json={"arguments": {"customer_id": "c-300", "tier": "GOLD"}},
        )
    ).json()["data"]
    appr3_id = req3["approval_request_id"]
    await client.post(
        f"/api/v1/mcp/approvals/{appr3_id}/decide",
        headers=h_admin,
        json={"decision": "APPROVE"},
    )
    # Demote operator to VIEWER (loses mcp:tools:execute!)
    demote = await client.patch(
        f"/api/v1/organizations/members/{op_user_id}",
        headers=h_admin,
        json={"role": "VIEWER"},
    )
    assert demote.status_code == 200
    revoked_exec = await client.post(
        f"/api/v1/mcp/tools/{sens_tool['id']}/execute",
        headers=h_op,
        json={
            "arguments": {"customer_id": "c-300", "tier": "GOLD"},
            "approval_request_id": appr3_id,
        },
    )
    assert revoked_exec.status_code == 403


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_reliability_timeout_cancellation_oversized_malformed_conn_fail_and_agent_integration(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="mcp-rel@acme.test")
    h_admin = _auth_headers(admin)

    async def _setup_fixture(slug: str, profile: str, timeout_s: int = 5) -> tuple[dict, list[dict]]:
        srv = (
            await client.post(
                "/api/v1/mcp/servers",
                headers=h_admin,
                json={
                    "name": slug,
                    "slug": slug,
                    "transport_type": "LOCAL_IN_MEMORY_TEST",
                    "environment_mode": "LOCAL",
                    "timeout_seconds": timeout_s,
                    "connection_config": {"test_profile": profile},
                },
            )
        ).json()["data"]
        await client.post(
            f"/api/v1/mcp/servers/{srv['id']}/approve",
            headers=h_admin,
            json={"trust_classification": "LOCAL_TEST"},
        )
        disc_r = await client.post(f"/api/v1/mcp/servers/{srv['id']}/discover", headers=h_admin)
        if disc_r.status_code != 200:
            return srv, []
        tools = disc_r.json()["data"]["tools"]
        for t in tools:
            await client.patch(
                f"/api/v1/mcp/tools/{t['id']}/policy",
                headers=h_admin,
                json={"is_enabled": True, "approve_current_schema": True},
            )
        return srv, tools

    # 1. Connection failure marks server FAILED / UNHEALTHY
    conn_srv, _ = await _setup_fixture("conn-fail-srv", "connection_failure_fixture")
    srv_after = (await client.get(f"/api/v1/mcp/servers/{conn_srv['id']}", headers=h_admin)).json()["data"]
    assert srv_after["status"] == "FAILED"
    assert srv_after["health_status"] == "UNHEALTHY"

    # 2. Timeout handling
    _, slow_tools = await _setup_fixture("slow-srv", "slow_timeout_fixture", timeout_s=1)
    slow_res = await client.post(
        f"/api/v1/mcp/tools/{slow_tools[0]['id']}/execute",
        headers=h_admin,
        json={"arguments": {"query": "hang"}},
    )
    assert slow_res.status_code == 201
    assert slow_res.json()["data"]["status"] == "TIMED_OUT"

    # 3. Cancellation handling (real asyncio task cancel)
    task = asyncio.create_task(
        client.post(
            f"/api/v1/mcp/tools/{slow_tools[0]['id']}/execute",
            headers=h_admin,
            json={"arguments": {"query": "cancel-me"}},
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # 4. Oversized response blocked
    _, huge_tools = await _setup_fixture("huge-srv", "oversized_response_fixture")
    huge_res = await client.post(
        f"/api/v1/mcp/tools/{huge_tools[0]['id']}/execute",
        headers=h_admin,
        json={"arguments": {"label": "big"}},
    )
    assert huge_res.status_code == 201
    assert huge_res.json()["data"]["status"] == "FAILED"
    assert "limit" in (huge_res.json()["data"]["error_message"] or "").lower()

    # 5. Malformed / upstream error tool response never marked COMPLETED
    _, bad_tools = await _setup_fixture("malformed-srv", "malformed_response_fixture")
    bad_res = await client.post(
        f"/api/v1/mcp/tools/{bad_tools[0]['id']}/execute",
        headers=h_admin,
        json={"arguments": {"record_id": "rec-9"}},
    )
    assert bad_res.status_code == 201
    assert bad_res.json()["data"]["status"] == "FAILED"

    # 6. Untrusted prompt-injection description flagged during discovery
    _, inj_tools = await _setup_fixture("inj-srv", "prompt_injection_fixture")
    assert inj_tools[0]["description_has_injection_signal"] is True

    # 7. Agent Engine integration: allowlisted MCP read-only executes, non-allowlisted denied, sensitive blocked for approval
    _, std_tools = await _setup_fixture("agent-mcp-srv", "standard_governance_fixture")
    read_ns = next(t["namespaced_name"] for t in std_tools if t["raw_tool_name"] == "search_customer_notes")
    sens_ns = next(t["namespaced_name"] for t in std_tools if t["raw_tool_name"] == "update_customer_tier")

    agent = (
        await client.post(
            "/api/v1/agents",
            headers=h_admin,
            json={
                "name": "MCP Governed Agent",
                "allowed_tools": [f"mcp::{read_ns}", f"mcp::{sens_ns}"],
                "output_schema_name": "generic_answer",
            },
        )
    ).json()["data"]

    # Execute allowlisted read-only MCP tool via Agent Engine
    a_ok = await client.post(
        f"/api/v1/agents/{agent['id']}/run",
        headers=h_admin,
        json={"input_text": f'[CALL_TOOL:mcp::{read_ns} {{"query": "acme"}}]'},
    )
    assert a_ok.status_code == 201, a_ok.text
    assert a_ok.json()["data"]["status"] == "COMPLETED"
    assert a_ok.json()["data"]["tool_calls_used"] == 1

    # Execute allowlisted sensitive MCP tool via Agent Engine -> BLOCKED_APPROVAL_REQUIRED
    a_appr = await client.post(
        f"/api/v1/agents/{agent['id']}/run",
        headers=h_admin,
        json={"input_text": f'[CALL_TOOL:mcp::{sens_ns} {{"customer_id": "c1", "tier": "VIP"}}]'},
    )
    assert a_appr.status_code == 201
    assert a_appr.json()["data"]["status"] == "BLOCKED_APPROVAL_REQUIRED"

    # Attempt non-allowlisted MCP tool via Agent Engine -> FAILED / DENIED
    a_deny = await client.post(
        f"/api/v1/agents/{agent['id']}/run",
        headers=h_admin,
        json={"input_text": '[CALL_TOOL:mcp::agent-mcp-srv::delete_business_records {"table_name": "users"}]'},
    )
    assert a_deny.status_code == 201
    assert a_deny.json()["data"]["status"] == "FAILED"
