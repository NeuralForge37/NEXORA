"""Tenant-isolated service layer for Module 13 (API Connectors, Signed Webhooks & Deliveries)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.integrations.http_client import (
    execute_safe_http_request,
    validate_connector_url,
    validate_endpoint_path_allowed,
    validate_http_methods,
)
from app.modules.integrations.idempotency import (
    IdempotencyService,
    compute_payload_digest,
)
from app.modules.integrations.models import (
    APIConnector,
    ConnectorAuthType,
    ConnectorStatus,
    WebhookDelivery,
    WebhookDeliveryStatus,
    WebhookDirection,
    WebhookEndpoint,
)
from app.modules.integrations.schemas import (
    APIConnectorCreateRequest,
    APIConnectorExecuteRequest,
    APIConnectorExecuteResponse,
    APIConnectorResponse,
    OutboundWebhookDispatchRequest,
    WebhookDeliveryResponse,
    WebhookEndpointCreateRequest,
    WebhookEndpointResponse,
)
from app.modules.mcp_gateway.security import DNSResolver, redact_mcp_payload
from app.modules.vault.models import VaultSecret
from app.modules.vault.service import VaultService
from app.modules.workspaces.models import Workspace


def compute_webhook_hmac_signature(secret: str, timestamp: int, raw_body: bytes) -> str:
    """Compute canonical `sha256=<hex>` HMAC-SHA256 signature over `<timestamp>.<raw_body>`."""
    msg = f"{timestamp}.".encode("ascii") + raw_body
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_hmac_signature(
    *,
    secret: str,
    timestamp_header: str | None,
    signature_header: str | None,
    raw_body: bytes,
    tolerance_seconds: int = 300,
    now_epoch: int | None = None,
) -> tuple[bool, str | None]:
    """Constant-time HMAC-SHA256 & replay-window verification."""
    if not timestamp_header or not signature_header:
        return False, "Missing required webhook signature or timestamp header."
    try:
        ts_val = int(timestamp_header.strip())
    except ValueError:
        return False, "Invalid X-Nexora-Timestamp header."

    ref_now = now_epoch if now_epoch is not None else int(time.time())
    if abs(ref_now - ts_val) > tolerance_seconds:
        return False, "Webhook timestamp outside allowed replay protection window."

    expected = compute_webhook_hmac_signature(secret, ts_val, raw_body)
    if not hmac.compare_digest(expected, signature_header.strip()):
        return False, "Webhook HMAC-SHA256 signature verification failed."
    return True, None


def _connector_to_resp(c: APIConnector) -> APIConnectorResponse:
    return APIConnectorResponse(
        id=c.id,
        organization_id=c.organization_id,
        workspace_id=c.workspace_id,
        name=c.name,
        slug=c.slug,
        description=c.description,
        base_url=c.base_url,
        auth_type=c.auth_type,
        auth_header_name=c.auth_header_name,
        vault_secret_id=c.vault_secret_id,
        allowed_methods=list(c.allowed_methods_json or []),
        allowed_endpoint_patterns=list(c.allowed_endpoint_patterns_json or []),
        environment_mode=c.environment_mode,
        trusted_local_infra=c.trusted_local_infra,
        timeout_seconds=c.timeout_seconds,
        max_response_bytes=c.max_response_bytes,
        rate_limit_per_minute=c.rate_limit_per_minute,
        status=c.status,
        health_status=c.health_status,
        last_tested_at=c.last_tested_at,
        last_error_summary=c.last_error_summary,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _webhook_to_resp(wh: WebhookEndpoint) -> WebhookEndpointResponse:
    return WebhookEndpointResponse(
        id=wh.id,
        organization_id=wh.organization_id,
        workspace_id=wh.workspace_id,
        direction=wh.direction,
        name=wh.name,
        slug=wh.slug,
        target_url=wh.target_url,
        trusted_local_infra=wh.trusted_local_infra,
        vault_secret_id=wh.vault_secret_id,
        signature_configured=bool(wh.vault_secret_id),
        allowed_events=list(wh.allowed_events_json or []),
        target_workflow_id=wh.target_workflow_id,
        environment_mode=wh.environment_mode,
        timeout_seconds=wh.timeout_seconds,
        max_retries=wh.max_retries,
        is_enabled=wh.is_enabled,
        inbound_path=(
            f"/api/v1/integrations/webhooks/in/{wh.id}"
            if wh.direction == WebhookDirection.INBOUND.value
            else None
        ),
        created_at=wh.created_at,
        updated_at=wh.updated_at,
    )


def _delivery_to_resp(d: WebhookDelivery) -> WebhookDeliveryResponse:
    return WebhookDeliveryResponse(
        id=d.id,
        organization_id=d.organization_id,
        workspace_id=d.workspace_id,
        webhook_id=d.webhook_id,
        direction=d.direction,
        event_type=d.event_type,
        idempotency_key=d.idempotency_key,
        payload_sha256=d.payload_sha256,
        signature_valid=d.signature_valid,
        status=d.status,
        attempt_count=d.attempt_count,
        http_status=d.http_status,
        response_summary=dict(d.response_summary_json or {}),
        error_message=d.error_message,
        workflow_run_id=d.workflow_run_id,
        created_at=d.created_at,
        completed_at=d.completed_at,
    )


async def _ensure_workspace(
    db: AsyncSession, *, organization_id: str, workspace_id: str | None
) -> str | None:
    if workspace_id is None:
        return None
    ws = await db.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.organization_id == organization_id,
        )
    )
    if ws is None:
        raise NotFoundError("Workspace not found in the active organization.")
    return ws.id


async def _ensure_vault_secret(
    db: AsyncSession, *, organization_id: str, vault_secret_id: str
) -> str:
    sec = await db.scalar(
        select(VaultSecret).where(
            VaultSecret.id == vault_secret_id,
            VaultSecret.organization_id == organization_id,
        )
    )
    if sec is None:
        raise NotFoundError("Vault secret not found in the active organization.")
    return sec.id


class IntegrationHubService:
    """Manages API connectors, signed inbound/outbound webhooks, and delivery reliability."""

    # ---- API Connectors ----
    @staticmethod
    async def create_connector(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: APIConnectorCreateRequest,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> APIConnectorResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        existing = await db.scalar(
            select(APIConnector).where(
                APIConnector.organization_id == ctx.organization_id,
                APIConnector.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"API connector slug '{payload.slug}' already exists.")

        validated_base = validate_connector_url(
            payload.base_url,
            environment_mode=payload.environment_mode,
            settings=settings,
            trusted_local_infra=payload.trusted_local_infra,
            dns_resolver=dns_resolver,
        )
        methods = validate_http_methods(payload.allowed_methods)

        secret_id: str | None = None
        if payload.auth_type != ConnectorAuthType.NONE:
            if not payload.vault_secret_id:
                raise ValidationDomainError(
                    f"Connector auth_type '{payload.auth_type.value}' requires a Vault secret (vault_secret_id)."
                )
            secret_id = await _ensure_vault_secret(
                db, organization_id=ctx.organization_id, vault_secret_id=payload.vault_secret_id
            )

        conn = APIConnector(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            description=payload.description.strip(),
            base_url=validated_base.rstrip("/"),
            auth_type=payload.auth_type.value,
            auth_header_name=payload.auth_header_name.strip(),
            vault_secret_id=secret_id,
            allowed_methods_json=methods,
            allowed_endpoint_patterns_json=list(payload.allowed_endpoint_patterns or ["/*"]),
            environment_mode=payload.environment_mode,
            trusted_local_infra=payload.trusted_local_infra,
            timeout_seconds=payload.timeout_seconds,
            max_response_bytes=payload.max_response_bytes,
            rate_limit_per_minute=payload.rate_limit_per_minute,
            status=ConnectorStatus.ENABLED.value,
            health_status="UNKNOWN",
            created_by=ctx.user_id,
        )
        db.add(conn)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                action="connector.registered",
                resource_type="api_connector",
                resource_id=conn.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conn.environment_mode,
                metadata={
                    "slug": conn.slug,
                    "auth_type": conn.auth_type,
                    "environment_mode": conn.environment_mode,
                },
            )
            await db.commit()

        await db.refresh(conn)
        return _connector_to_resp(conn)

    @staticmethod
    async def list_connectors(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None = None
    ) -> list[APIConnectorResponse]:
        stmt = (
            select(APIConnector)
            .where(APIConnector.organization_id == organization_id)
            .order_by(APIConnector.created_at.desc())
        )
        if workspace_id is not None:
            stmt = stmt.where(APIConnector.workspace_id == workspace_id)
        rows = (await db.scalars(stmt)).all()
        return [_connector_to_resp(r) for r in rows]

    @staticmethod
    async def get_connector(
        db: AsyncSession, *, organization_id: str, connector_id: str
    ) -> APIConnector:
        conn = await db.scalar(
            select(APIConnector).where(
                APIConnector.id == connector_id,
                APIConnector.organization_id == organization_id,
            )
        )
        if conn is None:
            raise NotFoundError("API connector not found in the active organization.")
        return conn

    @staticmethod
    async def disable_connector(
        db: AsyncSession, *, ctx: AuthContext, connector_id: str
    ) -> APIConnectorResponse:
        conn = await IntegrationHubService.get_connector(
            db, organization_id=ctx.organization_id, connector_id=connector_id
        )
        conn.status = ConnectorStatus.DISABLED.value
        conn.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=conn.workspace_id,
                actor_user_id=ctx.user_id,
                action="connector.disabled",
                resource_type="api_connector",
                resource_id=conn.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conn.environment_mode,
                metadata={"slug": conn.slug},
            )
            await db.commit()
        await db.refresh(conn)
        return _connector_to_resp(conn)

    @staticmethod
    async def execute_connector_request(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        connector_id: str,
        payload: APIConnectorExecuteRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> APIConnectorExecuteResponse:
        conn = await IntegrationHubService.get_connector(
            db, organization_id=ctx.organization_id, connector_id=connector_id
        )
        if conn.status != ConnectorStatus.ENABLED.value:
            raise ForbiddenError(f"API connector '{conn.slug}' is disabled.")

        method = payload.method.strip().upper()
        if method not in (conn.allowed_methods_json or []):
            raise ForbiddenError(
                f"HTTP method '{method}' is not permitted for connector '{conn.slug}'."
            )

        rel_path = validate_endpoint_path_allowed(
            payload.endpoint_path, list(conn.allowed_endpoint_patterns_json or [])
        )
        target_url = urljoin(conn.base_url + "/", rel_path.lstrip("/"))

        # Strip any forbidden caller auth headers; inject ONLY connector's Vault secret
        safe_headers: dict[str, str] = {
            k: v
            for k, v in payload.headers.items()
            if k.lower() not in {"authorization", "cookie", "x-api-key", conn.auth_header_name.lower()}
        }
        if conn.auth_type != ConnectorAuthType.NONE.value:
            if not conn.vault_secret_id or vault_cipher is None:
                raise ValidationDomainError(
                    f"Connector '{conn.slug}' requires Vault credentials to execute."
                )
            secret_val = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=conn.vault_secret_id,
                cipher=vault_cipher,
                actor_user_id=ctx.user_id,
                purpose=f"api_connector:{conn.slug}",
                request_id=ctx.request_id,
                execution_mode=conn.environment_mode,
            )
            if conn.auth_type == ConnectorAuthType.BEARER_VAULT.value:
                safe_headers[conn.auth_header_name] = (
                    secret_val if secret_val.lower().startswith("bearer ") else f"Bearer {secret_val}"
                )
            else:
                safe_headers[conn.auth_header_name] = secret_val

        try:
            resp = await execute_safe_http_request(
                url=target_url,
                method=method,
                environment_mode=conn.environment_mode,
                settings=settings,
                trusted_local_infra=conn.trusted_local_infra,
                headers=safe_headers,
                json_body=payload.json_body,
                timeout_seconds=conn.timeout_seconds,
                max_response_bytes=conn.max_response_bytes,
                dns_resolver=dns_resolver,
                transport_override=transport_override,
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            conn.health_status = "UNHEALTHY"
            conn.last_error_summary = f"Request timed out after {conn.timeout_seconds}s"
            conn.last_tested_at = utcnow()
            await db.commit()
            raise AppError(
                504,
                "https://nexora.local/errors/connector-timeout",
                "Connector Timeout",
                f"API connector '{conn.slug}' timed out after {conn.timeout_seconds} second(s).",
            ) from exc
        except httpx.HTTPError as exc:
            conn.health_status = "UNHEALTHY"
            conn.last_error_summary = str(exc)[:300]
            conn.last_tested_at = utcnow()
            await db.commit()
            raise AppError(
                502,
                "https://nexora.local/errors/connector-network",
                "Connector Network Error",
                f"API connector '{conn.slug}' failed: {exc}",
            ) from exc

        conn.health_status = "HEALTHY" if 200 <= resp.status_code < 400 else "DEGRADED"
        conn.last_tested_at = utcnow()
        conn.last_error_summary = None if resp.status_code < 400 else f"HTTP {resp.status_code}"

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=conn.workspace_id,
                actor_user_id=ctx.user_id,
                action="connector.executed",
                resource_type="api_connector",
                resource_id=conn.id,
                outcome=AuditOutcome.SUCCESS if resp.status_code < 400 else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=conn.environment_mode,
                metadata={
                    "slug": conn.slug,
                    "method": method,
                    "path": rel_path,
                    "http_status": resp.status_code,
                    "byte_length": resp.byte_length,
                },
            )
            await db.commit()

        return APIConnectorExecuteResponse(
            connector_id=conn.id,
            status_code=resp.status_code,
            byte_length=resp.byte_length,
            headers_summary=resp.headers_summary,
            body_json=resp.body_json,
            body_text=resp.body_text,
        )

    # ---- Webhooks ----
    @staticmethod
    async def create_webhook(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WebhookEndpointCreateRequest,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> WebhookEndpointResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        secret_id = await _ensure_vault_secret(
            db, organization_id=ctx.organization_id, vault_secret_id=payload.vault_secret_id
        )
        existing = await db.scalar(
            select(WebhookEndpoint).where(
                WebhookEndpoint.organization_id == ctx.organization_id,
                WebhookEndpoint.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"Webhook slug '{payload.slug}' already exists.")

        validated_target: str | None = None
        if payload.direction == WebhookDirection.OUTBOUND:
            if not payload.target_url:
                raise ValidationDomainError("Outbound webhooks require a target_url.")
            validated_target = validate_connector_url(
                payload.target_url,
                environment_mode=payload.environment_mode,
                settings=settings,
                trusted_local_infra=payload.trusted_local_infra,
                dns_resolver=dns_resolver,
            )

        wh = WebhookEndpoint(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            direction=payload.direction.value,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            target_url=validated_target,
            trusted_local_infra=payload.trusted_local_infra,
            vault_secret_id=secret_id,
            allowed_events_json=list(payload.allowed_events or ["*"]),
            target_workflow_id=payload.target_workflow_id,
            environment_mode=payload.environment_mode,
            timeout_seconds=payload.timeout_seconds,
            max_retries=payload.max_retries,
            is_enabled=True,
            created_by=ctx.user_id,
        )
        db.add(wh)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                action="webhook.registered",
                resource_type="webhook_endpoint",
                resource_id=wh.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=wh.environment_mode,
                metadata={"slug": wh.slug, "direction": wh.direction},
            )
            await db.commit()

        await db.refresh(wh)
        return _webhook_to_resp(wh)

    @staticmethod
    async def list_webhooks(
        db: AsyncSession, *, organization_id: str, direction: str | None = None
    ) -> list[WebhookEndpointResponse]:
        stmt = (
            select(WebhookEndpoint)
            .where(WebhookEndpoint.organization_id == organization_id)
            .order_by(WebhookEndpoint.created_at.desc())
        )
        if direction is not None:
            stmt = stmt.where(WebhookEndpoint.direction == direction)
        rows = (await db.scalars(stmt)).all()
        return [_webhook_to_resp(r) for r in rows]

    @staticmethod
    async def list_deliveries(
        db: AsyncSession, *, organization_id: str, webhook_id: str | None = None, limit: int = 30
    ) -> list[WebhookDeliveryResponse]:
        stmt = (
            select(WebhookDelivery)
            .where(WebhookDelivery.organization_id == organization_id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        )
        if webhook_id is not None:
            stmt = stmt.where(WebhookDelivery.webhook_id == webhook_id)
        rows = (await db.scalars(stmt)).all()
        return [_delivery_to_resp(r) for r in rows]

    @staticmethod
    async def receive_inbound_webhook(
        db: AsyncSession,
        *,
        webhook_id: str,
        raw_body: bytes,
        content_type: str | None,
        event_type: str | None,
        timestamp_header: str | None,
        signature_header: str | None,
        idempotency_key: str | None,
        request_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> WebhookDeliveryResponse:
        wh = await db.scalar(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == webhook_id,
                WebhookEndpoint.direction == WebhookDirection.INBOUND.value,
            )
        )
        if wh is None or not wh.is_enabled:
            raise NotFoundError("Inbound webhook endpoint not found or disabled.")

        # 1. Body size & Content-Type validation
        if len(raw_body) > settings.webhook_max_body_bytes:
            raise AppError(
                413,
                "https://nexora.local/errors/payload-too-large",
                "Payload Too Large",
                f"Webhook body exceeds max size ({settings.webhook_max_body_bytes} bytes).",
            )
        ct = (content_type or "").lower()
        if not ct.startswith("application/json"):
            raise AppError(
                415,
                "https://nexora.local/errors/unsupported-media-type",
                "Unsupported Media Type",
                "Inbound webhooks require 'Content-Type: application/json'.",
            )

        payload_sha = compute_payload_digest(raw_body)
        evt = (event_type or "").strip() or "unknown"
        guard_key = (idempotency_key or "").strip() or payload_sha

        async with IdempotencyService.key_guard(
            wh.organization_id, f"inbound_webhook:{wh.id}", guard_key
        ):
            # 2. Fetch HMAC secret from Vault & verify constant-time signature + replay window
            secret_val = await VaultService.decrypt_secret_internal(
                db,
                organization_id=wh.organization_id,
                secret_id=wh.vault_secret_id,
                cipher=vault_cipher,
                actor_user_id=None,
                purpose=f"inbound_webhook_verify:{wh.slug}",
                request_id=request_id,
                execution_mode=wh.environment_mode,
            )
            sig_ok, sig_err = verify_webhook_hmac_signature(
                secret=secret_val,
                timestamp_header=timestamp_header,
                signature_header=signature_header,
                raw_body=raw_body,
                tolerance_seconds=settings.webhook_timestamp_tolerance_seconds,
            )
            if not sig_ok:
                delivery = WebhookDelivery(
                    id=new_uuid(),
                    organization_id=wh.organization_id,
                    workspace_id=wh.workspace_id,
                    webhook_id=wh.id,
                    direction=WebhookDirection.INBOUND.value,
                    event_type=evt,
                    idempotency_key=idempotency_key,
                    payload_sha256=payload_sha,
                    signature_valid=False,
                    status=WebhookDeliveryStatus.REJECTED.value,
                    attempt_count=1,
                    error_message=sig_err,
                    completed_at=utcnow(),
                )
                db.add(delivery)
                await db.flush()
                async with AuditService.org_chain_guard(wh.organization_id):
                    await AuditService.append_event(
                        db,
                        organization_id=wh.organization_id,
                        workspace_id=wh.workspace_id,
                        actor_user_id=None,
                        action="webhook.signature.rejected",
                        resource_type="webhook_delivery",
                        resource_id=delivery.id,
                        outcome=AuditOutcome.DENIED,
                        request_id=request_id,
                        execution_mode=wh.environment_mode,
                        metadata={"webhook_slug": wh.slug, "reason": sig_err},
                    )
                    await db.commit()
                raise UnauthorizedError(sig_err or "Invalid webhook signature.")

            # 3. Validate JSON & event allowlist
            try:
                parsed_payload = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise ValidationDomainError("Webhook body must be valid UTF-8 JSON.") from exc
            if not isinstance(parsed_payload, dict):
                raise ValidationDomainError("Webhook JSON payload must be an object.")

            allowed = list(wh.allowed_events_json or ["*"])
            if "*" not in allowed and evt not in allowed:
                raise ValidationDomainError(
                    f"Webhook event type '{evt}' is not allowed for endpoint '{wh.slug}'."
                )

            # 4. Organization-scoped Idempotency check (handles duplicate & payload conflict)
            claim = await IdempotencyService.claim(
                db,
                organization_id=wh.organization_id,
                source=f"inbound_webhook:{wh.id}",
                event_type=evt,
                idempotency_key=idempotency_key or "",
                payload_sha256=payload_sha,
                already_locked=True,
            )
            if claim.is_duplicate:
                dup = WebhookDelivery(
                    id=new_uuid(),
                    organization_id=wh.organization_id,
                    workspace_id=wh.workspace_id,
                    webhook_id=wh.id,
                    direction=WebhookDirection.INBOUND.value,
                    event_type=evt,
                    idempotency_key=idempotency_key,
                    payload_sha256=payload_sha,
                    signature_valid=True,
                    status=WebhookDeliveryStatus.DUPLICATE.value,
                    attempt_count=1,
                    response_summary_json=dict(claim.previous_result or {}),
                    workflow_run_id=(claim.previous_result or {}).get("workflow_run_id"),
                    completed_at=utcnow(),
                )
                db.add(dup)
                await db.commit()
                return _delivery_to_resp(dup)

            # 5. Optionally trigger linked published workflow
            triggered_run_id: str | None = None
            if wh.target_workflow_id:
                from app.modules.workflows.service import WorkflowService

                run_resp = await WorkflowService.execute_from_webhook(
                    db,
                    organization_id=wh.organization_id,
                    workspace_id=wh.workspace_id,
                    workflow_id=wh.target_workflow_id,
                    trigger_payload=parsed_payload,
                    request_id=request_id,
                    settings=settings,
                    vault_cipher=vault_cipher,
                )
                triggered_run_id = run_resp.id

            delivery = WebhookDelivery(
                id=new_uuid(),
                organization_id=wh.organization_id,
                workspace_id=wh.workspace_id,
                webhook_id=wh.id,
                direction=WebhookDirection.INBOUND.value,
                event_type=evt,
                idempotency_key=idempotency_key,
                payload_sha256=payload_sha,
                signature_valid=True,
                status=WebhookDeliveryStatus.RECEIVED.value,
                attempt_count=1,
                response_summary_json={"accepted": True, "workflow_run_id": triggered_run_id},
                workflow_run_id=triggered_run_id,
                completed_at=utcnow(),
            )
            db.add(delivery)
            await db.flush()
            await IdempotencyService.mark_completed(
                db,
                record_id=claim.record_id,
                result_ref={"delivery_id": delivery.id, "workflow_run_id": triggered_run_id},
            )
            async with AuditService.org_chain_guard(wh.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=wh.organization_id,
                    workspace_id=wh.workspace_id,
                    actor_user_id=None,
                    action="webhook.inbound.received",
                    resource_type="webhook_delivery",
                    resource_id=delivery.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=request_id,
                    execution_mode=wh.environment_mode,
                    metadata={
                        "webhook_slug": wh.slug,
                        "event_type": evt,
                        "workflow_run_id": triggered_run_id,
                    },
                )
                await db.commit()

            return _delivery_to_resp(delivery)

    @staticmethod
    async def dispatch_outbound_webhook(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        webhook_id: str,
        payload: OutboundWebhookDispatchRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> WebhookDeliveryResponse:
        wh = await db.scalar(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == webhook_id,
                WebhookEndpoint.organization_id == ctx.organization_id,
                WebhookEndpoint.direction == WebhookDirection.OUTBOUND.value,
            )
        )
        if wh is None or not wh.is_enabled or not wh.target_url:
            raise NotFoundError("Outbound webhook endpoint not found or disabled.")

        raw_bytes = json.dumps(payload.payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        payload_sha = compute_payload_digest(raw_bytes)

        claim = await IdempotencyService.claim(
            db,
            organization_id=ctx.organization_id,
            source=f"outbound_webhook:{wh.id}",
            event_type=payload.event_type,
            idempotency_key=payload.idempotency_key,
            payload_sha256=payload_sha,
        )
        if claim.is_duplicate:
            dup = WebhookDelivery(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=wh.workspace_id,
                webhook_id=wh.id,
                direction=WebhookDirection.OUTBOUND.value,
                event_type=payload.event_type,
                idempotency_key=payload.idempotency_key,
                payload_sha256=payload_sha,
                signature_valid=True,
                status=WebhookDeliveryStatus.DUPLICATE.value,
                attempt_count=0,
                response_summary_json=dict(claim.previous_result or {}),
                completed_at=utcnow(),
            )
            db.add(dup)
            await db.commit()
            return _delivery_to_resp(dup)

        secret_val = await VaultService.decrypt_secret_internal(
            db,
            organization_id=ctx.organization_id,
            secret_id=wh.vault_secret_id,
            cipher=vault_cipher,
            actor_user_id=ctx.user_id,
            purpose=f"outbound_webhook_sign:{wh.slug}",
            request_id=ctx.request_id,
            execution_mode=wh.environment_mode,
        )

        # Bounded retry ONLY when operation is explicitly idempotent!
        max_attempts = (1 + wh.max_retries) if payload.is_idempotent_operation else 1
        attempts = 0
        last_status: int | None = None
        last_error: str | None = None
        last_summary: dict[str, Any] = {}
        delivered = False

        for attempt in range(1, max_attempts + 1):
            attempts = attempt
            ts = int(time.time())
            sig = compute_webhook_hmac_signature(secret_val, ts, raw_bytes)
            headers = {
                "Content-Type": "application/json",
                "X-Nexora-Event": payload.event_type,
                "X-Nexora-Timestamp": str(ts),
                "X-Nexora-Signature": sig,
                "Idempotency-Key": payload.idempotency_key,
            }
            try:
                resp = await execute_safe_http_request(
                    url=wh.target_url,
                    method="POST",
                    environment_mode=wh.environment_mode,
                    settings=settings,
                    trusted_local_infra=wh.trusted_local_infra,
                    headers=headers,
                    raw_body=raw_bytes,
                    timeout_seconds=wh.timeout_seconds,
                    max_response_bytes=settings.connector_max_response_bytes,
                    dns_resolver=dns_resolver,
                    transport_override=transport_override,
                )
                last_status = resp.status_code
                last_summary = {
                    "http_status": resp.status_code,
                    "body_preview": redact_mcp_payload(resp.body_text, max_str_len=400),
                }
                if 200 <= resp.status_code < 300:
                    delivered = True
                    last_error = None
                    break
                last_error = f"HTTP {resp.status_code}"
            except (httpx.HTTPError, AppError, TimeoutError) as exc:
                last_error = str(getattr(exc, "detail", exc))[:300]

            if attempt < max_attempts:
                await asyncio.sleep(min(0.05 * attempt, 0.2))

        delivery_status = (
            WebhookDeliveryStatus.DELIVERED.value if delivered else WebhookDeliveryStatus.FAILED.value
        )
        delivery = WebhookDelivery(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=wh.workspace_id,
            webhook_id=wh.id,
            direction=WebhookDirection.OUTBOUND.value,
            event_type=payload.event_type,
            idempotency_key=payload.idempotency_key,
            payload_sha256=payload_sha,
            signature_valid=True,
            status=delivery_status,
            attempt_count=attempts,
            http_status=last_status,
            response_summary_json=last_summary,
            error_message=last_error,
            completed_at=utcnow(),
        )
        db.add(delivery)
        await db.flush()

        if delivered:
            await IdempotencyService.mark_completed(
                db, record_id=claim.record_id, result_ref={"delivery_id": delivery.id}
            )
        else:
            await IdempotencyService.mark_failed(
                db, record_id=claim.record_id, error_summary=last_error or "Delivery failed"
            )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=wh.workspace_id,
                actor_user_id=ctx.user_id,
                action="webhook.outbound.dispatched",
                resource_type="webhook_delivery",
                resource_id=delivery.id,
                outcome=AuditOutcome.SUCCESS if delivered else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=wh.environment_mode,
                metadata={
                    "webhook_slug": wh.slug,
                    "event_type": payload.event_type,
                    "attempts": attempts,
                    "http_status": last_status,
                },
            )
            await db.commit()

        return _delivery_to_resp(delivery)
