"""API router for Module 13 (API Connectors, Inbound/Outbound Webhooks & Deliveries)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.integrations.schemas import (
    APIConnectorCreateRequest,
    APIConnectorExecuteRequest,
    OutboundWebhookDispatchRequest,
    WebhookEndpointCreateRequest,
)
from app.modules.integrations.service import IntegrationHubService

router = APIRouter(prefix="/integrations", tags=["API & Webhook Integration Hub"])


@router.get("/connectors")
async def list_connectors(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
):
    items = await IntegrationHubService.list_connectors(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/connectors", status_code=status.HTTP_201_CREATED)
async def create_connector(
    request: Request,
    payload: APIConnectorCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await IntegrationHubService.create_connector(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/connectors/{connector_id}/disable")
async def disable_connector(
    request: Request,
    connector_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_DISABLE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await IntegrationHubService.disable_connector(db, ctx=ctx, connector_id=connector_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/connectors/{connector_id}/execute")
async def execute_connector(
    request: Request,
    connector_id: str,
    payload: APIConnectorExecuteRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await IntegrationHubService.execute_connector_request(
        db,
        ctx=ctx,
        connector_id=connector_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/webhooks")
async def list_webhooks(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WEBHOOKS_HISTORY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    direction: Annotated[str | None, Query()] = None,
):
    items = await IntegrationHubService.list_webhooks(
        db, organization_id=ctx.organization_id, direction=direction
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/webhooks", status_code=status.HTTP_201_CREATED)
async def create_webhook(
    request: Request,
    payload: WebhookEndpointCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WEBHOOKS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await IntegrationHubService.create_webhook(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/webhooks/deliveries")
async def list_deliveries(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WEBHOOKS_HISTORY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    webhook_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    items = await IntegrationHubService.list_deliveries(
        db, organization_id=ctx.organization_id, webhook_id=webhook_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/webhooks/{webhook_id}/dispatch", status_code=status.HTTP_201_CREATED)
async def dispatch_outbound_webhook(
    request: Request,
    webhook_id: str,
    payload: OutboundWebhookDispatchRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WEBHOOKS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await IntegrationHubService.dispatch_outbound_webhook(
        db,
        ctx=ctx,
        webhook_id=webhook_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/webhooks/in/{webhook_id}", status_code=status.HTTP_202_ACCEPTED)
async def receive_inbound_webhook(
    request: Request,
    webhook_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_nexora_timestamp: Annotated[str | None, Header()] = None,
    x_nexora_signature: Annotated[str | None, Header()] = None,
    x_nexora_event: Annotated[str | None, Header()] = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    """HMAC-SHA256 signed inbound webhook receiver with replay & idempotency protection."""
    raw_body = await request.body()
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    res = await IntegrationHubService.receive_inbound_webhook(
        db,
        webhook_id=webhook_id,
        raw_body=raw_body,
        content_type=request.headers.get("content-type"),
        event_type=x_nexora_event,
        timestamp_header=x_nexora_timestamp,
        signature_header=x_nexora_signature,
        idempotency_key=idempotency_key,
        request_id=req_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
