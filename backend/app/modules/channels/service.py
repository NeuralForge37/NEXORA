"""Real Omnichannel Services: Telegram Bot, Gmail Workspace, and Unified Inbox."""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher, mask_secret_value
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.channels.models import (
    ChannelConnectionStatus,
    ChannelType,
    GmailConnection,
    InboxConversation,
    InboxMessage,
    InboxStatus,
    TelegramBotConnection,
)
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
from app.modules.notifications.models import Notification
from app.modules.vault.schemas import SecretCreateRequest
from app.modules.vault.service import VaultService
from app.modules.whatsapp.models import (
    WhatsAppAccount,
    WhatsAppConversation,
    WhatsAppMessage,
)

_SECRET_PATTERN = re.compile(
    r"(nvapi-[A-Za-z0-9_-]{8,}|AIza[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9_-]{12,}|ya29\.[A-Za-z0-9_-]{12,}|\d{7,12}:[A-Za-z0-9_-]{20,})"
)
_EMAIL_MASK_RE = re.compile(r"([A-Za-z0-9._%+-]{2})[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def _redact_text(text: str) -> str:
    return _SECRET_PATTERN.sub("[REDACTED_SECRET]", text).strip()


def _mask_handle(value: str) -> str:
    cleaned = value.strip()
    if "@" in cleaned:
        return _EMAIL_MASK_RE.sub(r"\1***\2", cleaned)
    if len(cleaned) <= 4:
        return "***"
    return f"{cleaned[:2]}***{cleaned[-2:]}"


def _hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _classify_email(subject: str, body: str) -> tuple[str, str]:
    """Deterministic business triage for incoming emails (label, priority)."""
    haystack = f"{subject} {body}".lower()
    if any(k in haystack for k in ("urgent", "acil", "outage", "complaint", "şikayet", "refund", "iade")):
        return "COMPLAINT_URGENT", "URGENT"
    if any(k in haystack for k in ("invoice", "fatura", "payment", "ödeme", "billing")):
        return "BILLING", "HIGH"
    if any(k in haystack for k in ("quote", "teklif", "price", "fiyat", "demo", "sales", "satış")):
        return "SALES", "HIGH"
    if any(k in haystack for k in ("appointment", "randevu", "meeting", "toplantı", "schedule")):
        return "APPOINTMENT", "MEDIUM"
    return "SUPPORT", "MEDIUM"


def _tg_to_resp(
    row: TelegramBotConnection, *, webhook_secret_once: str | None = None
) -> TelegramConnectionResponse:
    return TelegramConnectionResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        name=row.name,
        bot_username=row.bot_username,
        masked_token_preview=row.masked_token_preview,
        webhook_path=f"/api/v1/telegram/webhook/{row.id}",
        webhook_secret_token=webhook_secret_once,
        default_agent_id=row.default_agent_id,
        auto_reply_enabled=row.auto_reply_enabled,
        environment_mode=row.environment_mode,
        connection_status=row.connection_status,
        last_tested_at=row.last_tested_at,
        last_error=row.last_error,
        created_at=row.created_at,
    )


def _gmail_to_resp(row: GmailConnection) -> GmailConnectionResponse:
    return GmailConnectionResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        account_email=row.account_email,
        scopes=row.scopes,
        require_approval_to_send=row.require_approval_to_send,
        default_agent_id=row.default_agent_id,
        environment_mode=row.environment_mode,
        connection_status=row.connection_status,
        last_tested_at=row.last_tested_at,
        last_error=row.last_error,
        created_at=row.created_at,
    )


def _msg_to_resp(msg: InboxMessage) -> InboxMessageResponse:
    return InboxMessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        direction=msg.direction,
        sender_type=msg.sender_type,
        content_redacted=msg.content_redacted,
        external_message_id=msg.external_message_id,
        approval_status=msg.approval_status,
        delivery_status=msg.delivery_status,
        execution_mode=msg.execution_mode,
        agent_execution_id=msg.agent_execution_id,
        metadata_json=dict(msg.metadata_json or {}),
        created_at=msg.created_at,
    )


def _conv_to_resp(
    conv: InboxConversation, messages: list[InboxMessage]
) -> InboxConversationResponse:
    return InboxConversationResponse(
        id=conv.id,
        organization_id=conv.organization_id,
        workspace_id=conv.workspace_id,
        channel=conv.channel,
        channel_connection_id=conv.channel_connection_id,
        external_thread_id=conv.external_thread_id,
        customer_name=conv.customer_name,
        customer_handle_masked=conv.customer_handle_masked,
        subject=conv.subject,
        status=conv.status,
        priority=conv.priority,
        assigned_user_id=conv.assigned_user_id,
        crm_contact_id=conv.crm_contact_id,
        labels=list(conv.labels_json or []),
        ai_summary=conv.ai_summary,
        ai_suggested_reply=conv.ai_suggested_reply,
        auto_reply_enabled=conv.auto_reply_enabled,
        environment_mode=conv.environment_mode,
        last_message_at=conv.last_message_at,
        messages=[_msg_to_resp(m) for m in messages],
    )


class TelegramBotService:
    """Tenant-isolated Telegram Bot lifecycle, webhook validation, and messaging."""

    API_BASE = "https://api.telegram.org"

    @staticmethod
    async def list_connections(
        db: AsyncSession, *, organization_id: str
    ) -> list[TelegramConnectionResponse]:
        rows = list(
            (
                await db.scalars(
                    select(TelegramBotConnection)
                    .where(TelegramBotConnection.organization_id == organization_id)
                    .order_by(TelegramBotConnection.created_at.desc())
                )
            ).all()
        )
        return [_tg_to_resp(r) for r in rows]

    @staticmethod
    async def connect_bot(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        payload: TelegramConnectRequest,
    ) -> TelegramConnectionResponse:
        token = payload.bot_token.strip()
        if ":" not in token or len(token) < 16:
            raise ValidationDomainError(
                "Telegram bot token must follow BotFather format '<bot_id>:<secret>'."
            )

        secret_meta = await VaultService.create_secret(
            db,
            ctx=ctx,
            cipher=cipher,
            payload=SecretCreateRequest(
                name=f"TELEGRAM_BOT_{new_uuid()[:8].upper()}",
                provider="telegram",
                description=f"Telegram Bot token for {payload.name}",
                secret_value=token,
                workspace_id=payload.workspace_id,
            ),
            execution_mode=payload.environment_mode,
        )

        webhook_secret = secrets.token_urlsafe(32)
        status = (
            ChannelConnectionStatus.SIMULATION.value
            if payload.environment_mode == "SIMULATION"
            else ChannelConnectionStatus.CONNECTED.value
        )
        row = TelegramBotConnection(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            name=payload.name.strip(),
            bot_token_secret_id=secret_meta.id,
            masked_token_preview=mask_secret_value(token),
            webhook_secret_hash=_hash_token(webhook_secret),
            default_agent_id=payload.default_agent_id,
            auto_reply_enabled=payload.auto_reply_enabled,
            environment_mode=payload.environment_mode,
            connection_status=status,
            created_by=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(row)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="telegram.bot.connected",
                resource_type="telegram_bot_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=payload.environment_mode,
                metadata={"name": row.name, "auto_reply_enabled": row.auto_reply_enabled},
            )
            await db.commit()
            await db.refresh(row)

        return _tg_to_resp(row, webhook_secret_once=webhook_secret)

    @classmethod
    async def test_connection(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        settings: Settings,
        connection_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> TelegramConnectionTestResponse:
        row = await db.scalar(
            select(TelegramBotConnection).where(
                TelegramBotConnection.id == connection_id,
                TelegramBotConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Telegram bot connection not found in this organization.")
        if not row.bot_token_secret_id:
            raise ValidationDomainError("Telegram bot token has been revoked.")

        now = utcnow()
        if row.environment_mode == "SIMULATION" and transport is None:
            row.connection_status = ChannelConnectionStatus.SIMULATION.value
            row.bot_username = row.bot_username or "nexora_sim_bot"
            row.last_tested_at = now
            row.last_error = None
            await db.commit()
            return TelegramConnectionTestResponse(
                connection_id=row.id,
                ok=True,
                status="SIMULATION",
                bot_username=row.bot_username,
                message="Simulation bot verified locally (no external Telegram API call performed).",
                tested_at=now,
            )

        if not settings.telegram_external_enabled and transport is None:
            row.last_tested_at = now
            row.last_error = "External Telegram API calls are disabled (TELEGRAM_EXTERNAL_ENABLED=false)."
            await db.commit()
            return TelegramConnectionTestResponse(
                connection_id=row.id,
                ok=False,
                status="BLOCKED_EXTERNAL_DISABLED",
                bot_username=row.bot_username,
                message=row.last_error,
                tested_at=now,
            )

        token = await VaultService.decrypt_secret_internal(
            db,
            organization_id=ctx.organization_id,
            secret_id=row.bot_token_secret_id,
            cipher=cipher,
            actor_user_id=ctx.user_id,
            purpose="telegram_get_me",
            request_id=ctx.request_id,
            execution_mode=row.environment_mode,
        )

        client_kwargs: dict[str, Any] = {"timeout": 10.0}
        if transport is not None:
            client_kwargs["transport"] = transport

        ok = False
        message = ""
        username: str | None = row.bot_username
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.get(f"{cls.API_BASE}/bot{token}/getMe")
            if resp.status_code == 200:
                body = resp.json()
                if body.get("ok") and isinstance(body.get("result"), dict):
                    ok = True
                    username = str(body["result"].get("username") or username or "")
                    row.bot_username = username or None
                    row.connection_status = ChannelConnectionStatus.CONNECTED.value
                    row.last_error = None
                    message = f"Telegram Bot API verified (@{username})."
                else:
                    row.connection_status = ChannelConnectionStatus.ERROR.value
                    message = _redact_text(str(body.get("description") or "Telegram getMe returned ok=false"))
                    row.last_error = message
            else:
                row.connection_status = ChannelConnectionStatus.ERROR.value
                message = f"Telegram API rejected credentials (HTTP {resp.status_code})."
                row.last_error = message
        except httpx.HTTPError as exc:
            row.connection_status = ChannelConnectionStatus.ERROR.value
            message = _redact_text(f"Telegram network failure: {exc}")
            row.last_error = message

        row.last_tested_at = now
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="telegram.bot.tested",
                resource_type="telegram_bot_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"ok": ok, "status": row.connection_status},
            )
            await db.commit()

        return TelegramConnectionTestResponse(
            connection_id=row.id,
            ok=ok,
            status=row.connection_status,
            bot_username=username,
            message=message,
            tested_at=now,
        )

    @staticmethod
    async def disconnect_bot(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        connection_id: str,
    ) -> dict[str, Any]:
        row = await db.scalar(
            select(TelegramBotConnection).where(
                TelegramBotConnection.id == connection_id,
                TelegramBotConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Telegram bot connection not found in this organization.")

        secret_id = row.bot_token_secret_id
        row.bot_token_secret_id = None
        row.connection_status = ChannelConnectionStatus.REVOKED.value
        row.auto_reply_enabled = False
        await db.commit()

        if secret_id:
            try:
                await VaultService.delete_secret(
                    db, ctx=ctx, secret_id=secret_id, execution_mode=row.environment_mode
                )
            except NotFoundError:
                pass

        return {"disconnected": True, "connection_id": connection_id, "status": "REVOKED"}

    @classmethod
    async def send_message(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        settings: Settings,
        connection_id: str,
        payload: TelegramSendRequest,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        row = await db.scalar(
            select(TelegramBotConnection).where(
                TelegramBotConnection.id == connection_id,
                TelegramBotConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Telegram bot connection not found in this organization.")
        if row.connection_status == ChannelConnectionStatus.REVOKED.value or not row.bot_token_secret_id:
            raise ValidationDomainError("Telegram bot connection is revoked.")

        delivery_status = "SIMULATED"
        ext_msg_id: str | None = f"tg_sim_{new_uuid()[:8]}"
        mode = row.environment_mode

        if (mode != "SIMULATION" and settings.telegram_external_enabled) or transport is not None:
            token = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=row.bot_token_secret_id,
                cipher=cipher,
                actor_user_id=ctx.user_id,
                purpose="telegram_send_message",
                request_id=ctx.request_id,
                execution_mode=mode,
            )
            client_kwargs: dict[str, Any] = {"timeout": 10.0}
            if transport is not None:
                client_kwargs["transport"] = transport
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    f"{cls.API_BASE}/bot{token}/sendMessage",
                    json={"chat_id": payload.chat_id, "text": payload.text},
                )
            if resp.status_code != 200 or not resp.json().get("ok"):
                raise ValidationDomainError(
                    f"Telegram sendMessage failed (HTTP {resp.status_code})."
                )
            body = resp.json()
            ext_msg_id = str(body.get("result", {}).get("message_id") or ext_msg_id)
            delivery_status = "SENT"

        if payload.conversation_id:
            conv = await db.scalar(
                select(InboxConversation).where(
                    InboxConversation.id == payload.conversation_id,
                    InboxConversation.organization_id == ctx.organization_id,
                )
            )
            if conv is not None:
                db.add(
                    InboxMessage(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        conversation_id=conv.id,
                        direction="OUTBOUND",
                        sender_type="HUMAN_OPERATOR",
                        content_redacted=_redact_text(payload.text),
                        external_message_id=ext_msg_id,
                        approval_status="APPROVED",
                        delivery_status=delivery_status,
                        execution_mode=mode,
                    )
                )
                conv.last_message_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="telegram.message.sent",
                resource_type="telegram_bot_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=mode,
                metadata={
                    "chat_id_masked": _mask_handle(payload.chat_id),
                    "delivery_status": delivery_status,
                    "external_message_id": ext_msg_id,
                },
            )
            await db.commit()

        return {
            "ok": True,
            "connection_id": row.id,
            "external_message_id": ext_msg_id,
            "delivery_status": delivery_status,
            "execution_mode": mode,
        }

    @classmethod
    async def process_webhook(
        cls,
        db: AsyncSession,
        *,
        connection_id: str,
        secret_token_header: str | None,
        update_payload: dict[str, Any],
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        """Verify X-Telegram-Bot-Api-Secret-Token, ingest into Unified Inbox, and optionally invoke AI agent."""
        row = await db.scalar(
            select(TelegramBotConnection).where(TelegramBotConnection.id == connection_id)
        )
        if row is None or row.connection_status == ChannelConnectionStatus.REVOKED.value:
            raise NotFoundError("Telegram bot connection not found or inactive.")

        if not secret_token_header or not hmac.compare_digest(
            _hash_token(secret_token_header.strip()), row.webhook_secret_hash
        ):
            raise UnauthorizedError("Invalid Telegram webhook secret token.")

        message = update_payload.get("message") or update_payload.get("edited_message") or {}
        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        chat_id = str(chat.get("id") or "")
        text = str(message.get("text") or "").strip()
        if not chat_id or not text:
            return {"accepted": True, "ignored": True, "reason": "No text message in update."}

        customer_name = (
            " ".join(
                part
                for part in [str(sender.get("first_name") or ""), str(sender.get("last_name") or "")]
                if part
            ).strip()
            or str(sender.get("username") or "Telegram User")
        )
        ext_msg_id = str(message.get("message_id") or new_uuid()[:8])

        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.organization_id == row.organization_id,
                InboxConversation.channel == ChannelType.TELEGRAM.value,
                InboxConversation.external_thread_id == chat_id,
            )
        )
        now = utcnow()
        if conv is None:
            conv = InboxConversation(
                id=new_uuid(),
                organization_id=row.organization_id,
                workspace_id=row.workspace_id,
                channel=ChannelType.TELEGRAM.value,
                channel_connection_id=row.id,
                external_thread_id=chat_id,
                customer_name=customer_name[:150],
                customer_handle_masked=_mask_handle(str(sender.get("username") or chat_id)),
                subject=f"Telegram chat ({row.name})",
                status=InboxStatus.OPEN.value,
                priority="MEDIUM",
                auto_reply_enabled=row.auto_reply_enabled,
                environment_mode=row.environment_mode,
                last_message_at=now,
            )
            db.add(conv)
            await db.flush()
        else:
            conv.last_message_at = now

        inbound = InboxMessage(
            id=new_uuid(),
            organization_id=row.organization_id,
            conversation_id=conv.id,
            direction="INBOUND",
            sender_type="CUSTOMER",
            content_redacted=_redact_text(text),
            external_message_id=ext_msg_id,
            approval_status="NONE",
            delivery_status="RECEIVED",
            execution_mode=row.environment_mode,
            metadata_json={"command": text.split()[0] if text.startswith("/") else None},
        )
        db.add(inbound)
        await db.flush()

        agent_exec_id: str | None = None
        reply_text: str | None = None
        auto_sent = False

        # Handle built-in Telegram commands deterministically
        if text.startswith("/start"):
            reply_text = f"Welcome to {row.name} on NEXORA. Send your question and our team will help."
        elif text.startswith("/help"):
            reply_text = "Available commands: /start, /help, /status — or type any business question."
        elif text.startswith("/status"):
            reply_text = f"NEXORA Telegram Bot '{row.name}' is active ({row.environment_mode})."
        elif row.default_agent_id:
            from app.core.rbac import ROLE_PERMISSIONS, RoleName

            webhook_ctx = AuthContext(
                user_id=row.created_by or "telegram-webhook",
                email="telegram-webhook@nexora.local",
                full_name="Telegram Webhook",
                organization_id=row.organization_id,
                organization_name="",
                role=RoleName.AGENT_OPERATOR,
                permissions=ROLE_PERMISSIONS[RoleName.AGENT_OPERATOR],
                request_id=f"tg-wh-{new_uuid()[:8]}",
            )
            try:
                exec_resp = await AgentService.run_agent(
                    db,
                    ctx=webhook_ctx,
                    agent_id=row.default_agent_id,
                    payload=AgentRunRequest(
                        input_text=text,
                        workspace_id=row.workspace_id,
                        session_id=f"tg:{conv.id}",
                    ),
                    settings=settings,
                    vault_cipher=cipher,
                )
                agent_exec_id = exec_resp.id
                reply_text = exec_resp.output_text
                conv.ai_suggested_reply = _redact_text(reply_text)
                conv.status = InboxStatus.AI_HANDLED.value if row.auto_reply_enabled else InboxStatus.OPEN.value
            except Exception as exc:  # noqa: BLE001
                conv.ai_summary = _redact_text(f"Agent routing failed: {exc}")

        if reply_text and row.auto_reply_enabled:
            outbound_delivery = "SIMULATED"
            if (
                (row.environment_mode != "SIMULATION" and settings.telegram_external_enabled)
                or transport is not None
            ) and row.bot_token_secret_id:
                token = await VaultService.decrypt_secret_internal(
                    db,
                    organization_id=row.organization_id,
                    secret_id=row.bot_token_secret_id,
                    cipher=cipher,
                    actor_user_id=row.created_by,
                    purpose="telegram_webhook_auto_reply",
                    request_id=f"tg-reply-{new_uuid()[:8]}",
                    execution_mode=row.environment_mode,
                )
                client_kwargs: dict[str, Any] = {"timeout": 10.0}
                if transport is not None:
                    client_kwargs["transport"] = transport
                async with httpx.AsyncClient(**client_kwargs) as client:
                    r = await client.post(
                        f"{cls.API_BASE}/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": reply_text},
                    )
                if r.status_code == 200 and r.json().get("ok"):
                    outbound_delivery = "SENT"
            db.add(
                InboxMessage(
                    id=new_uuid(),
                    organization_id=row.organization_id,
                    conversation_id=conv.id,
                    direction="OUTBOUND",
                    sender_type="AI_AGENT",
                    content_redacted=_redact_text(reply_text),
                    approval_status="AUTO_PERMITTED",
                    delivery_status=outbound_delivery,
                    execution_mode=row.environment_mode,
                    agent_execution_id=agent_exec_id,
                )
            )
            auto_sent = True

        async with AuditService.org_chain_guard(row.organization_id):
            await AuditService.append_event(
                db,
                organization_id=row.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=row.created_by,
                action="telegram.webhook.processed",
                resource_type="inbox_conversation",
                resource_id=conv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=f"tg-wh-{new_uuid()[:8]}",
                execution_mode=row.environment_mode,
                metadata={
                    "connection_id": row.id,
                    "agent_execution_id": agent_exec_id,
                    "auto_sent": auto_sent,
                },
            )
            await db.commit()

        return {
            "accepted": True,
            "conversation_id": conv.id,
            "agent_execution_id": agent_exec_id,
            "suggested_reply": conv.ai_suggested_reply,
            "auto_sent": auto_sent,
        }


class GmailWorkspaceService:
    """Tenant-isolated Gmail OAuth token lifecycle, triage, draft creation, and approval-gated send."""

    API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

    @staticmethod
    async def list_connections(
        db: AsyncSession, *, organization_id: str
    ) -> list[GmailConnectionResponse]:
        rows = list(
            (
                await db.scalars(
                    select(GmailConnection)
                    .where(GmailConnection.organization_id == organization_id)
                    .order_by(GmailConnection.created_at.desc())
                )
            ).all()
        )
        return [_gmail_to_resp(r) for r in rows]

    @staticmethod
    async def connect_account(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        payload: GmailConnectRequest,
    ) -> GmailConnectionResponse:
        access_meta = await VaultService.create_secret(
            db,
            ctx=ctx,
            cipher=cipher,
            payload=SecretCreateRequest(
                name=f"GMAIL_ACCESS_{new_uuid()[:8].upper()}",
                provider="gmail",
                description=f"Gmail OAuth access token for {payload.account_email}",
                secret_value=payload.access_token.strip(),
                workspace_id=payload.workspace_id,
            ),
            execution_mode=payload.environment_mode,
        )
        refresh_secret_id: str | None = None
        if payload.refresh_token:
            refresh_meta = await VaultService.create_secret(
                db,
                ctx=ctx,
                cipher=cipher,
                payload=SecretCreateRequest(
                    name=f"GMAIL_REFRESH_{new_uuid()[:8].upper()}",
                    provider="gmail",
                    description=f"Gmail OAuth refresh token for {payload.account_email}",
                    secret_value=payload.refresh_token.strip(),
                    workspace_id=payload.workspace_id,
                ),
                execution_mode=payload.environment_mode,
            )
            refresh_secret_id = refresh_meta.id

        status = (
            ChannelConnectionStatus.SIMULATION.value
            if payload.environment_mode == "SIMULATION"
            else ChannelConnectionStatus.CONNECTED.value
        )
        row = GmailConnection(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            account_email=payload.account_email.strip().lower(),
            access_token_secret_id=access_meta.id,
            refresh_token_secret_id=refresh_secret_id,
            require_approval_to_send=payload.require_approval_to_send,
            default_agent_id=payload.default_agent_id,
            environment_mode=payload.environment_mode,
            connection_status=status,
            created_by=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(row)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="gmail.connection.created",
                resource_type="gmail_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=payload.environment_mode,
                metadata={
                    "account_email_masked": _mask_handle(row.account_email),
                    "require_approval_to_send": row.require_approval_to_send,
                },
            )
            await db.commit()
            await db.refresh(row)

        return _gmail_to_resp(row)

    @classmethod
    async def test_connection(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        settings: Settings,
        connection_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        row = await db.scalar(
            select(GmailConnection).where(
                GmailConnection.id == connection_id,
                GmailConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Gmail connection not found in this organization.")
        if not row.access_token_secret_id or row.connection_status == ChannelConnectionStatus.REVOKED.value:
            raise ValidationDomainError("Gmail connection tokens have been revoked.")

        now = utcnow()
        if row.environment_mode == "SIMULATION" and transport is None:
            row.connection_status = ChannelConnectionStatus.SIMULATION.value
            row.last_tested_at = now
            row.last_error = None
            await db.commit()
            return {
                "connection_id": row.id,
                "ok": True,
                "status": "SIMULATION",
                "account_email": row.account_email,
                "message": "Simulation Gmail mailbox verified locally (no external Google API call made).",
                "tested_at": now.isoformat(),
            }

        if not settings.gmail_external_enabled and transport is None:
            row.last_tested_at = now
            row.last_error = "External Gmail API calls are disabled (GMAIL_EXTERNAL_ENABLED=false)."
            await db.commit()
            return {
                "connection_id": row.id,
                "ok": False,
                "status": "BLOCKED_EXTERNAL_DISABLED",
                "account_email": row.account_email,
                "message": row.last_error,
                "tested_at": now.isoformat(),
            }

        access_token = await VaultService.decrypt_secret_internal(
            db,
            organization_id=ctx.organization_id,
            secret_id=row.access_token_secret_id,
            cipher=cipher,
            actor_user_id=ctx.user_id,
            purpose="gmail_profile_check",
            request_id=ctx.request_id,
            execution_mode=row.environment_mode,
        )
        client_kwargs: dict[str, Any] = {"timeout": 10.0}
        if transport is not None:
            client_kwargs["transport"] = transport

        ok = False
        message = ""
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.get(
                    f"{cls.API_BASE}/profile",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            if resp.status_code == 200:
                data = resp.json()
                ok = True
                row.account_email = str(data.get("emailAddress") or row.account_email).lower()
                row.connection_status = ChannelConnectionStatus.CONNECTED.value
                row.last_error = None
                message = f"Gmail API verified ({row.account_email})."
            elif resp.status_code == 401:
                row.connection_status = ChannelConnectionStatus.EXPIRED.value
                message = "Gmail OAuth token expired or invalid (HTTP 401). Reauthorization required."
                row.last_error = message
            else:
                row.connection_status = ChannelConnectionStatus.ERROR.value
                message = f"Gmail API returned HTTP {resp.status_code}."
                row.last_error = message
        except httpx.HTTPError as exc:
            row.connection_status = ChannelConnectionStatus.ERROR.value
            message = _redact_text(f"Gmail network error: {exc}")
            row.last_error = message

        row.last_tested_at = now
        await db.commit()
        return {
            "connection_id": row.id,
            "ok": ok,
            "status": row.connection_status,
            "account_email": row.account_email,
            "message": message,
            "tested_at": now.isoformat(),
        }

    @staticmethod
    async def revoke_connection(
        db: AsyncSession, *, ctx: AuthContext, connection_id: str
    ) -> dict[str, Any]:
        row = await db.scalar(
            select(GmailConnection).where(
                GmailConnection.id == connection_id,
                GmailConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Gmail connection not found in this organization.")

        secret_ids = [s for s in [row.access_token_secret_id, row.refresh_token_secret_id] if s]
        row.access_token_secret_id = None
        row.refresh_token_secret_id = None
        row.connection_status = ChannelConnectionStatus.REVOKED.value
        await db.commit()

        for sid in secret_ids:
            try:
                await VaultService.delete_secret(
                    db, ctx=ctx, secret_id=sid, execution_mode=row.environment_mode
                )
            except NotFoundError:
                pass

        return {"revoked": True, "connection_id": connection_id, "status": "REVOKED"}

    @staticmethod
    async def ingest_and_classify_email(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        connection_id: str,
        payload: GmailIngestSampleRequest,
    ) -> InboxConversationResponse:
        row = await db.scalar(
            select(GmailConnection).where(
                GmailConnection.id == connection_id,
                GmailConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Gmail connection not found in this organization.")

        label, priority = _classify_email(payload.subject, payload.body_text)
        thread_id = payload.external_thread_id or f"gmail_{new_uuid()[:10]}"
        now = utcnow()
        conv = InboxConversation(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=row.workspace_id,
            channel=ChannelType.GMAIL.value,
            channel_connection_id=row.id,
            external_thread_id=thread_id,
            customer_name=payload.sender_name.strip(),
            customer_handle_masked=_mask_handle(payload.sender_email),
            subject=payload.subject.strip(),
            status=InboxStatus.OPEN.value,
            priority=priority,
            labels_json=[label],
            ai_summary=f"Auto-classified as {label} ({priority} priority).",
            environment_mode=row.environment_mode,
            last_message_at=now,
        )
        msg = InboxMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            direction="INBOUND",
            sender_type="CUSTOMER",
            content_redacted=_redact_text(payload.body_text),
            external_message_id=f"msg_{new_uuid()[:8]}",
            approval_status="NONE",
            delivery_status="RECEIVED",
            execution_mode=row.environment_mode,
            metadata_json={"classification": label, "subject": payload.subject.strip()},
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(conv)
            db.add(msg)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="gmail.message.ingested_and_classified",
                resource_type="inbox_conversation",
                resource_id=conv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"label": label, "priority": priority},
            )
            await db.commit()
            await db.refresh(conv)
            await db.refresh(msg)

        return _conv_to_resp(conv, [msg])

    @classmethod
    async def create_draft(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        settings: Settings,
        connection_id: str,
        payload: GmailDraftRequest,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> InboxMessageResponse:
        """Create an email draft safely — NEVER sends email without explicit human approval."""
        row = await db.scalar(
            select(GmailConnection).where(
                GmailConnection.id == connection_id,
                GmailConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Gmail connection not found in this organization.")
        if row.connection_status == ChannelConnectionStatus.REVOKED.value or not row.access_token_secret_id:
            raise ValidationDomainError("Gmail connection is revoked.")

        conv_id = payload.conversation_id
        if conv_id:
            conv = await db.scalar(
                select(InboxConversation).where(
                    InboxConversation.id == conv_id,
                    InboxConversation.organization_id == ctx.organization_id,
                )
            )
            if conv is None:
                raise NotFoundError("Target inbox conversation not found in this organization.")
        else:
            conv = InboxConversation(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                channel=ChannelType.GMAIL.value,
                channel_connection_id=row.id,
                external_thread_id=f"gmail_draft_{new_uuid()[:8]}",
                customer_name=_mask_handle(payload.to_email),
                customer_handle_masked=_mask_handle(payload.to_email),
                subject=payload.subject.strip(),
                status=InboxStatus.OPEN.value,
                priority="MEDIUM",
                environment_mode=row.environment_mode,
                last_message_at=utcnow(),
            )
            db.add(conv)
            await db.flush()

        ext_draft_id = f"draft_local_{new_uuid()[:8]}"
        if (row.environment_mode != "SIMULATION" and settings.gmail_external_enabled) or transport is not None:
            access_token = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=row.access_token_secret_id,
                cipher=cipher,
                actor_user_id=ctx.user_id,
                purpose="gmail_create_draft",
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
            )
            raw_rfc2822 = (
                f"To: {payload.to_email}\r\nSubject: {payload.subject}\r\n\r\n{payload.body_text}"
            )
            raw_b64 = base64.urlsafe_b64encode(raw_rfc2822.encode("utf-8")).decode("ascii")
            client_kwargs: dict[str, Any] = {"timeout": 10.0}
            if transport is not None:
                client_kwargs["transport"] = transport
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    f"{cls.API_BASE}/drafts",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"message": {"raw": raw_b64}},
                )
            if resp.status_code not in (200, 201):
                raise ValidationDomainError(f"Gmail draft creation failed (HTTP {resp.status_code}).")
            ext_draft_id = str(resp.json().get("id") or ext_draft_id)

        msg = InboxMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            direction="OUTBOUND",
            sender_type="AI_AGENT",
            content_redacted=_redact_text(payload.body_text),
            external_message_id=ext_draft_id,
            approval_status="PENDING_APPROVAL",
            delivery_status="DRAFT",
            execution_mode=row.environment_mode,
            metadata_json={
                "to_masked": _mask_handle(payload.to_email),
                "to_email": payload.to_email.strip(),
                "subject": payload.subject.strip(),
                "gmail_connection_id": row.id,
            },
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(msg)
            conv.last_message_at = utcnow()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="gmail.draft.created",
                resource_type="inbox_message",
                resource_id=msg.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"external_draft_id": ext_draft_id, "approval_status": "PENDING_APPROVAL"},
            )
            await db.commit()
            await db.refresh(msg)
        return _msg_to_resp(msg)

    @classmethod
    async def approve_and_send_draft(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        settings: Settings,
        message_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> InboxMessageResponse:
        """Explicitly approve and dispatch a pending Gmail draft — audited & tenant-isolated."""
        msg = await db.scalar(
            select(InboxMessage).where(
                InboxMessage.id == message_id,
                InboxMessage.organization_id == ctx.organization_id,
            )
        )
        if msg is None:
            raise NotFoundError("Gmail draft message not found in this organization.")
        if msg.delivery_status != "DRAFT":
            raise ValidationDomainError("Only DRAFT messages can be approved and sent.")

        meta = dict(msg.metadata_json or {})
        conn_id = str(meta.get("gmail_connection_id") or "")
        row = await db.scalar(
            select(GmailConnection).where(
                GmailConnection.id == conn_id,
                GmailConnection.organization_id == ctx.organization_id,
            )
        )
        if row is None or not row.access_token_secret_id:
            raise ValidationDomainError("Active Gmail connection not found for this draft.")

        delivery_status = "SIMULATED_SENT"
        if (row.environment_mode != "SIMULATION" and settings.gmail_external_enabled) or transport is not None:
            access_token = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=row.access_token_secret_id,
                cipher=cipher,
                actor_user_id=ctx.user_id,
                purpose="gmail_approved_send",
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
            )
            to_email = str(meta.get("to_email") or "")
            subject = str(meta.get("subject") or "Re: NEXORA")
            raw_rfc2822 = f"To: {to_email}\r\nSubject: {subject}\r\n\r\n{msg.content_redacted}"
            raw_b64 = base64.urlsafe_b64encode(raw_rfc2822.encode("utf-8")).decode("ascii")
            client_kwargs: dict[str, Any] = {"timeout": 10.0}
            if transport is not None:
                client_kwargs["transport"] = transport
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.post(
                    f"{cls.API_BASE}/messages/send",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"raw": raw_b64},
                )
            if resp.status_code not in (200, 201):
                raise ValidationDomainError(f"Gmail send failed (HTTP {resp.status_code}).")
            msg.external_message_id = str(resp.json().get("id") or msg.external_message_id)
            delivery_status = "SENT"

        msg.approval_status = "APPROVED"
        msg.delivery_status = delivery_status
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="gmail.draft.approved_and_sent",
                resource_type="inbox_message",
                resource_id=msg.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"delivery_status": delivery_status, "approved_by": ctx.user_id},
            )
            await db.commit()
            await db.refresh(msg)
        return _msg_to_resp(msg)


class UnifiedInboxService:
    """Unified Omnichannel Inbox spanning WhatsApp, Telegram, Gmail, and Web Chat."""

    @staticmethod
    async def get_channels_status(
        db: AsyncSession, *, organization_id: str
    ) -> dict[str, Any]:
        wa_rows = list(
            (
                await db.scalars(
                    select(WhatsAppAccount).where(WhatsAppAccount.organization_id == organization_id)
                )
            ).all()
        )
        tg_rows = list(
            (
                await db.scalars(
                    select(TelegramBotConnection).where(
                        TelegramBotConnection.organization_id == organization_id,
                        TelegramBotConnection.connection_status != ChannelConnectionStatus.REVOKED.value,
                    )
                )
            ).all()
        )
        gmail_rows = list(
            (
                await db.scalars(
                    select(GmailConnection).where(
                        GmailConnection.organization_id == organization_id,
                        GmailConnection.connection_status != ChannelConnectionStatus.REVOKED.value,
                    )
                )
            ).all()
        )
        web_count = (
            await db.scalar(
                select(func.count())
                .select_from(InboxConversation)
                .where(
                    InboxConversation.organization_id == organization_id,
                    InboxConversation.channel == ChannelType.WEB_CHAT.value,
                )
            )
            or 0
        )

        def _summarize(rows: list[Any], *, mode_attr: str = "environment_mode", status_attr: str | None = "connection_status") -> dict[str, Any]:
            if not rows:
                return {"connected": False, "status": "NOT_CONNECTED", "count": 0, "mode": "NOT_CONNECTED"}
            active_modes = [getattr(r, mode_attr, "SIMULATION") for r in rows]
            statuses = [getattr(r, status_attr, "SIMULATION") if status_attr else "SIMULATION" for r in rows]
            is_live = any(m == "LIVE" for m in active_modes)
            return {
                "connected": True,
                "status": "CONNECTED" if is_live or "CONNECTED" in statuses else "SIMULATION",
                "count": len(rows),
                "mode": "LIVE" if is_live else active_modes[0],
            }

        return {
            "channels": [
                {
                    "channel": "WHATSAPP",
                    "display_name": "WhatsApp Business Cloud API",
                    "setup_route": "/whatsapp",
                    **_summarize(wa_rows, mode_attr="environment_mode", status_attr="status"),
                },
                {
                    "channel": "TELEGRAM",
                    "display_name": "Telegram Bot",
                    "setup_route": "/integrations",
                    **_summarize(tg_rows),
                },
                {
                    "channel": "GMAIL",
                    "display_name": "Gmail / Google Workspace",
                    "setup_route": "/integrations",
                    **_summarize(gmail_rows),
                },
                {
                    "channel": "WEB_CHAT",
                    "display_name": "NEXORA Web Chat",
                    "setup_route": "/inbox",
                    "connected": True,
                    "status": "READY",
                    "count": int(web_count),
                    "mode": "LOCAL",
                },
            ]
        }

    @staticmethod
    async def list_conversations(
        db: AsyncSession,
        *,
        organization_id: str,
        channel: str | None = None,
        status: str | None = None,
        search: str | None = None,
    ) -> list[InboxConversationResponse]:
        results: list[InboxConversationResponse] = []

        if channel is None or channel != ChannelType.WHATSAPP.value:
            stmt = select(InboxConversation).where(
                InboxConversation.organization_id == organization_id
            )
            if channel:
                stmt = stmt.where(InboxConversation.channel == channel)
            if status:
                stmt = stmt.where(InboxConversation.status == status)
            stmt = stmt.order_by(InboxConversation.last_message_at.desc()).limit(100)
            convs = list((await db.scalars(stmt)).all())
            for conv in convs:
                if search:
                    s = search.lower()
                    if s not in conv.customer_name.lower() and s not in (conv.subject or "").lower():
                        continue
                msgs = list(
                    (
                        await db.scalars(
                            select(InboxMessage)
                            .where(
                                InboxMessage.organization_id == organization_id,
                                InboxMessage.conversation_id == conv.id,
                            )
                            .order_by(InboxMessage.created_at.asc())
                        )
                    ).all()
                )
                results.append(_conv_to_resp(conv, msgs))

        # Include real WhatsApp conversations transparently in the Unified Inbox
        if channel is None or channel == ChannelType.WHATSAPP.value:
            wa_convs = list(
                (
                    await db.scalars(
                        select(WhatsAppConversation)
                        .where(WhatsAppConversation.organization_id == organization_id)
                        .order_by(WhatsAppConversation.updated_at.desc())
                        .limit(50)
                    )
                ).all()
            )
            for wc in wa_convs:
                display_name = wc.customer_display_name or wc.wa_id_masked
                if search and search.lower() not in display_name.lower():
                    continue
                if status and status != wc.status:
                    continue
                wa_msgs = list(
                    (
                        await db.scalars(
                            select(WhatsAppMessage)
                            .where(
                                WhatsAppMessage.organization_id == organization_id,
                                WhatsAppMessage.conversation_id == wc.id,
                            )
                            .order_by(WhatsAppMessage.created_at.asc())
                        )
                    ).all()
                )
                mapped_msgs = [
                    InboxMessageResponse(
                        id=m.id,
                        conversation_id=wc.id,
                        direction=m.direction,
                        sender_type="CUSTOMER" if m.direction == "INBOUND" else "HUMAN_OPERATOR",
                        content_redacted=m.body_text,
                        external_message_id=m.external_message_id,
                        approval_status="PENDING_APPROVAL" if m.requires_approval else "APPROVED",
                        delivery_status=m.status,
                        execution_mode=m.execution_mode,
                        agent_execution_id=m.ai_execution_id,
                        created_at=m.created_at,
                    )
                    for m in wa_msgs
                ]
                results.append(
                    InboxConversationResponse(
                        id=wc.id,
                        organization_id=wc.organization_id,
                        workspace_id=wc.workspace_id,
                        channel=ChannelType.WHATSAPP.value,
                        channel_connection_id=wc.account_id,
                        external_thread_id=wc.wa_id_hash[:16],
                        customer_name=display_name,
                        customer_handle_masked=wc.wa_id_masked,
                        subject="WhatsApp Business Conversation",
                        status=wc.status,
                        priority="MEDIUM",
                        assigned_user_id=wc.assigned_user_id,
                        crm_contact_id=wc.crm_contact_id,
                        labels=["WHATSAPP"],
                        environment_mode="SIMULATION",
                        last_message_at=wc.last_inbound_at or wc.updated_at,
                        messages=mapped_msgs,
                    )
                )

        results.sort(key=lambda item: item.last_message_at, reverse=True)
        return results

    @staticmethod
    async def update_conversation(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        conversation_id: str,
        payload: InboxUpdateRequest,
    ) -> InboxConversationResponse:
        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.id == conversation_id,
                InboxConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("Inbox conversation not found in this organization.")

        if payload.status is not None:
            conv.status = payload.status
        if payload.priority is not None:
            conv.priority = payload.priority
        if payload.assigned_user_id is not None:
            conv.assigned_user_id = payload.assigned_user_id or None
        if payload.crm_contact_id is not None:
            conv.crm_contact_id = payload.crm_contact_id or None
        if payload.labels is not None:
            conv.labels_json = [lbl.strip()[:40] for lbl in payload.labels if lbl.strip()]
        if payload.auto_reply_enabled is not None:
            conv.auto_reply_enabled = payload.auto_reply_enabled

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="inbox.conversation.updated",
                resource_type="inbox_conversation",
                resource_id=conv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conv.environment_mode,
                metadata={"status": conv.status, "priority": conv.priority},
            )
            await db.commit()
            await db.refresh(conv)

        msgs = list(
            (
                await db.scalars(
                    select(InboxMessage)
                    .where(
                        InboxMessage.organization_id == ctx.organization_id,
                        InboxMessage.conversation_id == conv.id,
                    )
                    .order_by(InboxMessage.created_at.asc())
                )
            ).all()
        )
        return _conv_to_resp(conv, msgs)

    @staticmethod
    async def suggest_ai_reply(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        conversation_id: str,
        payload: InboxSuggestReplyRequest,
    ) -> InboxConversationResponse:
        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.id == conversation_id,
                InboxConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("Inbox conversation not found in this organization.")

        msgs = list(
            (
                await db.scalars(
                    select(InboxMessage)
                    .where(
                        InboxMessage.organization_id == ctx.organization_id,
                        InboxMessage.conversation_id == conv.id,
                    )
                    .order_by(InboxMessage.created_at.asc())
                )
            ).all()
        )
        latest_text = msgs[-1].content_redacted if msgs else (conv.subject or "Customer inquiry")
        prompt = (
            f"Channel: {conv.channel}\nCustomer: {conv.customer_name}\n"
            f"Latest message: {latest_text}\n"
            "Draft a concise, helpful business reply."
        )
        exec_resp = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=payload.agent_id,
            payload=AgentRunRequest(
                input_text=prompt,
                workspace_id=conv.workspace_id,
                session_id=f"inbox:{conv.id}",
            ),
            settings=settings,
            vault_cipher=cipher,
        )
        conv.ai_suggested_reply = _redact_text(exec_resp.output_text)
        conv.ai_summary = f"AI suggestion generated via {exec_resp.provider}/{exec_resp.model_name}."

        if payload.auto_send_if_permitted and conv.auto_reply_enabled:
            db.add(
                InboxMessage(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    conversation_id=conv.id,
                    direction="OUTBOUND",
                    sender_type="AI_AGENT",
                    content_redacted=conv.ai_suggested_reply,
                    approval_status="AUTO_PERMITTED",
                    delivery_status="SIMULATED",
                    execution_mode=exec_resp.execution_mode,
                    agent_execution_id=exec_resp.id,
                )
            )
            conv.status = InboxStatus.AI_HANDLED.value
            conv.last_message_at = utcnow()

        await db.commit()
        await db.refresh(conv)
        updated_msgs = list(
            (
                await db.scalars(
                    select(InboxMessage)
                    .where(
                        InboxMessage.organization_id == ctx.organization_id,
                        InboxMessage.conversation_id == conv.id,
                    )
                    .order_by(InboxMessage.created_at.asc())
                )
            ).all()
        )
        return _conv_to_resp(conv, updated_msgs)

    @staticmethod
    async def send_reply(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        conversation_id: str,
        payload: InboxReplyRequest,
    ) -> InboxMessageResponse:
        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.id == conversation_id,
                InboxConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("Inbox conversation not found in this organization.")

        direction = "NOTE" if payload.sender_type == "INTERNAL_NOTE" else "OUTBOUND"
        delivery = "INTERNAL" if direction == "NOTE" else "RECORDED"

        if payload.send_to_channel and direction == "OUTBOUND":
            if conv.channel == ChannelType.TELEGRAM.value and conv.channel_connection_id:
                res = await TelegramBotService.send_message(
                    db,
                    ctx=ctx,
                    cipher=cipher,
                    settings=settings,
                    connection_id=conv.channel_connection_id,
                    payload=TelegramSendRequest(
                        chat_id=conv.external_thread_id,
                        text=payload.body_text,
                    ),
                )
                delivery = str(res.get("delivery_status") or "SIMULATED")
            elif conv.channel == ChannelType.GMAIL.value and conv.channel_connection_id:
                raise ForbiddenError(
                    "Gmail outbound messages require creating a draft and explicitly approving send."
                )
            else:
                delivery = "DELIVERED_LOCAL"

        msg = InboxMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            direction=direction,
            sender_type=payload.sender_type,
            content_redacted=_redact_text(payload.body_text),
            approval_status="APPROVED" if direction == "OUTBOUND" else "NONE",
            delivery_status=delivery,
            execution_mode=conv.environment_mode,
        )
        conv.last_message_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(msg)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="inbox.reply.sent",
                resource_type="inbox_message",
                resource_id=msg.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conv.environment_mode,
                metadata={"channel": conv.channel, "delivery_status": delivery},
            )
            await db.commit()
            await db.refresh(msg)
        return _msg_to_resp(msg)

    @staticmethod
    async def handoff_to_human(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        conversation_id: str,
        reason: str = "Escalated for human operator review.",
    ) -> InboxConversationResponse:
        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.id == conversation_id,
                InboxConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("Inbox conversation not found in this organization.")

        conv.status = InboxStatus.HUMAN_HANDOFF.value
        conv.auto_reply_enabled = False
        conv.priority = "HIGH" if conv.priority in ("LOW", "MEDIUM") else conv.priority
        note = InboxMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            direction="NOTE",
            sender_type="SYSTEM",
            content_redacted=f"Human handoff triggered: {_redact_text(reason)}",
            approval_status="NONE",
            delivery_status="INTERNAL",
            execution_mode=conv.environment_mode,
        )
        notif = Notification(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=conv.workspace_id,
            recipient_user_id=conv.assigned_user_id or ctx.user_id,
            category="INBOX_HUMAN_HANDOFF",
            severity="WARNING",
            title=f"Human handoff requested ({conv.channel})",
            body=f"Conversation with {conv.customer_name} requires operator review.",
            source_module="inbox",
            source_entity_type="inbox_conversation",
            source_entity_id=conv.id,
            metadata_json={"conversation_id": conv.id, "channel": conv.channel},
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(note)
            db.add(notif)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="inbox.human_handoff",
                resource_type="inbox_conversation",
                resource_id=conv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conv.environment_mode,
                metadata={"channel": conv.channel, "reason": _redact_text(reason)[:160]},
            )
            await db.commit()
            await db.refresh(conv)

        msgs = list(
            (
                await db.scalars(
                    select(InboxMessage)
                    .where(
                        InboxMessage.organization_id == ctx.organization_id,
                        InboxMessage.conversation_id == conv.id,
                    )
                    .order_by(InboxMessage.created_at.asc())
                )
            ).all()
        )
        return _conv_to_resp(conv, msgs)

    @staticmethod
    async def ingest_web_chat(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        payload: WebChatIngestRequest,
    ) -> InboxConversationResponse:
        now = utcnow()
        conv = await db.scalar(
            select(InboxConversation).where(
                InboxConversation.organization_id == ctx.organization_id,
                InboxConversation.channel == ChannelType.WEB_CHAT.value,
                InboxConversation.external_thread_id == payload.visitor_id.strip(),
            )
        )
        if conv is None:
            conv = InboxConversation(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                channel=ChannelType.WEB_CHAT.value,
                external_thread_id=payload.visitor_id.strip(),
                customer_name=payload.visitor_name.strip(),
                customer_handle_masked=_mask_handle(payload.visitor_id),
                subject="Web Chat Conversation",
                status=InboxStatus.OPEN.value,
                priority="MEDIUM",
                environment_mode="LOCAL",
                last_message_at=now,
            )
            db.add(conv)
            await db.flush()
        else:
            conv.last_message_at = now

        db.add(
            InboxMessage(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                conversation_id=conv.id,
                direction="INBOUND",
                sender_type="CUSTOMER",
                content_redacted=_redact_text(payload.message_text),
                approval_status="NONE",
                delivery_status="RECEIVED",
                execution_mode="LOCAL",
            )
        )
        await db.commit()

        if payload.agent_id:
            return await UnifiedInboxService.suggest_ai_reply(
                db,
                ctx=ctx,
                settings=settings,
                cipher=cipher,
                conversation_id=conv.id,
                payload=InboxSuggestReplyRequest(agent_id=payload.agent_id),
            )

        msgs = list(
            (
                await db.scalars(
                    select(InboxMessage)
                    .where(
                        InboxMessage.organization_id == ctx.organization_id,
                        InboxMessage.conversation_id == conv.id,
                    )
                    .order_by(InboxMessage.created_at.asc())
                )
            ).all()
        )
        return _conv_to_resp(conv, msgs)
