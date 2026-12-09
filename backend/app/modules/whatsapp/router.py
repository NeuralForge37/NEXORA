"""FastAPI router for Module 11 (WhatsApp Business Communication Hub)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.core.rate_limit import InMemorySlidingWindowLimiter, RedisSlidingWindowLimiter
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.whatsapp.schemas import (
    WhatsAppAccountCreateRequest,
    WhatsAppApprovalDecisionRequest,
    WhatsAppConsentUpsertRequest,
    WhatsAppHandoffRequest,
    WhatsAppSendMessageRequest,
    WhatsAppSimulateInboundRequest,
    WhatsAppTemplateCreateRequest,
)
from app.modules.whatsapp.service import WhatsAppService

router = APIRouter(prefix="/whatsapp", tags=["WhatsApp Business Hub"])


@router.get("/accounts")
async def list_whatsapp_accounts(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await WhatsAppService.list_accounts(db, ctx=ctx)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/accounts", status_code=status.HTTP_201_CREATED)
async def create_whatsapp_account(
    request: Request,
    payload: WhatsAppAccountCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.create_account(db, ctx=ctx, payload=payload)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.environment_mode,
    )


@router.post("/accounts/{account_id}/test-connection")
async def test_whatsapp_account_connection(
    account_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await WhatsAppService.test_connection(
        db,
        ctx=ctx,
        account_id=account_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=str(result.get("environment_mode") or request.app.state.settings.default_execution_mode),
    )


@router.get("/templates")
async def list_whatsapp_templates(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    account_id: str | None = Query(default=None),
):
    rows = await WhatsAppService.list_templates(db, ctx=ctx, account_id=account_id)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_whatsapp_template(
    request: Request,
    payload: WhatsAppTemplateCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.create_template(db, ctx=ctx, payload=payload)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/consents")
async def list_whatsapp_consents(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await WhatsAppService.list_consents(db, ctx=ctx)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/consents", status_code=status.HTTP_201_CREATED)
async def upsert_whatsapp_consent(
    request: Request,
    payload: WhatsAppConsentUpsertRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.upsert_consent(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/conversations")
async def list_whatsapp_conversations(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    account_id: str | None = Query(default=None),
):
    rows = await WhatsAppService.list_conversations(db, ctx=ctx, account_id=account_id)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/conversations/{conversation_id}/handoff")
async def handoff_whatsapp_conversation(
    conversation_id: str,
    request: Request,
    payload: WhatsAppHandoffRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_SEND))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.handoff_conversation(
        db,
        ctx=ctx,
        conversation_id=conversation_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/conversations/{conversation_id}/route-agent")
async def route_whatsapp_conversation_to_agent(
    conversation_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    agent_id: str | None = Query(default=None),
):
    row = await WhatsAppService.route_conversation_to_agent(
        db,
        ctx=ctx,
        conversation_id=conversation_id,
        agent_id=agent_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.get("/messages")
async def list_whatsapp_messages(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
):
    rows = await WhatsAppService.list_messages(
        db, ctx=ctx, conversation_id=conversation_id, status_filter=status_filter
    )
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/messages/send", status_code=status.HTTP_201_CREATED)
async def send_whatsapp_message(
    request: Request,
    payload: WhatsAppSendMessageRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_SEND))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.send_message(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.post("/messages/{message_id}/approve")
async def approve_whatsapp_message(
    message_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.approve_message(
        db,
        ctx=ctx,
        message_id=message_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.post("/messages/{message_id}/reject")
async def reject_whatsapp_message(
    message_id: str,
    request: Request,
    payload: WhatsAppApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await WhatsAppService.reject_message(
        db, ctx=ctx, message_id=message_id, payload=payload
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.post("/messages/{message_id}/retry")
async def retry_whatsapp_message(
    message_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_SEND))],
    db: Annotated[AsyncSession, Depends(get_db)],
    clear_sim_fail_marker: bool = Query(default=True),
):
    row = await WhatsAppService.retry_message(
        db,
        ctx=ctx,
        message_id=message_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
        clear_sim_fail_marker=clear_sim_fail_marker,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.execution_mode,
    )


@router.post("/simulate/inbound", status_code=status.HTTP_201_CREATED)
async def simulate_whatsapp_inbound(
    request: Request,
    payload: WhatsAppSimulateInboundRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WHATSAPP_SEND))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await WhatsAppService.simulate_inbound_message(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION",
    )


@router.get("/webhooks/{account_id}", response_class=PlainTextResponse)
async def verify_meta_whatsapp_webhook(
    account_id: str,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    challenge = await WhatsAppService.verify_webhook_challenge(
        db,
        account_id=account_id,
        hub_mode=hub_mode,
        hub_verify_token=hub_verify_token,
        hub_challenge=hub_challenge,
        vault_cipher=request.app.state.vault_cipher,
        request_id=req_id,
    )
    return PlainTextResponse(content=challenge, status_code=status.HTTP_200_OK)


@router.post("/webhooks/{account_id}")
async def receive_meta_whatsapp_webhook(
    account_id: str,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
):
    settings = request.app.state.settings
    if settings.rate_limit_enabled:
        limiter: InMemorySlidingWindowLimiter | RedisSlidingWindowLimiter = (
            request.app.state.rate_limiter
        )
        client_host = request.client.host if request.client else "unknown"
        limit, remaining, reset_at, backend_name = await limiter.check_async(
            key=f"whatsapp_webhook:{account_id}:{client_host}",
            max_requests=settings.whatsapp_rate_limit_max_requests,
            window_seconds=settings.whatsapp_rate_limit_window_seconds,
            fail_mode="closed",
        )
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(reset_at)
        response.headers["X-RateLimit-Backend"] = backend_name

    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    raw_body = await request.body()
    db_manager = request.app.state.db_manager
    if db_manager.is_sqlite:
        async with db_manager.sqlite_write_lock:
            result = await WhatsAppService.process_inbound_webhook(
                db,
                account_id=account_id,
                raw_body=raw_body,
                signature_header=x_hub_signature_256,
                settings=settings,
                vault_cipher=request.app.state.vault_cipher,
                request_id=req_id,
            )
    else:
        result = await WhatsAppService.process_inbound_webhook(
            db,
            account_id=account_id,
            raw_body=raw_body,
            signature_header=x_hub_signature_256,
            settings=settings,
            vault_cipher=request.app.state.vault_cipher,
            request_id=req_id,
        )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )
