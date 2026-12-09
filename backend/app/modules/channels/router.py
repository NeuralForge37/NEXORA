"""FastAPI routers for Telegram Bot, Gmail Workspace, and Unified Omnichannel Inbox."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.modules.channels.schemas import (
    GmailConnectionResponse,
    GmailConnectRequest,
    GmailDraftRequest,
    GmailIngestSampleRequest,
    InboxConversationResponse,
    InboxMessageResponse,
    InboxReplyRequest,
    InboxSuggestReplyRequest,
    InboxUpdateRequest,
    TelegramConnectionResponse,
    TelegramConnectionTestResponse,
    TelegramConnectRequest,
    TelegramSendRequest,
    WebChatIngestRequest,
)
from app.modules.channels.service import (
    GmailWorkspaceService,
    TelegramBotService,
    UnifiedInboxService,
)

telegram_router = APIRouter(prefix="/telegram", tags=["telegram"])
gmail_router = APIRouter(prefix="/gmail", tags=["gmail"])
inbox_router = APIRouter(prefix="/inbox", tags=["inbox"])


# --- Telegram Bot Endpoints ---
@telegram_router.get("/connections", response_model=list[TelegramConnectionResponse])
async def list_telegram_connections(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[TelegramConnectionResponse]:
    return await TelegramBotService.list_connections(db, organization_id=ctx.organization_id)


@telegram_router.post("/connections", response_model=TelegramConnectionResponse)
async def connect_telegram_bot(
    payload: TelegramConnectRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelegramConnectionResponse:
    return await TelegramBotService.connect_bot(
        db, ctx=ctx, cipher=request.app.state.vault_cipher, payload=payload
    )


@telegram_router.post(
    "/connections/{connection_id}/test", response_model=TelegramConnectionTestResponse
)
async def test_telegram_connection(
    connection_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TelegramConnectionTestResponse:
    return await TelegramBotService.test_connection(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        settings=request.app.state.settings,
        connection_id=connection_id,
    )


@telegram_router.post("/connections/{connection_id}/send")
async def send_telegram_message(
    connection_id: str,
    payload: TelegramSendRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    return await TelegramBotService.send_message(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        settings=request.app.state.settings,
        connection_id=connection_id,
        payload=payload,
    )


@telegram_router.delete("/connections/{connection_id}")
async def disconnect_telegram_bot(
    connection_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    return await TelegramBotService.disconnect_bot(db, ctx=ctx, connection_id=connection_id)


@telegram_router.post("/webhook/{connection_id}")
async def receive_telegram_webhook(
    connection_id: str,
    update_payload: dict[str, Any],
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_telegram_bot_api_secret_token: Annotated[
        str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")
    ] = None,
) -> dict[str, Any]:
    """Telegram Bot API webhook receiver protected by constant-time secret token validation."""
    return await TelegramBotService.process_webhook(
        db,
        connection_id=connection_id,
        secret_token_header=x_telegram_bot_api_secret_token,
        update_payload=update_payload,
        settings=request.app.state.settings,
        cipher=request.app.state.vault_cipher,
    )


# --- Gmail / Google Workspace Endpoints ---
@gmail_router.get("/connections", response_model=list[GmailConnectionResponse])
async def list_gmail_connections(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GmailConnectionResponse]:
    return await GmailWorkspaceService.list_connections(db, organization_id=ctx.organization_id)


@gmail_router.post("/connections", response_model=GmailConnectionResponse)
async def connect_gmail_account(
    payload: GmailConnectRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GmailConnectionResponse:
    return await GmailWorkspaceService.connect_account(
        db, ctx=ctx, cipher=request.app.state.vault_cipher, payload=payload
    )


@gmail_router.post("/connections/{connection_id}/test")
async def test_gmail_connection(
    connection_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    return await GmailWorkspaceService.test_connection(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        settings=request.app.state.settings,
        connection_id=connection_id,
    )


@gmail_router.post("/connections/{connection_id}/ingest", response_model=InboxConversationResponse)
async def ingest_gmail_message(
    connection_id: str,
    payload: GmailIngestSampleRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxConversationResponse:
    return await GmailWorkspaceService.ingest_and_classify_email(
        db, ctx=ctx, connection_id=connection_id, payload=payload
    )


@gmail_router.post("/connections/{connection_id}/drafts", response_model=InboxMessageResponse)
async def create_gmail_draft(
    connection_id: str,
    payload: GmailDraftRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxMessageResponse:
    return await GmailWorkspaceService.create_draft(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        settings=request.app.state.settings,
        connection_id=connection_id,
        payload=payload,
    )


@gmail_router.post("/drafts/{message_id}/approve-send", response_model=InboxMessageResponse)
async def approve_and_send_gmail_draft(
    message_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_DECIDE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxMessageResponse:
    return await GmailWorkspaceService.approve_and_send_draft(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        settings=request.app.state.settings,
        message_id=message_id,
    )


@gmail_router.delete("/connections/{connection_id}")
async def revoke_gmail_connection(
    connection_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CONNECTORS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    return await GmailWorkspaceService.revoke_connection(db, ctx=ctx, connection_id=connection_id)


# --- Unified Omnichannel Inbox Endpoints ---
@inbox_router.get("/channels")
async def get_inbox_channels_status(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    return await UnifiedInboxService.get_channels_status(db, organization_id=ctx.organization_id)


@inbox_router.get("/conversations", response_model=list[InboxConversationResponse])
async def list_inbox_conversations(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    channel: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> list[InboxConversationResponse]:
    return await UnifiedInboxService.list_conversations(
        db, organization_id=ctx.organization_id, channel=channel, status=status, search=search
    )


@inbox_router.patch("/conversations/{conversation_id}", response_model=InboxConversationResponse)
async def update_inbox_conversation(
    conversation_id: str,
    payload: InboxUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxConversationResponse:
    return await UnifiedInboxService.update_conversation(
        db, ctx=ctx, conversation_id=conversation_id, payload=payload
    )


@inbox_router.post(
    "/conversations/{conversation_id}/suggest-reply", response_model=InboxConversationResponse
)
async def suggest_inbox_ai_reply(
    conversation_id: str,
    payload: InboxSuggestReplyRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxConversationResponse:
    return await UnifiedInboxService.suggest_ai_reply(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        cipher=request.app.state.vault_cipher,
        conversation_id=conversation_id,
        payload=payload,
    )


@inbox_router.post("/conversations/{conversation_id}/reply", response_model=InboxMessageResponse)
async def send_inbox_reply(
    conversation_id: str,
    payload: InboxReplyRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxMessageResponse:
    return await UnifiedInboxService.send_reply(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        cipher=request.app.state.vault_cipher,
        conversation_id=conversation_id,
        payload=payload,
    )


@inbox_router.post(
    "/conversations/{conversation_id}/handoff", response_model=InboxConversationResponse
)
async def handoff_inbox_conversation(
    conversation_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
    reason: Annotated[str, Query(max_length=300)] = "Escalated for human operator review.",
) -> InboxConversationResponse:
    return await UnifiedInboxService.handoff_to_human(
        db, ctx=ctx, conversation_id=conversation_id, reason=reason
    )


@inbox_router.post("/web-chat", response_model=InboxConversationResponse)
async def ingest_web_chat_message(
    payload: WebChatIngestRequest,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.NOTIFICATIONS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InboxConversationResponse:
    return await UnifiedInboxService.ingest_web_chat(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        cipher=request.app.state.vault_cipher,
        payload=payload,
    )
