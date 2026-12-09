"""Business logic for Module 11 (WhatsApp Business Communication Hub)."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.logging import (
    hash_pii_identifier,
    mask_phone_number,
    normalize_phone_digits,
    redact_pii_text,
)
from app.core.rbac import AuthContext, RoleName, get_permissions_for_role
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.models import AIAgent
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import Organization, OrganizationMembership
from app.modules.crm.models import ActivityType, CRMActivity, CRMContact, CRMEntityType
from app.modules.integrations.idempotency import (
    IdempotencyService,
    compute_payload_digest,
)
from app.modules.mcp_gateway.security import DNSResolver
from app.modules.notifications.models import NotificationChannel, NotificationSeverity
from app.modules.notifications.schemas import NotificationDispatchRequest
from app.modules.notifications.service import NotificationService
from app.modules.rag.schemas import RAGQueryRequest
from app.modules.rag.service import RAGService
from app.modules.vault.models import VaultSecret
from app.modules.vault.service import VaultService
from app.modules.whatsapp.adapters import (
    MetaWhatsAppCloudAdapter,
    WhatsAppProviderAdapter,
    compute_meta_hub_signature_256,
    verify_meta_hub_signature_256,
)
from app.modules.whatsapp.models import (
    WhatsAppAccount,
    WhatsAppAccountStatus,
    WhatsAppConsent,
    WhatsAppConversation,
    WhatsAppConversationStatus,
    WhatsAppMessage,
    WhatsAppMessageDirection,
    WhatsAppMessageStatus,
    WhatsAppMessageType,
    WhatsAppTemplate,
    WhatsAppTemplateApprovalStatus,
)
from app.modules.whatsapp.schemas import (
    WhatsAppAccountCreateRequest,
    WhatsAppAccountResponse,
    WhatsAppApprovalDecisionRequest,
    WhatsAppConsentResponse,
    WhatsAppConsentUpsertRequest,
    WhatsAppConversationResponse,
    WhatsAppHandoffRequest,
    WhatsAppMessageResponse,
    WhatsAppSendMessageRequest,
    WhatsAppSimulateInboundRequest,
    WhatsAppTemplateCreateRequest,
    WhatsAppTemplateResponse,
    WhatsAppWebhookProcessResult,
)

_PLACEHOLDER_RE = re.compile(r"\{\{(\d+)\}\}")
_SENSITIVE_OUTBOUND_KEYWORDS = (
    "refund",
    "cancel",
    "invoice",
    "payment",
    "billing",
    "contract",
    "delete",
    "terminate",
)
_OPT_OUT_COMMANDS = {"STOP", "UNSUBSCRIBE", "OPT OUT", "OPTOUT", "CANCEL SUBSCRIPTION"}
_STATUS_RANK = {
    WhatsAppMessageStatus.QUEUED.value: 1,
    WhatsAppMessageStatus.SENT.value: 2,
    WhatsAppMessageStatus.DELIVERED.value: 3,
    WhatsAppMessageStatus.READ.value: 4,
    WhatsAppMessageStatus.FAILED.value: 2,
}
_MAX_OUTBOUND_RETRIES = 3


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _is_window_active(window_expires_at: datetime | None) -> bool:
    exp = _ensure_utc(window_expires_at)
    if exp is None:
        return False
    return exp > utcnow()


def _account_to_resp(row: WhatsAppAccount) -> WhatsAppAccountResponse:
    return WhatsAppAccountResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        name=row.name,
        phone_number_id=row.phone_number_id,
        waba_id=row.waba_id,
        display_phone_number=row.display_phone_number,
        environment_mode=row.environment_mode,
        api_version=row.api_version,
        has_access_token_secret=bool(row.access_token_secret_id),
        has_app_secret=bool(row.app_secret_id),
        has_verify_token_secret=bool(row.verify_token_secret_id),
        default_agent_id=row.default_agent_id,
        auto_reply_enabled=row.auto_reply_enabled,
        require_approval_for_outbound=row.require_approval_for_outbound,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _template_to_resp(row: WhatsAppTemplate) -> WhatsAppTemplateResponse:
    return WhatsAppTemplateResponse(
        id=row.id,
        organization_id=row.organization_id,
        account_id=row.account_id,
        name=row.name,
        language_code=row.language_code,
        category=row.category,
        body_template=row.body_template,
        placeholder_count=row.placeholder_count,
        approval_status=row.approval_status,
        created_at=row.created_at,
    )


def _consent_to_resp(row: WhatsAppConsent) -> WhatsAppConsentResponse:
    return WhatsAppConsentResponse(
        id=row.id,
        organization_id=row.organization_id,
        phone_masked=row.phone_masked,
        crm_contact_id=row.crm_contact_id,
        service_opt_in=row.service_opt_in,
        marketing_opt_in=row.marketing_opt_in,
        opted_out=row.opted_out,
        consent_source=row.consent_source,
        recorded_at=row.recorded_at,
        updated_at=row.updated_at,
    )


def _conv_to_resp(row: WhatsAppConversation) -> WhatsAppConversationResponse:
    return WhatsAppConversationResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        account_id=row.account_id,
        wa_id_masked=row.wa_id_masked,
        customer_display_name=row.customer_display_name,
        crm_contact_id=row.crm_contact_id,
        status=row.status,
        last_inbound_at=row.last_inbound_at,
        window_expires_at=row.window_expires_at,
        window_active=_is_window_active(row.window_expires_at),
        assigned_user_id=row.assigned_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _msg_to_resp(row: WhatsAppMessage) -> WhatsAppMessageResponse:
    return WhatsAppMessageResponse(
        id=row.id,
        organization_id=row.organization_id,
        conversation_id=row.conversation_id,
        account_id=row.account_id,
        external_message_id=row.external_message_id,
        direction=row.direction,
        message_type=row.message_type,
        body_text=row.body_text,
        template_name=row.template_name,
        status=row.status,
        execution_mode=row.execution_mode,
        requires_approval=row.requires_approval,
        approved_by=row.approved_by,
        approved_at=row.approved_at,
        rejection_reason=row.rejection_reason,
        retry_count=row.retry_count,
        error_message=row.error_message,
        ai_execution_id=row.ai_execution_id,
        metadata_json=dict(row.metadata_json or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class WhatsAppService:
    """Secure, tenant-isolated WhatsApp Business Hub with Meta Cloud API & AI integration."""

    @staticmethod
    async def _validate_secret_in_org(
        db: AsyncSession, *, organization_id: str, secret_id: str | None, label: str
    ) -> None:
        if not secret_id:
            return
        sec = await db.scalar(
            select(VaultSecret).where(
                VaultSecret.id == secret_id,
                VaultSecret.organization_id == organization_id,
            )
        )
        if sec is None:
            raise NotFoundError(f"Vault secret for {label} not found in this organization.")

    @staticmethod
    async def _lookup_crm_contact_by_phone(
        db: AsyncSession, *, organization_id: str, normalized_phone: str
    ) -> CRMContact | None:
        if not normalized_phone:
            return None
        contacts = list(
            (
                await db.scalars(
                    select(CRMContact).where(
                        CRMContact.organization_id == organization_id,
                        CRMContact.phone.is_not(None),
                    )
                )
            ).all()
        )
        for contact in contacts:
            if contact.phone and normalize_phone_digits(contact.phone) == normalized_phone:
                return contact
        return None

    @classmethod
    async def create_account(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WhatsAppAccountCreateRequest,
    ) -> WhatsAppAccountResponse:
        if payload.environment_mode in {"SANDBOX", "LIVE"} and (
            not payload.access_token_secret_id or not payload.app_secret_id
        ):
            raise ValidationDomainError(
                "SANDBOX and LIVE WhatsApp accounts require Vault-backed access_token_secret_id "
                "and app_secret_id."
            )
        await cls._validate_secret_in_org(
            db,
            organization_id=ctx.organization_id,
            secret_id=payload.access_token_secret_id,
            label="access_token",
        )
        await cls._validate_secret_in_org(
            db,
            organization_id=ctx.organization_id,
            secret_id=payload.app_secret_id,
            label="app_secret",
        )
        await cls._validate_secret_in_org(
            db,
            organization_id=ctx.organization_id,
            secret_id=payload.verify_token_secret_id,
            label="verify_token",
        )
        if payload.default_agent_id:
            agent = await db.scalar(
                select(AIAgent).where(
                    AIAgent.id == payload.default_agent_id,
                    AIAgent.organization_id == ctx.organization_id,
                )
            )
            if agent is None:
                raise NotFoundError("Default AI agent not found in this organization.")

        existing = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.organization_id == ctx.organization_id,
                WhatsAppAccount.phone_number_id == payload.phone_number_id.strip(),
            )
        )
        if existing is not None:
            raise ConflictError("A WhatsApp account with this phone_number_id already exists.")

        row = WhatsAppAccount(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            name=payload.name.strip(),
            phone_number_id=payload.phone_number_id.strip(),
            waba_id=payload.waba_id.strip(),
            display_phone_number=mask_phone_number(payload.display_phone_number),
            environment_mode=payload.environment_mode,
            api_version=payload.api_version.strip(),
            access_token_secret_id=payload.access_token_secret_id,
            app_secret_id=payload.app_secret_id,
            verify_token_secret_id=payload.verify_token_secret_id,
            default_agent_id=payload.default_agent_id,
            auto_reply_enabled=payload.auto_reply_enabled,
            require_approval_for_outbound=payload.require_approval_for_outbound,
            status=WhatsAppAccountStatus.ACTIVE.value,
            created_by=ctx.user_id,
        )
        db.add(row)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="whatsapp.account.created",
                resource_type="whatsapp_account",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={
                    "name": row.name,
                    "phone_number_id": row.phone_number_id,
                    "environment_mode": row.environment_mode,
                    "auto_reply_enabled": row.auto_reply_enabled,
                    "require_approval_for_outbound": row.require_approval_for_outbound,
                },
            )
            await db.commit()
        return _account_to_resp(row)

    @staticmethod
    async def list_accounts(
        db: AsyncSession, *, ctx: AuthContext
    ) -> list[WhatsAppAccountResponse]:
        rows = list(
            (
                await db.scalars(
                    select(WhatsAppAccount)
                    .where(WhatsAppAccount.organization_id == ctx.organization_id)
                    .order_by(WhatsAppAccount.created_at.desc())
                )
            ).all()
        )
        return [_account_to_resp(r) for r in rows]

    @staticmethod
    async def create_template(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WhatsAppTemplateCreateRequest,
    ) -> WhatsAppTemplateResponse:
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == payload.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
            )
        )
        if acct is None:
            raise NotFoundError("WhatsApp account not found.")

        matches = [int(m) for m in _PLACEHOLDER_RE.findall(payload.body_template)]
        placeholder_count = max(matches) if matches else 0
        if matches and sorted(set(matches)) != list(range(1, placeholder_count + 1)):
            raise ValidationDomainError(
                "Template placeholders must be sequential starting at {{1}}."
            )

        existing = await db.scalar(
            select(WhatsAppTemplate).where(
                WhatsAppTemplate.organization_id == ctx.organization_id,
                WhatsAppTemplate.account_id == acct.id,
                WhatsAppTemplate.name == payload.name.strip(),
                WhatsAppTemplate.language_code == payload.language_code.strip(),
            )
        )
        if existing is not None:
            raise ConflictError("Template with this name and language already exists.")

        row = WhatsAppTemplate(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            account_id=acct.id,
            name=payload.name.strip(),
            language_code=payload.language_code.strip(),
            category=payload.category.value,
            body_template=payload.body_template.strip(),
            placeholder_count=placeholder_count,
            approval_status=payload.approval_status.value,
        )
        db.add(row)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.template.created",
                resource_type="whatsapp_template",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={
                    "name": row.name,
                    "language_code": row.language_code,
                    "category": row.category,
                    "approval_status": row.approval_status,
                },
            )
            await db.commit()
        return _template_to_resp(row)

    @staticmethod
    async def list_templates(
        db: AsyncSession, *, ctx: AuthContext, account_id: str | None = None
    ) -> list[WhatsAppTemplateResponse]:
        stmt = select(WhatsAppTemplate).where(
            WhatsAppTemplate.organization_id == ctx.organization_id
        )
        if account_id:
            stmt = stmt.where(WhatsAppTemplate.account_id == account_id)
        rows = list((await db.scalars(stmt.order_by(WhatsAppTemplate.created_at.desc()))).all())
        return [_template_to_resp(r) for r in rows]

    @classmethod
    async def upsert_consent(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WhatsAppConsentUpsertRequest,
        execution_mode: str = "SIMULATION",
    ) -> WhatsAppConsentResponse:
        norm = normalize_phone_digits(payload.phone_number)
        if not norm:
            raise ValidationDomainError("Valid phone number is required.")
        p_hash = hash_pii_identifier(norm)
        p_masked = mask_phone_number(norm)
        contact_id = payload.crm_contact_id
        if contact_id is None:
            matched = await cls._lookup_crm_contact_by_phone(
                db, organization_id=ctx.organization_id, normalized_phone=norm
            )
            contact_id = matched.id if matched else None

        row = await db.scalar(
            select(WhatsAppConsent).where(
                WhatsAppConsent.organization_id == ctx.organization_id,
                WhatsAppConsent.phone_hash == p_hash,
            )
        )
        if row is None:
            row = WhatsAppConsent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                phone_hash=p_hash,
                phone_masked=p_masked,
                crm_contact_id=contact_id,
                service_opt_in=payload.service_opt_in and not payload.opted_out,
                marketing_opt_in=payload.marketing_opt_in and not payload.opted_out,
                opted_out=payload.opted_out,
                consent_source=payload.consent_source.strip(),
            )
            db.add(row)
        else:
            row.crm_contact_id = contact_id or row.crm_contact_id
            row.opted_out = payload.opted_out
            row.service_opt_in = payload.service_opt_in and not payload.opted_out
            row.marketing_opt_in = payload.marketing_opt_in and not payload.opted_out
            row.consent_source = payload.consent_source.strip()
            row.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.consent.recorded",
                resource_type="whatsapp_consent",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "phone_masked": p_masked,
                    "service_opt_in": row.service_opt_in,
                    "marketing_opt_in": row.marketing_opt_in,
                    "opted_out": row.opted_out,
                    "consent_source": row.consent_source,
                },
            )
            await db.commit()
        return _consent_to_resp(row)

    @staticmethod
    async def list_consents(
        db: AsyncSession, *, ctx: AuthContext
    ) -> list[WhatsAppConsentResponse]:
        rows = list(
            (
                await db.scalars(
                    select(WhatsAppConsent)
                    .where(WhatsAppConsent.organization_id == ctx.organization_id)
                    .order_by(WhatsAppConsent.updated_at.desc())
                )
            ).all()
        )
        return [_consent_to_resp(r) for r in rows]

    @staticmethod
    async def verify_webhook_challenge(
        db: AsyncSession,
        *,
        account_id: str,
        hub_mode: str | None,
        hub_verify_token: str | None,
        hub_challenge: str | None,
        vault_cipher: AES256GCMEnvelopeCipher,
        request_id: str,
    ) -> str:
        """Verify Meta GET webhook challenge using Vault-stored verify_token."""
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == account_id,
                WhatsAppAccount.status == WhatsAppAccountStatus.ACTIVE.value,
            )
        )
        if acct is None or not acct.verify_token_secret_id:
            raise ForbiddenError("WhatsApp webhook verification failed.")
        if hub_mode != "subscribe" or not hub_verify_token or not hub_challenge:
            raise ForbiddenError("Invalid Meta webhook verification parameters.")

        expected_token = await VaultService.decrypt_secret_internal(
            db,
            organization_id=acct.organization_id,
            secret_id=acct.verify_token_secret_id,
            cipher=vault_cipher,
            actor_user_id=None,
            purpose=f"whatsapp_webhook_verify:{acct.id}",
            request_id=request_id,
            execution_mode=acct.environment_mode,
        )
        import hmac

        if not hmac.compare_digest(expected_token, hub_verify_token):
            raise ForbiddenError("Meta webhook verify_token mismatch.")
        return hub_challenge

    @classmethod
    async def process_inbound_webhook(
        cls,
        db: AsyncSession,
        *,
        account_id: str,
        raw_body: bytes,
        signature_header: str | None,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
        request_id: str,
        adapter: WhatsAppProviderAdapter | None = None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
        bypass_signature_for_local_sim: bool = False,
    ) -> WhatsAppWebhookProcessResult:
        """Verify Meta `X-Hub-Signature-256`, deduplicate via Stage 6 IdempotencyService, and process."""
        if len(raw_body) > settings.whatsapp_webhook_max_body_bytes:
            raise ValidationDomainError(
                f"Webhook payload exceeds maximum allowed size ({settings.whatsapp_webhook_max_body_bytes} bytes)."
            )

        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == account_id,
                WhatsAppAccount.status == WhatsAppAccountStatus.ACTIVE.value,
            )
        )
        if acct is None:
            raise NotFoundError("Active WhatsApp account not found.")

        if not bypass_signature_for_local_sim:
            if not acct.app_secret_id:
                raise UnauthorizedError("Account app_secret is not configured for signature verification.")
            app_secret = await VaultService.decrypt_secret_internal(
                db,
                organization_id=acct.organization_id,
                secret_id=acct.app_secret_id,
                cipher=vault_cipher,
                actor_user_id=None,
                purpose=f"whatsapp_webhook_hmac:{acct.id}",
                request_id=request_id,
                execution_mode=acct.environment_mode,
            )
            if not verify_meta_hub_signature_256(app_secret, raw_body, signature_header or ""):
                async with AuditService.org_chain_guard(acct.organization_id):
                    await AuditService.append_event(
                        db,
                        organization_id=acct.organization_id,
                        workspace_id=acct.workspace_id,
                        actor_user_id=None,
                        action="whatsapp.webhook.signature_rejected",
                        resource_type="whatsapp_account",
                        resource_id=acct.id,
                        outcome=AuditOutcome.DENIED,
                        request_id=request_id,
                        execution_mode=acct.environment_mode,
                        metadata={"reason": "invalid_x_hub_signature_256"},
                    )
                    await db.commit()
                raise UnauthorizedError("Invalid or missing X-Hub-Signature-256 header.")

        try:
            body_json = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationDomainError(f"Malformed JSON webhook body: {exc}") from exc

        if not isinstance(body_json, dict) or body_json.get("object") != "whatsapp_business_account":
            raise ValidationDomainError("Payload object must be 'whatsapp_business_account'.")

        org = await db.scalar(select(Organization).where(Organization.id == acct.organization_id))
        system_actor_id = acct.created_by
        if not system_actor_id:
            fallback_member = await db.scalar(
                select(OrganizationMembership)
                .where(OrganizationMembership.organization_id == acct.organization_id)
                .limit(1)
            )
            system_actor_id = fallback_member.user_id if fallback_member else "whatsapp-webhook"
        sys_ctx = AuthContext(
            user_id=system_actor_id,
            email="whatsapp-webhook@nexora.local",
            full_name="WhatsApp Webhook System",
            organization_id=acct.organization_id,
            organization_name=org.name if org else "Organization",
            role=RoleName.OPS_MANAGER,
            permissions=get_permissions_for_role(RoleName.OPS_MANAGER),
            request_id=request_id,
        )

        processed_messages = 0
        duplicate_messages = 0
        processed_statuses = 0
        triggered_ai_runs = 0
        pending_approvals = 0
        conversation_ids: list[str] = []
        message_ids: list[str] = []
        resolved_adapter = adapter or MetaWhatsAppCloudAdapter()

        raw_entries = body_json.get("entry")
        entries: list[Any] = raw_entries if isinstance(raw_entries, list) else []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            raw_changes = entry.get("changes")
            changes: list[Any] = raw_changes if isinstance(raw_changes, list) else []
            for change in changes:
                if not isinstance(change, dict) or change.get("field") != "messages":
                    continue
                raw_val = change.get("value")
                val: dict[str, Any] = raw_val if isinstance(raw_val, dict) else {}
                raw_contacts = val.get("contacts")
                contacts_meta: list[Any] = raw_contacts if isinstance(raw_contacts, list) else []
                profile_by_wa: dict[str, str] = {}
                for c in contacts_meta:
                    if isinstance(c, dict) and c.get("wa_id"):
                        raw_prof = c.get("profile")
                        prof: dict[str, Any] = raw_prof if isinstance(raw_prof, dict) else {}
                        profile_by_wa[normalize_phone_digits(str(c["wa_id"]))] = str(
                            prof.get("name") or "WhatsApp Customer"
                        )

                # 1) Process Inbound Messages
                raw_msgs = val.get("messages")
                in_messages: list[Any] = raw_msgs if isinstance(raw_msgs, list) else []
                for msg in in_messages:
                    if not isinstance(msg, dict):
                        continue
                    ext_id = str(msg.get("id") or "").strip()
                    raw_from = str(msg.get("from") or "").strip()
                    if not ext_id or not raw_from:
                        continue

                    # Replay timestamp validation
                    ts_raw = msg.get("timestamp")
                    if ts_raw is not None:
                        try:
                            msg_ts = int(str(ts_raw))
                        except ValueError as exc:
                            raise ValidationDomainError("Invalid message timestamp format.") from exc
                        drift = abs(int(time.time()) - msg_ts)
                        if drift > settings.webhook_timestamp_tolerance_seconds:
                            raise UnauthorizedError(
                                f"WhatsApp webhook timestamp outside replay tolerance ({drift}s)."
                            )

                    msg_digest = compute_payload_digest(msg)
                    source_key = f"whatsapp_inbound:{acct.id}"
                    async with IdempotencyService.key_guard(
                        acct.organization_id, source_key, ext_id
                    ):
                        claim = await IdempotencyService.claim(
                            db,
                            organization_id=acct.organization_id,
                            source=source_key,
                            event_type="whatsapp.inbound_message",
                            idempotency_key=ext_id,
                            payload_sha256=msg_digest,
                            already_locked=True,
                        )
                        if claim.is_duplicate:
                            duplicate_messages += 1
                            continue

                        norm_from = normalize_phone_digits(raw_from)
                        wa_hash = hash_pii_identifier(norm_from)
                        wa_masked = mask_phone_number(norm_from)
                        msg_type = str(msg.get("type") or "text").lower()
                        if msg_type == "text":
                            raw_text = str((msg.get("text") or {}).get("body") or "")
                        elif msg_type == "interactive":
                            raw_text = json.dumps(msg.get("interactive") or {})[:1000]
                        elif msg_type in {"image", "audio", "document"}:
                            raw_media = msg.get(msg_type)
                            media_obj: dict[str, Any] = (
                                raw_media if isinstance(raw_media, dict) else {}
                            )
                            raw_text = str(
                                media_obj.get("caption")
                                or f"[{msg_type.upper()} media id={media_obj.get('id', 'unknown')}]"
                            )
                        else:
                            raw_text = f"[Unsupported message type: {msg_type}]"

                        redacted_text, had_pii = redact_pii_text(raw_text)

                        # Customer & CRM Lookup
                        matched_contact = await cls._lookup_crm_contact_by_phone(
                            db, organization_id=acct.organization_id, normalized_phone=norm_from
                        )
                        display_name = (
                            f"{matched_contact.first_name} {matched_contact.last_name}".strip()
                            if matched_contact
                            else profile_by_wa.get(norm_from, "WhatsApp Customer")
                        )

                        # Consent & OPT-OUT enforcement
                        consent = await db.scalar(
                            select(WhatsAppConsent).where(
                                WhatsAppConsent.organization_id == acct.organization_id,
                                WhatsAppConsent.phone_hash == wa_hash,
                            )
                        )
                        is_opt_out_cmd = raw_text.strip().upper() in _OPT_OUT_COMMANDS
                        if consent is None:
                            consent = WhatsAppConsent(
                                id=new_uuid(),
                                organization_id=acct.organization_id,
                                phone_hash=wa_hash,
                                phone_masked=wa_masked,
                                crm_contact_id=matched_contact.id if matched_contact else None,
                                service_opt_in=not is_opt_out_cmd,
                                marketing_opt_in=False,
                                opted_out=is_opt_out_cmd,
                                consent_source="whatsapp_inbound",
                            )
                            db.add(consent)
                        elif is_opt_out_cmd:
                            consent.opted_out = True
                            consent.service_opt_in = False
                            consent.marketing_opt_in = False
                            consent.updated_at = utcnow()
                        elif matched_contact and not consent.crm_contact_id:
                            consent.crm_contact_id = matched_contact.id

                        # Conversation & 24-hour Customer Service Window
                        now = utcnow()
                        conv = await db.scalar(
                            select(WhatsAppConversation).where(
                                WhatsAppConversation.organization_id == acct.organization_id,
                                WhatsAppConversation.account_id == acct.id,
                                WhatsAppConversation.wa_id_hash == wa_hash,
                            )
                        )
                        if conv is None:
                            conv = WhatsAppConversation(
                                id=new_uuid(),
                                organization_id=acct.organization_id,
                                workspace_id=acct.workspace_id,
                                account_id=acct.id,
                                wa_id_hash=wa_hash,
                                wa_id_masked=wa_masked,
                                customer_display_name=display_name,
                                crm_contact_id=matched_contact.id if matched_contact else None,
                                status=WhatsAppConversationStatus.OPEN.value,
                                last_inbound_at=now,
                                window_expires_at=now + timedelta(hours=24),
                            )
                            db.add(conv)
                            await db.flush()
                        else:
                            conv.last_inbound_at = now
                            conv.window_expires_at = now + timedelta(hours=24)
                            if matched_contact and not conv.crm_contact_id:
                                conv.crm_contact_id = matched_contact.id
                            if conv.status == WhatsAppConversationStatus.CLOSED.value:
                                conv.status = WhatsAppConversationStatus.OPEN.value
                            conv.updated_at = now

                        in_row = WhatsAppMessage(
                            id=new_uuid(),
                            organization_id=acct.organization_id,
                            conversation_id=conv.id,
                            account_id=acct.id,
                            external_message_id=ext_id,
                            direction=WhatsAppMessageDirection.INBOUND.value,
                            message_type=msg_type,
                            body_text=redacted_text,
                            status=WhatsAppMessageStatus.RECEIVED.value,
                            execution_mode=acct.environment_mode,
                            requires_approval=False,
                            metadata_json={
                                "pii_redacted": had_pii,
                                "wa_id_masked": wa_masked,
                                "crm_contact_id": matched_contact.id if matched_contact else None,
                                "opted_out_command": is_opt_out_cmd,
                            },
                        )
                        db.add(in_row)
                        await db.flush()

                        # Log CRM Activity when contact matched
                        if matched_contact is not None:
                            db.add(
                                CRMActivity(
                                    id=new_uuid(),
                                    organization_id=acct.organization_id,
                                    workspace_id=acct.workspace_id,
                                    entity_type=CRMEntityType.CONTACT.value,
                                    entity_id=matched_contact.id,
                                    activity_type=ActivityType.NOTE.value,
                                    subject=f"Inbound WhatsApp ({wa_masked})",
                                    body=redacted_text[:1000],
                                    actor_user_id=None,
                                )
                            )

                        # AI Agent + Optional RAG Processing + Approval / Outbound Dispatch
                        if (
                            acct.auto_reply_enabled
                            and acct.default_agent_id
                            and not consent.opted_out
                            and conv.status != WhatsAppConversationStatus.HUMAN_HANDOFF.value
                        ):
                            rag_snippet = ""
                            try:
                                rag_res = await RAGService.query_knowledge(
                                    db,
                                    ctx=sys_ctx,
                                    payload=RAGQueryRequest(
                                        query=redacted_text[:400] or "support",
                                        workspace_id=acct.workspace_id,
                                        top_k=2,
                                    ),
                                    settings=settings,
                                    execution_mode=acct.environment_mode,
                                )
                                if rag_res.matches:
                                    rag_snippet = f" [Knowledge: {rag_res.matches[0].document_title}]"
                            except (ValueError, RuntimeError):
                                rag_snippet = ""

                            agent_res = await AgentService.run_agent(
                                db,
                                ctx=sys_ctx,
                                agent_id=acct.default_agent_id,
                                payload=AgentRunRequest(
                                    input_text=f"Customer ({display_name}) via WhatsApp: {redacted_text}{rag_snippet}",
                                    workspace_id=acct.workspace_id,
                                ),
                                settings=settings,
                            )
                            triggered_ai_runs += 1
                            conv.status = WhatsAppConversationStatus.AI_HANDLING.value
                            draft_reply, _ = redact_pii_text(
                                (agent_res.output_text or "Thank you for contacting us.")[:1500]
                            )
                            lowered_combined = f"{redacted_text} {draft_reply}".lower()
                            is_sensitive = any(
                                kw in lowered_combined for kw in _SENSITIVE_OUTBOUND_KEYWORDS
                            )
                            needs_approval = acct.require_approval_for_outbound or is_sensitive

                            out_row = WhatsAppMessage(
                                id=new_uuid(),
                                organization_id=acct.organization_id,
                                conversation_id=conv.id,
                                account_id=acct.id,
                                direction=WhatsAppMessageDirection.OUTBOUND.value,
                                message_type=WhatsAppMessageType.TEXT.value,
                                body_text=draft_reply,
                                status=(
                                    WhatsAppMessageStatus.PENDING_APPROVAL.value
                                    if needs_approval
                                    else WhatsAppMessageStatus.QUEUED.value
                                ),
                                execution_mode=acct.environment_mode,
                                requires_approval=needs_approval,
                                ai_execution_id=agent_res.id,
                                metadata_json={
                                    "sensitive_detected": is_sensitive,
                                    "rag_grounded": bool(rag_snippet),
                                    "recipient_phone_masked": wa_masked,
                                },
                            )
                            db.add(out_row)
                            await db.flush()

                            if needs_approval:
                                pending_approvals += 1
                                from app.modules.approvals.models import (
                                    ApprovalRiskLevel,
                                    ApprovalSourceModule,
                                )
                                from app.modules.approvals.schemas import (
                                    UnifiedApprovalCreateRequest,
                                )
                                from app.modules.approvals.service import (
                                    UnifiedApprovalService,
                                )

                                await UnifiedApprovalService.register_request(
                                    db,
                                    ctx=sys_ctx,
                                    payload=UnifiedApprovalCreateRequest(
                                        workspace_id=acct.workspace_id,
                                        source_module=ApprovalSourceModule.WHATSAPP,
                                        source_entity_type="whatsapp_message",
                                        source_entity_id=out_row.id,
                                        action_type="whatsapp_outbound_reply",
                                        title=f"WhatsApp AI reply approval ({wa_masked})",
                                        description=draft_reply[:400],
                                        risk_level=(
                                            ApprovalRiskLevel.CRITICAL
                                            if is_sensitive
                                            else ApprovalRiskLevel.HIGH
                                        ),
                                        payload={
                                            "conversation_id": conv.id,
                                            "message_id": out_row.id,
                                            "recipient_masked": wa_masked,
                                            "sensitive_detected": is_sensitive,
                                        },
                                        prevent_self_approval=False,
                                        idempotency_key=f"wa:{out_row.id}",
                                    ),
                                    settings=settings,
                                    vault_cipher=vault_cipher,
                                    commit=False,
                                    emit_notification=False,
                                )
                                await NotificationService.emit_notification(
                                    db,
                                    ctx=sys_ctx,
                                    payload=NotificationDispatchRequest(
                                        workspace_id=acct.workspace_id,
                                        category="WHATSAPP_APPROVAL",
                                        severity=NotificationSeverity.HIGH,
                                        title=f"WhatsApp reply awaiting approval ({wa_masked})",
                                        body=f"AI drafted a reply for {display_name}: {draft_reply[:240]}",
                                        channels=[NotificationChannel.IN_APP],
                                        source_module="whatsapp",
                                        source_entity_type="whatsapp_message",
                                        source_entity_id=out_row.id,
                                        metadata={
                                            "conversation_id": conv.id,
                                            "message_id": out_row.id,
                                            "sensitive_detected": is_sensitive,
                                        },
                                    ),
                                    settings=settings,
                                    vault_cipher=vault_cipher,
                                    commit=False,
                                )
                            else:
                                access_token = None
                                if acct.environment_mode != "SIMULATION" and acct.access_token_secret_id:
                                    access_token = await VaultService.decrypt_secret_internal(
                                        db,
                                        organization_id=acct.organization_id,
                                        secret_id=acct.access_token_secret_id,
                                        cipher=vault_cipher,
                                        actor_user_id=None,
                                        purpose=f"whatsapp_send:{acct.id}",
                                        request_id=request_id,
                                        execution_mode=acct.environment_mode,
                                    )
                                send_res = await resolved_adapter.send_payload(
                                    phone_number_id=acct.phone_number_id,
                                    api_version=acct.api_version,
                                    environment_mode=acct.environment_mode,
                                    access_token=access_token,
                                    payload={
                                        "messaging_product": "whatsapp",
                                        "to": norm_from.lstrip("+"),
                                        "type": "text",
                                        "text": {"body": draft_reply},
                                    },
                                    settings=settings,
                                    dns_resolver=dns_resolver,
                                    transport_override=transport_override,
                                )
                                out_row.external_message_id = send_res.external_message_id
                                out_row.status = (
                                    WhatsAppMessageStatus.SENT.value
                                    if send_res.success
                                    else WhatsAppMessageStatus.FAILED.value
                                )
                                out_row.error_message = send_res.error_message
                                await NotificationService.emit_notification(
                                    db,
                                    ctx=sys_ctx,
                                    payload=NotificationDispatchRequest(
                                        workspace_id=acct.workspace_id,
                                        category="WHATSAPP_MESSAGE",
                                        severity=NotificationSeverity.INFO,
                                        title=f"WhatsApp AI reply sent ({wa_masked})",
                                        body=draft_reply[:240],
                                        channels=[NotificationChannel.IN_APP],
                                        source_module="whatsapp",
                                        source_entity_type="whatsapp_message",
                                        source_entity_id=out_row.id,
                                    ),
                                    settings=settings,
                                    vault_cipher=vault_cipher,
                                    commit=False,
                                )
                            message_ids.append(out_row.id)
                        else:
                            await NotificationService.emit_notification(
                                db,
                                ctx=sys_ctx,
                                payload=NotificationDispatchRequest(
                                    workspace_id=acct.workspace_id,
                                    category="WHATSAPP_INBOUND",
                                    severity=NotificationSeverity.INFO,
                                    title=f"New WhatsApp message ({wa_masked})",
                                    body=redacted_text[:240],
                                    channels=[NotificationChannel.IN_APP],
                                    source_module="whatsapp",
                                    source_entity_type="whatsapp_message",
                                    source_entity_id=in_row.id,
                                ),
                                settings=settings,
                                vault_cipher=vault_cipher,
                                commit=False,
                            )

                        await IdempotencyService.mark_completed(
                            db,
                            record_id=claim.record_id,
                            result_ref={"message_id": in_row.id, "conversation_id": conv.id},
                        )

                        async with AuditService.org_chain_guard(acct.organization_id):
                            await AuditService.append_event(
                                db,
                                organization_id=acct.organization_id,
                                workspace_id=acct.workspace_id,
                                actor_user_id=None,
                                action="whatsapp.inbound.received",
                                resource_type="whatsapp_message",
                                resource_id=in_row.id,
                                outcome=AuditOutcome.SUCCESS,
                                request_id=request_id,
                                execution_mode=acct.environment_mode,
                                metadata={
                                    "conversation_id": conv.id,
                                    "wa_id_masked": wa_masked,
                                    "message_type": msg_type,
                                    "crm_contact_matched": bool(matched_contact),
                                    "opted_out": consent.opted_out,
                                },
                            )
                            await db.commit()

                        processed_messages += 1
                        conversation_ids.append(conv.id)
                        message_ids.append(in_row.id)

                # 2) Process Delivery Status Callbacks (sent -> delivered -> read / failed)
                raw_statuses = val.get("statuses")
                statuses_list: list[Any] = raw_statuses if isinstance(raw_statuses, list) else []
                for st_item in statuses_list:
                    if not isinstance(st_item, dict):
                        continue
                    ext_msg_id = str(st_item.get("id") or "").strip()
                    st_val = str(st_item.get("status") or "").strip().upper()
                    st_ts = str(st_item.get("timestamp") or "0").strip()
                    if not ext_msg_id or st_val not in {"SENT", "DELIVERED", "READ", "FAILED"}:
                        continue
                    st_key = f"status:{ext_msg_id}:{st_val}:{st_ts}"
                    source_key = f"whatsapp_status:{acct.id}"
                    async with IdempotencyService.key_guard(
                        acct.organization_id, source_key, st_key
                    ):
                        st_claim = await IdempotencyService.claim(
                            db,
                            organization_id=acct.organization_id,
                            source=source_key,
                            event_type="whatsapp.status_update",
                            idempotency_key=st_key,
                            payload_sha256=compute_payload_digest(st_item),
                            already_locked=True,
                        )
                        if st_claim.is_duplicate:
                            continue
                        target_msg = await db.scalar(
                            select(WhatsAppMessage).where(
                                WhatsAppMessage.organization_id == acct.organization_id,
                                WhatsAppMessage.account_id == acct.id,
                                WhatsAppMessage.external_message_id == ext_msg_id,
                            )
                        )
                        if target_msg is not None:
                            cur_rank = _STATUS_RANK.get(target_msg.status, 0)
                            new_rank = _STATUS_RANK.get(st_val, 0)
                            if st_val == WhatsAppMessageStatus.FAILED.value or new_rank >= cur_rank:
                                target_msg.status = st_val
                                target_msg.updated_at = utcnow()
                                if st_val == WhatsAppMessageStatus.FAILED.value:
                                    errs = st_item.get("errors")
                                    target_msg.error_message = str(errs)[:300] if errs else "Delivery failed"
                        await IdempotencyService.mark_completed(
                            db,
                            record_id=st_claim.record_id,
                            result_ref={"external_message_id": ext_msg_id, "status": st_val},
                        )
                        await db.commit()
                        processed_statuses += 1

        return WhatsAppWebhookProcessResult(
            status="EVENT_RECEIVED",
            processed_messages=processed_messages,
            duplicate_messages=duplicate_messages,
            processed_statuses=processed_statuses,
            triggered_ai_runs=triggered_ai_runs,
            pending_approvals=pending_approvals,
            conversation_ids=list(dict.fromkeys(conversation_ids)),
            message_ids=message_ids,
        )

    @classmethod
    async def simulate_inbound_message(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WhatsAppSimulateInboundRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> WhatsAppWebhookProcessResult:
        """Helper endpoint for SIMULATION accounts to test full Meta webhook intake cleanly."""
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == payload.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
                WhatsAppAccount.status == WhatsAppAccountStatus.ACTIVE.value,
            )
        )
        if acct is None:
            raise NotFoundError("Active WhatsApp account not found.")
        if acct.environment_mode != "SIMULATION":
            raise ForbiddenError("Local inbound simulator is restricted to SIMULATION accounts.")

        wamid = payload.external_message_id or f"wamid.SIM.IN.{new_uuid().replace('-', '')[:16]}"
        meta_payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": acct.waba_id,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": acct.display_phone_number,
                                    "phone_number_id": acct.phone_number_id,
                                },
                                "contacts": [
                                    {
                                        "profile": {"name": payload.sender_name},
                                        "wa_id": normalize_phone_digits(payload.sender_phone).lstrip("+"),
                                    }
                                ],
                                "messages": [
                                    {
                                        "from": normalize_phone_digits(payload.sender_phone).lstrip("+"),
                                        "id": wamid,
                                        "timestamp": str(int(time.time())),
                                        "type": "text",
                                        "text": {"body": payload.message_text},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
        raw_bytes = json.dumps(meta_payload).encode("utf-8")
        sig_header: str | None = None
        bypass_sig = True
        if acct.app_secret_id:
            app_sec = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=acct.app_secret_id,
                cipher=vault_cipher,
                actor_user_id=ctx.user_id,
                purpose="whatsapp_sim_sign",
                request_id=ctx.request_id,
                execution_mode="SIMULATION",
            )
            sig_header = compute_meta_hub_signature_256(app_sec, raw_bytes)
            bypass_sig = False

        return await cls.process_inbound_webhook(
            db,
            account_id=acct.id,
            raw_body=raw_bytes,
            signature_header=sig_header,
            settings=settings,
            vault_cipher=vault_cipher,
            request_id=ctx.request_id,
            bypass_signature_for_local_sim=bypass_sig,
        )

    @classmethod
    async def send_message(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WhatsAppSendMessageRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        adapter: WhatsAppProviderAdapter | None = None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
        commit: bool = True,
    ) -> WhatsAppMessageResponse:
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == payload.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
                WhatsAppAccount.status == WhatsAppAccountStatus.ACTIVE.value,
            )
        )
        if acct is None:
            raise NotFoundError("Active WhatsApp account not found.")

        norm_to = normalize_phone_digits(payload.recipient_phone)
        if not norm_to:
            raise ValidationDomainError("Valid recipient phone number is required.")
        wa_hash = hash_pii_identifier(norm_to)
        wa_masked = mask_phone_number(norm_to)

        # Consent / Opt-out enforcement
        consent = await db.scalar(
            select(WhatsAppConsent).where(
                WhatsAppConsent.organization_id == ctx.organization_id,
                WhatsAppConsent.phone_hash == wa_hash,
            )
        )
        if consent is not None and consent.opted_out:
            raise ForbiddenError(
                "Recipient has opted out of WhatsApp communications; outbound send is blocked."
            )

        conv = await db.scalar(
            select(WhatsAppConversation).where(
                WhatsAppConversation.organization_id == ctx.organization_id,
                WhatsAppConversation.account_id == acct.id,
                WhatsAppConversation.wa_id_hash == wa_hash,
            )
        )
        if conv is None:
            matched = await cls._lookup_crm_contact_by_phone(
                db, organization_id=ctx.organization_id, normalized_phone=norm_to
            )
            conv = WhatsAppConversation(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                account_id=acct.id,
                wa_id_hash=wa_hash,
                wa_id_masked=wa_masked,
                customer_display_name=(
                    f"{matched.first_name} {matched.last_name}".strip() if matched else wa_masked
                ),
                crm_contact_id=matched.id if matched else None,
                status=WhatsAppConversationStatus.OPEN.value,
            )
            db.add(conv)
            await db.flush()

        meta_api_payload: dict[str, Any]
        rendered_body: str
        template_name: str | None = None

        if payload.message_type == "text":
            if not (payload.body_text or "").strip():
                raise ValidationDomainError("body_text is required for text messages.")
            # Enforce Meta 24-hour customer service window policy!
            if not _is_window_active(conv.window_expires_at):
                raise ValidationDomainError(
                    "Outside Meta's 24-hour customer service window. "
                    "Free-form text messages are blocked; use an APPROVED WhatsApp template instead."
                )
            rendered_body = (payload.body_text or "").strip()
            meta_api_payload = {
                "messaging_product": "whatsapp",
                "to": norm_to.lstrip("+"),
                "type": "text",
                "text": {"body": rendered_body},
            }
        else:
            if not payload.template_name:
                raise ValidationDomainError("template_name is required for template messages.")
            tpl = await db.scalar(
                select(WhatsAppTemplate).where(
                    WhatsAppTemplate.organization_id == ctx.organization_id,
                    WhatsAppTemplate.account_id == acct.id,
                    WhatsAppTemplate.name == payload.template_name.strip(),
                    WhatsAppTemplate.language_code == payload.template_language.strip(),
                )
            )
            if tpl is None:
                raise NotFoundError("WhatsApp template not found for this account.")
            if tpl.approval_status != WhatsAppTemplateApprovalStatus.APPROVED.value:
                raise ValidationDomainError(
                    f"Template '{tpl.name}' is not APPROVED (status={tpl.approval_status})."
                )
            if len(payload.template_parameters) != tpl.placeholder_count:
                raise ValidationDomainError(
                    f"Template '{tpl.name}' expects {tpl.placeholder_count} parameter(s), "
                    f"got {len(payload.template_parameters)}."
                )
            if tpl.category == "MARKETING" and (consent is None or not consent.marketing_opt_in):
                raise ForbiddenError(
                    "Marketing WhatsApp templates require explicit marketing_opt_in consent."
                )
            rendered_body = tpl.body_template
            for idx, param_val in enumerate(payload.template_parameters, start=1):
                rendered_body = rendered_body.replace(f"{{{{{idx}}}}}", param_val)
            template_name = tpl.name
            meta_api_payload = {
                "messaging_product": "whatsapp",
                "to": norm_to.lstrip("+"),
                "type": "template",
                "template": {
                    "name": tpl.name,
                    "language": {"code": tpl.language_code},
                    "components": (
                        [
                            {
                                "type": "body",
                                "parameters": [
                                    {"type": "text", "text": p} for p in payload.template_parameters
                                ],
                            }
                        ]
                        if payload.template_parameters
                        else []
                    ),
                },
            }

        safe_body, had_pii = redact_pii_text(rendered_body)
        has_sensitive_kw = any(kw in rendered_body.lower() for kw in _SENSITIVE_OUTBOUND_KEYWORDS)
        needs_approval = payload.sensitive_action or has_sensitive_kw or (
            acct.require_approval_for_outbound and not payload.bypass_approval_if_low_risk
        )

        msg_row = WhatsAppMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            account_id=acct.id,
            direction=WhatsAppMessageDirection.OUTBOUND.value,
            message_type=payload.message_type,
            body_text=safe_body,
            template_name=template_name,
            status=(
                WhatsAppMessageStatus.PENDING_APPROVAL.value
                if needs_approval
                else WhatsAppMessageStatus.QUEUED.value
            ),
            execution_mode=acct.environment_mode,
            requires_approval=needs_approval,
            metadata_json={
                "pii_redacted": had_pii,
                "recipient_phone_masked": wa_masked,
                "sensitive_action": payload.sensitive_action or has_sensitive_kw,
                "meta_payload_type": payload.message_type,
                "template_language": payload.template_language if template_name else None,
            },
        )
        db.add(msg_row)
        await db.flush()

        if needs_approval:
            await NotificationService.emit_notification(
                db,
                ctx=ctx,
                payload=NotificationDispatchRequest(
                    workspace_id=acct.workspace_id,
                    category="WHATSAPP_APPROVAL",
                    severity=NotificationSeverity.HIGH,
                    title=f"Outbound WhatsApp message requires approval ({wa_masked})",
                    body=safe_body[:240],
                    channels=[NotificationChannel.IN_APP],
                    source_module="whatsapp",
                    source_entity_type="whatsapp_message",
                    source_entity_id=msg_row.id,
                ),
                settings=settings,
                vault_cipher=vault_cipher,
                commit=False,
            )
        else:
            resolved_adapter = adapter or MetaWhatsAppCloudAdapter()
            access_token = None
            if acct.environment_mode != "SIMULATION" and acct.access_token_secret_id:
                if vault_cipher is None:
                    raise ValidationDomainError("Vault cipher required for external WhatsApp dispatch.")
                access_token = await VaultService.decrypt_secret_internal(
                    db,
                    organization_id=ctx.organization_id,
                    secret_id=acct.access_token_secret_id,
                    cipher=vault_cipher,
                    actor_user_id=ctx.user_id,
                    purpose=f"whatsapp_send:{acct.id}",
                    request_id=ctx.request_id,
                    execution_mode=acct.environment_mode,
                )
            res = await resolved_adapter.send_payload(
                phone_number_id=acct.phone_number_id,
                api_version=acct.api_version,
                environment_mode=acct.environment_mode,
                access_token=access_token,
                payload=meta_api_payload,
                settings=settings,
                dns_resolver=dns_resolver,
                transport_override=transport_override,
            )
            msg_row.external_message_id = res.external_message_id
            msg_row.status = (
                WhatsAppMessageStatus.SENT.value if res.success else WhatsAppMessageStatus.FAILED.value
            )
            msg_row.error_message = res.error_message

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                actor_user_id=ctx.user_id if ctx.user_id != "whatsapp-webhook" else None,
                action="whatsapp.outbound.created",
                resource_type="whatsapp_message",
                resource_id=msg_row.id,
                outcome=(
                    AuditOutcome.FAILURE
                    if msg_row.status == WhatsAppMessageStatus.FAILED.value
                    else AuditOutcome.SUCCESS
                ),
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={
                    "conversation_id": conv.id,
                    "message_type": msg_row.message_type,
                    "status": msg_row.status,
                    "requires_approval": msg_row.requires_approval,
                    "recipient_phone_masked": wa_masked,
                },
            )
            if commit:
                await db.commit()

        return _msg_to_resp(msg_row)

    @classmethod
    async def approve_message(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        message_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
        adapter: WhatsAppProviderAdapter | None = None,
    ) -> WhatsAppMessageResponse:
        msg = await db.scalar(
            select(WhatsAppMessage).where(
                WhatsAppMessage.id == message_id,
                WhatsAppMessage.organization_id == ctx.organization_id,
            )
        )
        if msg is None:
            raise NotFoundError("WhatsApp message not found.")
        if msg.status != WhatsAppMessageStatus.PENDING_APPROVAL.value:
            raise ConflictError(f"Message is not pending approval (status={msg.status}).")

        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == msg.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
            )
        )
        if acct is None or acct.status != WhatsAppAccountStatus.ACTIVE.value:
            raise NotFoundError("Associated active WhatsApp account not found.")

        resolved_adapter = adapter or MetaWhatsAppCloudAdapter()
        access_token = None
        if acct.environment_mode != "SIMULATION" and acct.access_token_secret_id:
            access_token = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=acct.access_token_secret_id,
                cipher=vault_cipher,
                actor_user_id=ctx.user_id,
                purpose=f"whatsapp_approved_send:{acct.id}",
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
            )

        res = await resolved_adapter.send_payload(
            phone_number_id=acct.phone_number_id,
            api_version=acct.api_version,
            environment_mode=acct.environment_mode,
            access_token=access_token,
            payload={
                "messaging_product": "whatsapp",
                "to": msg.conversation_id,
                "type": "text",
                "text": {"body": msg.body_text},
            },
            settings=settings,
        )
        msg.approved_by = ctx.user_id
        msg.approved_at = utcnow()
        msg.external_message_id = res.external_message_id
        msg.status = (
            WhatsAppMessageStatus.SENT.value if res.success else WhatsAppMessageStatus.FAILED.value
        )
        msg.error_message = res.error_message
        msg.updated_at = utcnow()

        await NotificationService.emit_notification(
            db,
            ctx=ctx,
            payload=NotificationDispatchRequest(
                workspace_id=acct.workspace_id,
                category="WHATSAPP_APPROVED",
                severity=NotificationSeverity.INFO,
                title="WhatsApp message approved and dispatched",
                body=f"Message {msg.id[:8]} status={msg.status}.",
                channels=[NotificationChannel.IN_APP],
                source_module="whatsapp",
                source_entity_type="whatsapp_message",
                source_entity_id=msg.id,
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            commit=False,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.message.approved",
                resource_type="whatsapp_message",
                resource_id=msg.id,
                outcome=AuditOutcome.SUCCESS if res.success else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={"status": msg.status, "external_message_id": msg.external_message_id},
            )
            await db.commit()

        return _msg_to_resp(msg)

    @staticmethod
    async def reject_message(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        message_id: str,
        payload: WhatsAppApprovalDecisionRequest,
    ) -> WhatsAppMessageResponse:
        msg = await db.scalar(
            select(WhatsAppMessage).where(
                WhatsAppMessage.id == message_id,
                WhatsAppMessage.organization_id == ctx.organization_id,
            )
        )
        if msg is None:
            raise NotFoundError("WhatsApp message not found.")
        if msg.status != WhatsAppMessageStatus.PENDING_APPROVAL.value:
            raise ConflictError(f"Message is not pending approval (status={msg.status}).")
        msg.status = WhatsAppMessageStatus.REJECTED.value
        msg.approved_by = ctx.user_id
        msg.approved_at = utcnow()
        msg.rejection_reason = payload.reason.strip() or "Rejected by reviewer"
        msg.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.message.rejected",
                resource_type="whatsapp_message",
                resource_id=msg.id,
                outcome=AuditOutcome.DENIED,
                request_id=ctx.request_id,
                execution_mode=msg.execution_mode,
                metadata={"reason": msg.rejection_reason},
            )
            await db.commit()
        return _msg_to_resp(msg)

    @classmethod
    async def retry_message(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        message_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
        clear_sim_fail_marker: bool = True,
        adapter: WhatsAppProviderAdapter | None = None,
    ) -> WhatsAppMessageResponse:
        msg = await db.scalar(
            select(WhatsAppMessage).where(
                WhatsAppMessage.id == message_id,
                WhatsAppMessage.organization_id == ctx.organization_id,
                WhatsAppMessage.direction == WhatsAppMessageDirection.OUTBOUND.value,
            )
        )
        if msg is None:
            raise NotFoundError("Outbound WhatsApp message not found.")
        if msg.status != WhatsAppMessageStatus.FAILED.value:
            raise ConflictError(f"Only FAILED messages can be retried (status={msg.status}).")
        if msg.retry_count >= _MAX_OUTBOUND_RETRIES:
            raise ConflictError(
                f"Maximum retry count ({_MAX_OUTBOUND_RETRIES}) exceeded for message."
            )

        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == msg.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
            )
        )
        if acct is None:
            raise NotFoundError("Associated WhatsApp account not found.")

        body_for_retry = (
            msg.body_text.replace("[SIM_FAIL]", "").strip()
            if clear_sim_fail_marker and acct.environment_mode == "SIMULATION"
            else msg.body_text
        )
        msg.retry_count += 1
        resolved_adapter = adapter or MetaWhatsAppCloudAdapter()
        res = await resolved_adapter.send_payload(
            phone_number_id=acct.phone_number_id,
            api_version=acct.api_version,
            environment_mode=acct.environment_mode,
            access_token=None,
            payload={
                "messaging_product": "whatsapp",
                "to": msg.conversation_id,
                "type": "text",
                "text": {"body": body_for_retry or "Retry delivery"},
            },
            settings=settings,
        )
        msg.external_message_id = res.external_message_id or msg.external_message_id
        msg.status = (
            WhatsAppMessageStatus.SENT.value if res.success else WhatsAppMessageStatus.FAILED.value
        )
        msg.error_message = res.error_message
        msg.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.message.retried",
                resource_type="whatsapp_message",
                resource_id=msg.id,
                outcome=AuditOutcome.SUCCESS if res.success else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={"retry_count": msg.retry_count, "status": msg.status},
            )
            await db.commit()
        return _msg_to_resp(msg)

    @staticmethod
    async def handoff_conversation(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        conversation_id: str,
        payload: WhatsAppHandoffRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> WhatsAppConversationResponse:
        conv = await db.scalar(
            select(WhatsAppConversation).where(
                WhatsAppConversation.id == conversation_id,
                WhatsAppConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("WhatsApp conversation not found.")

        conv.status = WhatsAppConversationStatus.HUMAN_HANDOFF.value
        conv.assigned_user_id = payload.assigned_user_id or ctx.user_id
        conv.updated_at = utcnow()

        await NotificationService.emit_notification(
            db,
            ctx=ctx,
            payload=NotificationDispatchRequest(
                recipient_user_id=conv.assigned_user_id,
                workspace_id=conv.workspace_id,
                category="WHATSAPP_HANDOFF",
                severity=NotificationSeverity.WARNING,
                title=f"WhatsApp conversation handed off ({conv.wa_id_masked})",
                body=payload.reason.strip(),
                channels=[NotificationChannel.IN_APP],
                source_module="whatsapp",
                source_entity_type="whatsapp_conversation",
                source_entity_id=conv.id,
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            commit=False,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=conv.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.conversation.handoff",
                resource_type="whatsapp_conversation",
                resource_id=conv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "assigned_user_id": conv.assigned_user_id,
                    "reason": payload.reason.strip(),
                },
            )
            await db.commit()
        return _conv_to_resp(conv)

    @staticmethod
    async def list_conversations(
        db: AsyncSession, *, ctx: AuthContext, account_id: str | None = None
    ) -> list[WhatsAppConversationResponse]:
        stmt = select(WhatsAppConversation).where(
            WhatsAppConversation.organization_id == ctx.organization_id
        )
        if account_id:
            stmt = stmt.where(WhatsAppConversation.account_id == account_id)
        rows = list(
            (await db.scalars(stmt.order_by(WhatsAppConversation.updated_at.desc()))).all()
        )
        return [_conv_to_resp(r) for r in rows]

    @staticmethod
    async def list_messages(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        conversation_id: str | None = None,
        status_filter: str | None = None,
    ) -> list[WhatsAppMessageResponse]:
        stmt = select(WhatsAppMessage).where(
            WhatsAppMessage.organization_id == ctx.organization_id
        )
        if conversation_id:
            stmt = stmt.where(WhatsAppMessage.conversation_id == conversation_id)
        if status_filter:
            stmt = stmt.where(WhatsAppMessage.status == status_filter.strip().upper())
        rows = list((await db.scalars(stmt.order_by(WhatsAppMessage.created_at.asc()))).all())
        return [_msg_to_resp(r) for r in rows]

    @classmethod
    async def test_connection(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        account_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        """Verify WhatsApp Cloud API phone_number_id connectivity and webhook readiness."""
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
            )
        )
        if acct is None:
            raise NotFoundError("WhatsApp account not found in this organization.")

        webhook_health = {
            "webhook_path": f"/api/v1/whatsapp/webhooks/{acct.id}",
            "verify_token_configured": bool(acct.verify_token_secret_id),
            "hmac_app_secret_configured": bool(acct.app_secret_id),
            "access_token_configured": bool(acct.access_token_secret_id),
            "require_approval_for_outbound": acct.require_approval_for_outbound,
        }

        if acct.environment_mode == "SIMULATION" and transport is None:
            return {
                "account_id": acct.id,
                "ok": True,
                "status": "SIMULATION",
                "environment_mode": acct.environment_mode,
                "message": "WhatsApp simulation account ready locally (no external Meta Graph API call).",
                "webhook_health": webhook_health,
            }

        if not acct.access_token_secret_id:
            return {
                "account_id": acct.id,
                "ok": False,
                "status": "MISSING_CREDENTIALS",
                "environment_mode": acct.environment_mode,
                "message": "Meta Graph API access_token is not stored in Vault for this account.",
                "webhook_health": webhook_health,
            }

        if not settings.whatsapp_external_enabled and transport is None:
            return {
                "account_id": acct.id,
                "ok": False,
                "status": "BLOCKED_EXTERNAL_DISABLED",
                "environment_mode": acct.environment_mode,
                "message": "External Meta Graph API calls are disabled (WHATSAPP_EXTERNAL_ENABLED=false).",
                "webhook_health": webhook_health,
            }

        access_token = await VaultService.decrypt_secret_internal(
            db,
            organization_id=ctx.organization_id,
            secret_id=acct.access_token_secret_id,
            cipher=vault_cipher,
            actor_user_id=ctx.user_id,
            purpose=f"whatsapp_connection_test:{acct.id}",
            request_id=ctx.request_id,
            execution_mode=acct.environment_mode,
        )
        url = f"https://graph.facebook.com/{acct.api_version}/{acct.phone_number_id}"
        client_kwargs: dict[str, Any] = {"timeout": 10.0}
        if transport is not None:
            client_kwargs["transport"] = transport

        ok = False
        status_label = "ERROR"
        message = ""
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                resp = await client.get(
                    url,
                    params={"fields": "id,display_phone_number,verified_name"},
                    headers={"Authorization": f"Bearer {access_token}"},
                )
            if resp.status_code == 200:
                ok = True
                status_label = "CONNECTED"
                data = resp.json()
                verified = data.get("verified_name") or acct.display_phone_number
                message = f"Meta WhatsApp Cloud API verified ({verified})."
            else:
                status_label = "ERROR"
                message = f"Meta Graph API rejected credentials (HTTP {resp.status_code})."
        except httpx.HTTPError as exc:
            status_label = "ERROR"
            message = f"Meta Graph API network failure: {type(exc).__name__}"

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=acct.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.account.connection_tested",
                resource_type="whatsapp_account",
                resource_id=acct.id,
                outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={"ok": ok, "status": status_label},
            )
            await db.commit()

        return {
            "account_id": acct.id,
            "ok": ok,
            "status": status_label,
            "environment_mode": acct.environment_mode,
            "message": message,
            "webhook_health": webhook_health,
        }

    @classmethod
    async def route_conversation_to_agent(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        conversation_id: str,
        agent_id: str | None,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> WhatsAppMessageResponse:
        """Route latest inbound WhatsApp message to an AI agent and draft an approval-gated reply."""
        conv = await db.scalar(
            select(WhatsAppConversation).where(
                WhatsAppConversation.id == conversation_id,
                WhatsAppConversation.organization_id == ctx.organization_id,
            )
        )
        if conv is None:
            raise NotFoundError("WhatsApp conversation not found.")
        acct = await db.scalar(
            select(WhatsAppAccount).where(
                WhatsAppAccount.id == conv.account_id,
                WhatsAppAccount.organization_id == ctx.organization_id,
            )
        )
        if acct is None:
            raise NotFoundError("Parent WhatsApp account not found.")

        resolved_agent_id = agent_id or acct.default_agent_id
        if not resolved_agent_id:
            raise ValidationDomainError(
                "Provide agent_id or configure default_agent_id on the WhatsApp account."
            )

        msgs = list(
            (
                await db.scalars(
                    select(WhatsAppMessage)
                    .where(
                        WhatsAppMessage.organization_id == ctx.organization_id,
                        WhatsAppMessage.conversation_id == conv.id,
                    )
                    .order_by(WhatsAppMessage.created_at.desc())
                    .limit(5)
                )
            ).all()
        )
        latest_inbound = next(
            (m for m in msgs if m.direction == WhatsAppMessageDirection.INBOUND.value),
            msgs[0] if msgs else None,
        )
        customer_msg = latest_inbound.body_text if latest_inbound else "Customer inquiry"

        exec_resp = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=resolved_agent_id,
            payload=AgentRunRequest(
                input_text=f"WhatsApp customer ({conv.customer_display_name or conv.wa_id_masked}) says: {customer_msg}\nDraft a helpful, concise reply.",
                workspace_id=conv.workspace_id,
                session_id=f"wa:{conv.id}",
            ),
            settings=settings,
            vault_cipher=vault_cipher,
        )

        # Always honor outbound approval gate unless explicitly disabled on the account
        requires_approval = acct.require_approval_for_outbound or not acct.auto_reply_enabled
        draft_msg = WhatsAppMessage(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            conversation_id=conv.id,
            account_id=acct.id,
            direction=WhatsAppMessageDirection.OUTBOUND.value,
            message_type=WhatsAppMessageType.TEXT.value,
            body_text=exec_resp.output_text[:4000],
            status=(
                WhatsAppMessageStatus.PENDING_APPROVAL.value
                if requires_approval
                else WhatsAppMessageStatus.QUEUED.value
            ),
            execution_mode=acct.environment_mode,
            requires_approval=requires_approval,
            ai_execution_id=exec_resp.id,
            metadata_json={"routed_agent_id": resolved_agent_id, "provider": exec_resp.provider},
        )
        conv.status = WhatsAppConversationStatus.AI_HANDLING.value
        conv.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(draft_msg)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=conv.workspace_id,
                actor_user_id=ctx.user_id,
                action="whatsapp.conversation.routed_to_agent",
                resource_type="whatsapp_message",
                resource_id=draft_msg.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=acct.environment_mode,
                metadata={
                    "agent_id": resolved_agent_id,
                    "agent_execution_id": exec_resp.id,
                    "requires_approval": requires_approval,
                },
            )
            await db.commit()
            await db.refresh(draft_msg)
        return _msg_to_resp(draft_msg)
