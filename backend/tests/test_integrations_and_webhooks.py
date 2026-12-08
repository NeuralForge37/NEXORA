"""Security, SSRF, HMAC, replay, concurrency & idempotency tests for Module 13."""

from __future__ import annotations

import asyncio
import json
import time

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.exceptions import AppError, ForbiddenError, ValidationDomainError
from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.modules.integrations.http_client import (
    execute_safe_http_request,
    validate_connector_url,
)
from app.modules.integrations.schemas import (
    APIConnectorExecuteRequest,
    OutboundWebhookDispatchRequest,
)
from app.modules.integrations.service import (
    IntegrationHubService,
    compute_webhook_hmac_signature,
)
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.security
@pytest.mark.simulation
def test_api_connector_ssrf_dns_rebinding_schemes_and_query_secrets() -> None:
    settings = Settings(
        app_env="test",
        connector_allowed_hosts=["api.partner.example", "rebind.partner.example"],
        connector_allow_trusted_local_http=False,
    )

    for bad in ("file:///etc/passwd", "ftp://api.partner.example/x", "javascript:alert(1)"):
        with pytest.raises(ValidationDomainError):
            validate_connector_url(bad, environment_mode="LIVE", settings=settings)

    # Secrets in query string prohibited
    with pytest.raises(ValidationDomainError):
        validate_connector_url(
            "https://api.partner.example/orders?api_key=supersecret",
            environment_mode="LIVE",
            settings=settings,
            dns_resolver=lambda _h, _p: ["93.184.216.34"],
        )

    # Plain HTTP blocked in LIVE
    with pytest.raises(ValidationDomainError):
        validate_connector_url(
            "http://api.partner.example/orders",
            environment_mode="LIVE",
            settings=settings,
        )

    # Private/loopback/metadata IP via DNS rebinding blocked
    for ip in ("127.0.0.1", "169.254.169.254", "10.0.1.5", "192.168.0.10"):
        with pytest.raises(ForbiddenError):
            validate_connector_url(
                "https://rebind.partner.example/v1",
                environment_mode="LIVE",
                settings=settings,
                dns_resolver=lambda _h, _p, target=ip: [target],
            )

    # Unallowlisted external host blocked
    with pytest.raises(ForbiddenError):
        validate_connector_url(
            "https://untrusted.evil.example/v1",
            environment_mode="LIVE",
            settings=settings,
            dns_resolver=lambda _h, _p: ["93.184.216.34"],
        )


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_api_connector_redirect_oversized_timeout_and_vault_auth_execution(
    client: AsyncClient, test_app
) -> None:
    admin = await register_org_admin(client, email="conn-admin@acme.test")
    headers = _auth_headers(admin)

    # Allow trusted local HTTP for controlled mock transport test
    test_app.state.settings.connector_allow_trusted_local_http = True

    # Store API token in Secrets Vault
    sec = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=headers,
            json={
                "name": "PARTNER_BEARER_TOKEN",
                "provider": "custom_api",
                "secret_value": "partner-secret-token-xyz123",
            },
        )
    ).json()["data"]

    # Missing vault secret for BEARER_VAULT rejected (422)
    missing_cred = await client.post(
        "/api/v1/integrations/connectors",
        headers=headers,
        json={
            "name": "Missing Cred",
            "slug": "missing-cred",
            "base_url": "http://127.0.0.1:9999",
            "trusted_local_infra": True,
            "auth_type": "BEARER_VAULT",
        },
    )
    assert missing_cred.status_code == 422

    # Register valid trusted local test connector allowing GET /orders/*
    conn = (
        await client.post(
            "/api/v1/integrations/connectors",
            headers=headers,
            json={
                "name": "Local ERP Test API",
                "slug": "local-erp-api",
                "base_url": "http://127.0.0.1:9999",
                "trusted_local_infra": True,
                "environment_mode": "LOCAL",
                "auth_type": "BEARER_VAULT",
                "vault_secret_id": sec["id"],
                "allowed_methods": ["GET"],
                "allowed_endpoint_patterns": ["/orders/*"],
                "max_response_bytes": 2048,
            },
        )
    ).json()["data"]

    ctx = AuthContext(
        user_id=admin["user"]["user_id"],
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=admin["user"]["active_organization"]["id"],
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="req-conn-test",
    )

    seen_auth_header: list[str] = []

    def _mock_handler(req: httpx.Request) -> httpx.Response:
        seen_auth_header.append(req.headers.get("authorization", ""))
        if req.url.path == "/orders/ok":
            return httpx.Response(200, json={"order_id": "ORD-1", "api_key": "sk-must-be-redacted-1234567890"})
        if req.url.path == "/orders/huge":
            return httpx.Response(200, text="A" * 5000)
        if req.url.path == "/orders/redirect":
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
        if req.url.path == "/orders/timeout":
            raise httpx.ReadTimeout("Simulated read timeout")
        return httpx.Response(404)

    transport = httpx.MockTransport(_mock_handler)

    async with test_app.state.db_manager.session_factory() as db:
        # 1. Valid request injects Vault Bearer token & redacts secrets in response
        ok_res = await IntegrationHubService.execute_connector_request(
            db,
            ctx=ctx,
            connector_id=conn["id"],
            payload=APIConnectorExecuteRequest(method="GET", endpoint_path="/orders/ok"),
            settings=test_app.state.settings,
            vault_cipher=test_app.state.vault_cipher,
            transport_override=transport,
        )
        assert ok_res.status_code == 200
        assert seen_auth_header[-1] == "Bearer partner-secret-token-xyz123"
        assert isinstance(ok_res.body_json, dict)
        assert ok_res.body_json["api_key"] == "[REDACTED]"

        # 2. Disallowed HTTP method rejected (403)
        with pytest.raises(ForbiddenError):
            await IntegrationHubService.execute_connector_request(
                db,
                ctx=ctx,
                connector_id=conn["id"],
                payload=APIConnectorExecuteRequest(method="DELETE", endpoint_path="/orders/ok"),
                settings=test_app.state.settings,
                vault_cipher=test_app.state.vault_cipher,
                transport_override=transport,
            )

        # 3. Oversized response rejected (422)
        with pytest.raises(ValidationDomainError):
            await IntegrationHubService.execute_connector_request(
                db,
                ctx=ctx,
                connector_id=conn["id"],
                payload=APIConnectorExecuteRequest(method="GET", endpoint_path="/orders/huge"),
                settings=test_app.state.settings,
                vault_cipher=test_app.state.vault_cipher,
                transport_override=transport,
            )

        # 4. Redirect to unauthorized/metadata host rejected (403)
        with pytest.raises(ForbiddenError):
            await execute_safe_http_request(
                url="https://api.partner.example/orders/redirect",
                method="GET",
                environment_mode="LIVE",
                settings=Settings(app_env="test", connector_allowed_hosts=["api.partner.example"]),
                dns_resolver=lambda _h, _p: ["93.184.216.34"],
                transport_override=transport,
            )

        # 5. Timeout returns normalized 504 AppError
        with pytest.raises(AppError) as exc_info:
            await IntegrationHubService.execute_connector_request(
                db,
                ctx=ctx,
                connector_id=conn["id"],
                payload=APIConnectorExecuteRequest(method="GET", endpoint_path="/orders/timeout"),
                settings=test_app.state.settings,
                vault_cipher=test_app.state.vault_cipher,
                transport_override=transport,
            )
        assert exc_info.value.status_code == 504


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_webhook_hmac_replay_idempotency_conflict_concurrency_and_outbound_retries(
    client: AsyncClient, test_app
) -> None:
    admin = await register_org_admin(client, email="wh-admin@acme.test")
    headers = _auth_headers(admin)
    test_app.state.settings.connector_allow_trusted_local_http = True

    # Create a published workflow that creates an operational task when triggered by webhook
    wf = (
        await client.post(
            "/api/v1/workflows",
            headers=headers,
            json={
                "name": "Webhook Task Flow",
                "slug": "webhook-task-flow",
                "trigger_config": {"trigger_type": "INBOUND_WEBHOOK"},
                "steps": [
                    {
                        "step_id": "t1",
                        "action_type": "ops_create_task",
                        "config": {"title": "Webhook Event Task", "priority": "HIGH"},
                    }
                ],
            },
        )
    ).json()["data"]
    await client.post(f"/api/v1/workflows/{wf['id']}/versions/1/publish", headers=headers)

    # Store HMAC secret in Vault
    raw_secret = "whsec-test-hmac-signing-key-987654321"
    sec = (
        await client.post(
            "/api/v1/vault/secrets",
            headers=headers,
            json={"name": "WEBHOOK_HMAC_KEY", "provider": "webhook", "secret_value": raw_secret},
        )
    ).json()["data"]

    # Register inbound webhook bound to workflow
    wh = (
        await client.post(
            "/api/v1/integrations/webhooks",
            headers=headers,
            json={
                "direction": "INBOUND",
                "name": "Order Events Inbound",
                "slug": "order-events-in",
                "vault_secret_id": sec["id"],
                "allowed_events": ["order.created"],
                "target_workflow_id": wf["id"],
            },
        )
    ).json()["data"]
    inbound_path = wh["inbound_path"]

    body_bytes = json.dumps({"order_id": "ORD-77"}).encode("utf-8")
    now_ts = int(time.time())
    valid_sig = compute_webhook_hmac_signature(raw_secret, now_ts, body_bytes)

    # 1. Invalid signature rejected (401)
    bad_sig = await client.post(
        inbound_path,
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "X-Nexora-Event": "order.created",
            "X-Nexora-Timestamp": str(now_ts),
            "X-Nexora-Signature": "sha256=deadbeef",
            "Idempotency-Key": "evt-invalid-sig",
        },
    )
    assert bad_sig.status_code == 401

    # 2. Expired timestamp rejected (401 replay protection)
    old_ts = now_ts - 900
    old_sig = compute_webhook_hmac_signature(raw_secret, old_ts, body_bytes)
    expired_r = await client.post(
        inbound_path,
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "X-Nexora-Event": "order.created",
            "X-Nexora-Timestamp": str(old_ts),
            "X-Nexora-Signature": old_sig,
            "Idempotency-Key": "evt-expired",
        },
    )
    assert expired_r.status_code == 401

    # 3. Invalid Content-Type rejected (415) & Oversized body rejected (413)
    bad_ct = await client.post(
        inbound_path,
        content=b"plain text",
        headers={"Content-Type": "text/plain"},
    )
    assert bad_ct.status_code == 415

    huge_body = b'{"x":"' + (b"Z" * 300_000) + b'"}'
    huge_r = await client.post(
        inbound_path,
        content=huge_body,
        headers={"Content-Type": "application/json"},
    )
    assert huge_r.status_code == 413

    # 4. Missing Idempotency-Key rejected (422)
    no_idem = await client.post(
        inbound_path,
        content=body_bytes,
        headers={
            "Content-Type": "application/json",
            "X-Nexora-Event": "order.created",
            "X-Nexora-Timestamp": str(now_ts),
            "X-Nexora-Signature": valid_sig,
        },
    )
    assert no_idem.status_code == 422

    # 5. Concurrent duplicate deliveries with same Idempotency-Key -> ONLY ONE executes workflow!
    req_headers = {
        "Content-Type": "application/json",
        "X-Nexora-Event": "order.created",
        "X-Nexora-Timestamp": str(now_ts),
        "X-Nexora-Signature": valid_sig,
        "Idempotency-Key": "evt-concurrent-001",
    }
    r1, r2 = await asyncio.gather(
        client.post(inbound_path, content=body_bytes, headers=req_headers),
        client.post(inbound_path, content=body_bytes, headers=req_headers),
    )
    assert r1.status_code == 202 and r2.status_code == 202
    statuses = sorted([r1.json()["data"]["status"], r2.json()["data"]["status"]])
    assert statuses == ["DUPLICATE", "RECEIVED"]

    # Confirm ONLY ONE operational task was created (zero duplicates!)
    tasks = (await client.get("/api/v1/ops/tasks", headers=headers)).json()["data"]
    assert len(tasks) == 1

    # 6. Same Idempotency-Key with DIFFERENT payload -> 409 Conflict!
    diff_body = json.dumps({"order_id": "ORD-DIFFERENT"}).encode("utf-8")
    diff_sig = compute_webhook_hmac_signature(raw_secret, now_ts, diff_body)
    conflict_r = await client.post(
        inbound_path,
        content=diff_body,
        headers={
            "Content-Type": "application/json",
            "X-Nexora-Event": "order.created",
            "X-Nexora-Timestamp": str(now_ts),
            "X-Nexora-Signature": diff_sig,
            "Idempotency-Key": "evt-concurrent-001",
        },
    )
    assert conflict_r.status_code == 409

    # 7. Outbound webhook: idempotent retry recovers after transient 503; non-idempotent does NOT retry!
    out_wh = (
        await client.post(
            "/api/v1/integrations/webhooks",
            headers=headers,
            json={
                "direction": "OUTBOUND",
                "name": "Partner Outbound Hook",
                "slug": "partner-out",
                "target_url": "http://127.0.0.1:9998/hook",
                "trusted_local_infra": True,
                "vault_secret_id": sec["id"],
                "max_retries": 2,
            },
        )
    ).json()["data"]

    call_count = 0

    def _flaky_receiver(req: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        assert req.headers.get("x-nexora-signature", "").startswith("sha256=")
        if call_count == 1:
            return httpx.Response(503, text="Temporary unavailable")
        return httpx.Response(200, json={"ok": True})

    ctx = AuthContext(
        user_id=admin["user"]["user_id"],
        email=admin["user"]["email"],
        full_name=admin["user"]["full_name"],
        organization_id=admin["user"]["active_organization"]["id"],
        organization_name=admin["user"]["active_organization"]["name"],
        role=RoleName.TENANT_ADMIN,
        permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
        request_id="req-out-wh",
    )
    async with test_app.state.db_manager.session_factory() as db:
        deliv_ok = await IntegrationHubService.dispatch_outbound_webhook(
            db,
            ctx=ctx,
            webhook_id=out_wh["id"],
            payload=OutboundWebhookDispatchRequest(
                event_type="task.completed",
                payload={"task_id": "t1"},
                idempotency_key="out-idem-1",
                is_idempotent_operation=True,
            ),
            settings=test_app.state.settings,
            vault_cipher=test_app.state.vault_cipher,
            transport_override=httpx.MockTransport(_flaky_receiver),
        )
        assert deliv_ok.status == "DELIVERED"
        assert deliv_ok.attempt_count == 2

        # Non-idempotent fails on first 503 without auto-retrying
        call_count = 0
        deliv_no_retry = await IntegrationHubService.dispatch_outbound_webhook(
            db,
            ctx=ctx,
            webhook_id=out_wh["id"],
            payload=OutboundWebhookDispatchRequest(
                event_type="payment.notify",
                payload={"ref": "p1"},
                idempotency_key="out-non-idem-1",
                is_idempotent_operation=False,
            ),
            settings=test_app.state.settings,
            vault_cipher=test_app.state.vault_cipher,
            transport_override=httpx.MockTransport(_flaky_receiver),
        )
        assert deliv_no_retry.status == "FAILED"
        assert deliv_no_retry.attempt_count == 1
