"""Business logic for Module 20 (Omnichannel Notification Center)."""

from __future__ import annotations

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ConflictError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.logging import mask_phone_number, redact_pii_text, redact_sensitive_data
from app.core.rbac import AuthContext, RoleName
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import OrganizationMembership
from app.modules.integrations.models import WebhookDirection, WebhookEndpoint
from app.modules.integrations.schemas import OutboundWebhookDispatchRequest
from app.modules.integrations.service import IntegrationHubService
from app.modules.mcp_gateway.security import DNSResolver
from app.modules.notifications.adapters import (
    EmailNotificationAdapter,
    SimulationEmailAdapter,
)
from app.modules.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationDelivery,
    NotificationDeliveryStatus,
    NotificationPreference,
)
from app.modules.notifications.schemas import (
    NotificationDeliveryResponse,
    NotificationDispatchRequest,
    NotificationListResponse,
    NotificationPreferenceResponse,
    NotificationPreferenceUpdateRequest,
    NotificationResponse,
)


def _delivery_to_resp(row: NotificationDelivery) -> NotificationDeliveryResponse:
    return NotificationDeliveryResponse(
        id=row.id,
        organization_id=row.organization_id,
        notification_id=row.notification_id,
        channel=row.channel,
        target_address=row.target_address,
        execution_mode=row.execution_mode,
        status=row.status,
        attempt_count=row.attempt_count,
        max_attempts=row.max_attempts,
        last_error=row.last_error,
        provider_message_id=row.provider_message_id,
        delivered_at=row.delivered_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _notif_to_resp(
    row: Notification, deliveries: list[NotificationDelivery] | None = None
) -> NotificationResponse:
    return NotificationResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        recipient_user_id=row.recipient_user_id,
        category=row.category,
        severity=row.severity,
        title=row.title,
        body=row.body,
        source_module=row.source_module,
        source_entity_type=row.source_entity_type,
        source_entity_id=row.source_entity_id,
        metadata_json=dict(row.metadata_json or {}),
        is_read=row.is_read,
        read_at=row.read_at,
        created_at=row.created_at,
        deliveries=[_delivery_to_resp(d) for d in (deliveries or [])],
    )


def _pref_to_resp(row: NotificationPreference) -> NotificationPreferenceResponse:
    return NotificationPreferenceResponse(
        id=row.id,
        organization_id=row.organization_id,
        user_id=row.user_id,
        in_app_enabled=row.in_app_enabled,
        webhook_enabled=row.webhook_enabled,
        email_enabled=row.email_enabled,
        whatsapp_enabled=row.whatsapp_enabled,
        voice_alerts_enabled=row.voice_alerts_enabled,
        webhook_endpoint_id=row.webhook_endpoint_id,
        email_address=row.email_address,
        whatsapp_phone_masked=row.whatsapp_phone_masked,
        muted_categories=list(row.muted_categories_json or []),
        updated_at=row.updated_at,
    )


class NotificationService:
    """Unified omnichannel notification service with preferences, retries, and audit logging."""

    @staticmethod
    async def _resolve_recipient_user_id(
        db: AsyncSession,
        *,
        organization_id: str,
        requested_user_id: str | None,
        fallback_user_id: str | None,
    ) -> str:
        candidate = requested_user_id or fallback_user_id
        if candidate and candidate not in {"webhook-system", "whatsapp-webhook", "voice-system"}:
            member = await db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.user_id == candidate,
                )
            )
            if member is None:
                raise NotFoundError("Notification recipient user not found in this organization.")
            return candidate

        # System/webhook-initiated notifications route to an org admin/ops manager
        admin_member = await db.scalar(
            select(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role.in_(
                    [RoleName.TENANT_ADMIN.value, RoleName.SUPER_ADMIN.value, RoleName.OPS_MANAGER.value]
                ),
            )
            .limit(1)
        )
        if admin_member is None:
            admin_member = await db.scalar(
                select(OrganizationMembership)
                .where(OrganizationMembership.organization_id == organization_id)
                .limit(1)
            )
        if admin_member is None:
            raise NotFoundError("No eligible notification recipient found in organization.")
        return admin_member.user_id

    @classmethod
    async def get_or_create_preferences(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        user_id: str,
    ) -> NotificationPreference:
        pref = await db.scalar(
            select(NotificationPreference).where(
                NotificationPreference.organization_id == organization_id,
                NotificationPreference.user_id == user_id,
            )
        )
        if pref is not None:
            return pref
        pref = NotificationPreference(
            id=new_uuid(),
            organization_id=organization_id,
            user_id=user_id,
            in_app_enabled=True,
            webhook_enabled=False,
            email_enabled=False,
            whatsapp_enabled=False,
            voice_alerts_enabled=True,
            muted_categories_json=[],
        )
        db.add(pref)
        await db.flush()
        return pref

    @classmethod
    async def get_preferences_response(
        cls, db: AsyncSession, *, ctx: AuthContext
    ) -> NotificationPreferenceResponse:
        pref = await cls.get_or_create_preferences(
            db, organization_id=ctx.organization_id, user_id=ctx.user_id
        )
        await db.commit()
        return _pref_to_resp(pref)

    @classmethod
    async def update_preferences(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: NotificationPreferenceUpdateRequest,
        execution_mode: str = "SIMULATION",
    ) -> NotificationPreferenceResponse:
        pref = await cls.get_or_create_preferences(
            db, organization_id=ctx.organization_id, user_id=ctx.user_id
        )
        if payload.webhook_endpoint_id is not None:
            if payload.webhook_endpoint_id == "":
                pref.webhook_endpoint_id = None
            else:
                wh = await db.scalar(
                    select(WebhookEndpoint).where(
                        WebhookEndpoint.id == payload.webhook_endpoint_id,
                        WebhookEndpoint.organization_id == ctx.organization_id,
                        WebhookEndpoint.direction == WebhookDirection.OUTBOUND.value,
                    )
                )
                if wh is None:
                    raise NotFoundError("Outbound webhook endpoint not found in this organization.")
                pref.webhook_endpoint_id = wh.id

        if payload.in_app_enabled is not None:
            pref.in_app_enabled = payload.in_app_enabled
        if payload.webhook_enabled is not None:
            pref.webhook_enabled = payload.webhook_enabled
        if payload.email_enabled is not None:
            pref.email_enabled = payload.email_enabled
        if payload.whatsapp_enabled is not None:
            pref.whatsapp_enabled = payload.whatsapp_enabled
        if payload.voice_alerts_enabled is not None:
            pref.voice_alerts_enabled = payload.voice_alerts_enabled
        if payload.email_address is not None:
            cleaned_email = payload.email_address.strip()
            if cleaned_email and "@" not in cleaned_email:
                raise ValidationDomainError("Invalid notification email address.")
            pref.email_address = cleaned_email or None
        if payload.whatsapp_phone is not None:
            pref.whatsapp_phone_masked = (
                mask_phone_number(payload.whatsapp_phone) if payload.whatsapp_phone.strip() else None
            )
        if payload.muted_categories is not None:
            pref.muted_categories_json = sorted(
                {c.strip().upper() for c in payload.muted_categories if c.strip()}
            )
        pref.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="notifications.preferences.updated",
                resource_type="notification_preference",
                resource_id=pref.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "in_app_enabled": pref.in_app_enabled,
                    "webhook_enabled": pref.webhook_enabled,
                    "email_enabled": pref.email_enabled,
                    "whatsapp_enabled": pref.whatsapp_enabled,
                    "voice_alerts_enabled": pref.voice_alerts_enabled,
                    "muted_categories_count": len(pref.muted_categories_json or []),
                },
            )
            await db.commit()

        return _pref_to_resp(pref)

    @classmethod
    async def emit_notification(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: NotificationDispatchRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        email_adapter: EmailNotificationAdapter | None = None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
        commit: bool = True,
    ) -> NotificationResponse:
        """Persist an in-app notification and dispatch across requested omnichannel adapters."""
        recipient_id = await cls._resolve_recipient_user_id(
            db,
            organization_id=ctx.organization_id,
            requested_user_id=payload.recipient_user_id,
            fallback_user_id=ctx.user_id,
        )
        pref = await cls.get_or_create_preferences(
            db, organization_id=ctx.organization_id, user_id=recipient_id
        )

        safe_title, _ = redact_pii_text(payload.title.strip())
        safe_body, _ = redact_pii_text(payload.body.strip())
        safe_meta = redact_sensitive_data(dict(payload.metadata or {}))
        if not isinstance(safe_meta, dict):
            safe_meta = {}

        category_upper = payload.category.strip().upper()
        muted_set = {c.upper() for c in (pref.muted_categories_json or [])}

        notif = Notification(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            recipient_user_id=recipient_id,
            category=category_upper,
            severity=payload.severity.value,
            title=safe_title,
            body=safe_body,
            source_module=payload.source_module.strip().lower(),
            source_entity_type=payload.source_entity_type,
            source_entity_id=payload.source_entity_id,
            metadata_json=safe_meta,
            is_read=False,
        )
        db.add(notif)
        await db.flush()

        requested_channels = list(dict.fromkeys(payload.channels or [NotificationChannel.IN_APP]))
        deliveries: list[NotificationDelivery] = []
        resolved_email_adapter = email_adapter or SimulationEmailAdapter()
        exec_mode = settings.default_execution_mode

        for ch in requested_channels:
            delivery = NotificationDelivery(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                notification_id=notif.id,
                channel=ch.value,
                target_address="",
                execution_mode=exec_mode,
                status=NotificationDeliveryStatus.PENDING.value,
                attempt_count=0,
                max_attempts=1 + settings.notification_webhook_max_retries,
            )

            if category_upper in muted_set:
                delivery.status = NotificationDeliveryStatus.SKIPPED.value
                delivery.last_error = f"Category '{category_upper}' is muted by user preference."
                db.add(delivery)
                deliveries.append(delivery)
                continue

            if ch == NotificationChannel.IN_APP:
                delivery.target_address = f"user:{recipient_id}"
                delivery.attempt_count = 1
                if pref.in_app_enabled:
                    delivery.status = NotificationDeliveryStatus.DELIVERED.value
                    delivery.delivered_at = utcnow()
                    delivery.provider_message_id = f"inapp-{notif.id[:12]}"
                else:
                    delivery.status = NotificationDeliveryStatus.SKIPPED.value
                    delivery.last_error = "In-app notifications disabled by user preference."

            elif ch == NotificationChannel.VOICE_ALERT:
                delivery.target_address = f"voice-alert:user:{recipient_id}"
                delivery.attempt_count = 1
                if pref.voice_alerts_enabled:
                    delivery.status = NotificationDeliveryStatus.DELIVERED.value
                    delivery.delivered_at = utcnow()
                    delivery.provider_message_id = f"voice-alert-{notif.id[:12]}"
                else:
                    delivery.status = NotificationDeliveryStatus.SKIPPED.value
                    delivery.last_error = "Voice alerts disabled by user preference."

            elif ch == NotificationChannel.EMAIL:
                target_email = (payload.email_override or pref.email_address or "").strip()
                masked_email = (
                    f"{target_email[:2]}***@{target_email.split('@', 1)[1]}"
                    if "@" in target_email
                    else ""
                )
                delivery.target_address = masked_email or "unconfigured"
                if not pref.email_enabled and not payload.email_override:
                    delivery.status = NotificationDeliveryStatus.SKIPPED.value
                    delivery.last_error = "Email channel disabled by user preference."
                else:
                    delivery.attempt_count = 1
                    res = await resolved_email_adapter.send_email(
                        to_email=target_email,
                        subject=safe_title,
                        body=safe_body,
                        execution_mode=exec_mode,
                    )
                    delivery.execution_mode = res.execution_mode
                    if res.delivered:
                        delivery.status = NotificationDeliveryStatus.DELIVERED.value
                        delivery.provider_message_id = res.provider_message_id
                        delivery.delivered_at = utcnow()
                    else:
                        delivery.status = NotificationDeliveryStatus.FAILED.value
                        delivery.last_error = res.error_message

            elif ch == NotificationChannel.WEBHOOK:
                target_wh_id = payload.webhook_endpoint_id or pref.webhook_endpoint_id
                delivery.target_address = f"webhook:{target_wh_id}" if target_wh_id else "unconfigured"
                if not target_wh_id:
                    delivery.status = NotificationDeliveryStatus.FAILED.value
                    delivery.attempt_count = 1
                    delivery.last_error = "No outbound webhook endpoint configured for notification."
                elif vault_cipher is None:
                    delivery.status = NotificationDeliveryStatus.FAILED.value
                    delivery.attempt_count = 1
                    delivery.last_error = "Vault cipher unavailable for webhook signing."
                else:
                    delivery.attempt_count = 1
                    try:
                        wh_resp = await IntegrationHubService.dispatch_outbound_webhook(
                            db,
                            ctx=ctx,
                            webhook_id=target_wh_id,
                            payload=OutboundWebhookDispatchRequest(
                                event_type=f"notification.{category_upper.lower()}",
                                idempotency_key=f"notif-{notif.id}-wh-{delivery.attempt_count}",
                                payload={
                                    "notification_id": notif.id,
                                    "category": category_upper,
                                    "severity": payload.severity.value,
                                    "title": safe_title,
                                    "body": safe_body,
                                    "source_module": notif.source_module,
                                },
                                is_idempotent_operation=True,
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                            dns_resolver=dns_resolver,
                            transport_override=transport_override,
                        )
                        if wh_resp.status in {"DELIVERED", "DUPLICATE"}:
                            delivery.status = NotificationDeliveryStatus.DELIVERED.value
                            delivery.provider_message_id = wh_resp.id
                            delivery.delivered_at = utcnow()
                        else:
                            delivery.status = NotificationDeliveryStatus.FAILED.value
                            delivery.last_error = wh_resp.error_message or f"Webhook status={wh_resp.status}"
                    except (AppError, RuntimeError, ValueError) as exc:
                        delivery.status = NotificationDeliveryStatus.FAILED.value
                        delivery.last_error = str(getattr(exc, "detail", exc))[:300]

            elif ch == NotificationChannel.WHATSAPP:
                target_phone = (payload.whatsapp_recipient_phone or "").strip()
                delivery.target_address = (
                    mask_phone_number(target_phone)
                    if target_phone
                    else (pref.whatsapp_phone_masked or "unconfigured")
                )
                delivery.attempt_count = 1
                if not payload.whatsapp_account_id or not target_phone:
                    if pref.whatsapp_enabled and pref.whatsapp_phone_masked:
                        delivery.status = NotificationDeliveryStatus.SENT.value
                        delivery.execution_mode = "SIMULATION"
                        delivery.provider_message_id = f"sim-wa-notif-{notif.id[:10]}"
                        delivery.delivered_at = utcnow()
                    else:
                        delivery.status = NotificationDeliveryStatus.SKIPPED.value
                        delivery.last_error = (
                            "WhatsApp account/recipient not configured or disabled in preferences."
                        )
                else:
                    # Lazy import avoids circular dependency with WhatsApp module
                    from app.modules.whatsapp.schemas import WhatsAppSendMessageRequest
                    from app.modules.whatsapp.service import WhatsAppService

                    try:
                        wa_msg = await WhatsAppService.send_message(
                            db,
                            ctx=ctx,
                            payload=WhatsAppSendMessageRequest(
                                account_id=payload.whatsapp_account_id,
                                recipient_phone=target_phone,
                                message_type="text",
                                body_text=f"[{safe_title}] {safe_body}"[:1000],
                                bypass_approval_if_low_risk=True,
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                            dns_resolver=dns_resolver,
                            transport_override=transport_override,
                            commit=False,
                        )
                        delivery.execution_mode = wa_msg.execution_mode
                        delivery.provider_message_id = wa_msg.external_message_id or wa_msg.id
                        if wa_msg.status in {"SENT", "DELIVERED", "READ"}:
                            delivery.status = NotificationDeliveryStatus.DELIVERED.value
                            delivery.delivered_at = utcnow()
                        elif wa_msg.status == "PENDING_APPROVAL":
                            delivery.status = NotificationDeliveryStatus.PENDING.value
                            delivery.last_error = "Queued pending human approval in WhatsApp Hub."
                        else:
                            delivery.status = NotificationDeliveryStatus.FAILED.value
                            delivery.last_error = wa_msg.error_message or f"WhatsApp status={wa_msg.status}"
                    except AppError as exc:
                        delivery.status = NotificationDeliveryStatus.FAILED.value
                        delivery.last_error = str(getattr(exc, "detail", exc))[:300]

            db.add(delivery)
            deliveries.append(delivery)

        await db.flush()

        actor_id = (
            ctx.user_id
            if ctx.user_id not in {"webhook-system", "whatsapp-webhook", "voice-system"}
            else None
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=actor_id,
                action="notifications.emitted",
                resource_type="notification",
                resource_id=notif.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=exec_mode,
                metadata={
                    "category": category_upper,
                    "severity": payload.severity.value,
                    "source_module": notif.source_module,
                    "channels": [d.channel for d in deliveries],
                    "statuses": {d.channel: d.status for d in deliveries},
                },
            )
            if commit:
                await db.commit()

        return _notif_to_resp(notif, deliveries)

    @staticmethod
    async def list_notifications(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        unread_only: bool = False,
        limit: int = 50,
    ) -> NotificationListResponse:
        stmt = (
            select(Notification)
            .where(
                Notification.organization_id == ctx.organization_id,
                Notification.recipient_user_id == ctx.user_id,
            )
            .order_by(Notification.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        rows = list((await db.scalars(stmt)).all())

        unread_count = int(
            (
                await db.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.organization_id == ctx.organization_id,
                        Notification.recipient_user_id == ctx.user_id,
                        Notification.is_read.is_(False),
                    )
                )
            )
            or 0
        )
        total = int(
            (
                await db.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.organization_id == ctx.organization_id,
                        Notification.recipient_user_id == ctx.user_id,
                    )
                )
            )
            or 0
        )

        notif_ids = [r.id for r in rows]
        deliveries_by_notif: dict[str, list[NotificationDelivery]] = {nid: [] for nid in notif_ids}
        if notif_ids:
            d_rows = list(
                (
                    await db.scalars(
                        select(NotificationDelivery).where(
                            NotificationDelivery.organization_id == ctx.organization_id,
                            NotificationDelivery.notification_id.in_(notif_ids),
                        )
                    )
                ).all()
            )
            for d in d_rows:
                deliveries_by_notif.setdefault(d.notification_id, []).append(d)

        return NotificationListResponse(
            items=[_notif_to_resp(r, deliveries_by_notif.get(r.id, [])) for r in rows],
            unread_count=unread_count,
            total=total,
        )

    @staticmethod
    async def mark_read(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        notification_id: str,
        execution_mode: str = "SIMULATION",
    ) -> NotificationResponse:
        row = await db.scalar(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.organization_id == ctx.organization_id,
                Notification.recipient_user_id == ctx.user_id,
            )
        )
        if row is None:
            raise NotFoundError("Notification not found.")
        if not row.is_read:
            row.is_read = True
            row.read_at = utcnow()
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=row.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="notifications.marked_read",
                    resource_type="notification",
                    resource_id=row.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=ctx.request_id,
                    execution_mode=execution_mode,
                    metadata={"category": row.category},
                )
                await db.commit()
        deliveries = list(
            (
                await db.scalars(
                    select(NotificationDelivery).where(
                        NotificationDelivery.organization_id == ctx.organization_id,
                        NotificationDelivery.notification_id == row.id,
                    )
                )
            ).all()
        )
        return _notif_to_resp(row, deliveries)

    @staticmethod
    async def mark_all_read(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        execution_mode: str = "SIMULATION",
    ) -> int:
        now = utcnow()
        result = await db.execute(
            update(Notification)
            .where(
                Notification.organization_id == ctx.organization_id,
                Notification.recipient_user_id == ctx.user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=now)
        )
        updated_count = int(getattr(result, "rowcount", 0) or 0)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="notifications.marked_all_read",
                resource_type="notification",
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"updated_count": updated_count},
            )
            await db.commit()
        return updated_count

    @staticmethod
    async def list_deliveries(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        status_filter: str | None = None,
        limit: int = 50,
    ) -> list[NotificationDeliveryResponse]:
        stmt = (
            select(NotificationDelivery)
            .join(Notification, Notification.id == NotificationDelivery.notification_id)
            .where(
                NotificationDelivery.organization_id == ctx.organization_id,
                Notification.organization_id == ctx.organization_id,
            )
            .order_by(NotificationDelivery.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        # Non-managers see only deliveries belonging to their own notifications
        if ctx.role not in {RoleName.SUPER_ADMIN, RoleName.TENANT_ADMIN, RoleName.OPS_MANAGER, RoleName.AUDITOR}:
            stmt = stmt.where(Notification.recipient_user_id == ctx.user_id)
        if status_filter:
            stmt = stmt.where(NotificationDelivery.status == status_filter.strip().upper())
        rows = list((await db.scalars(stmt)).all())
        return [_delivery_to_resp(r) for r in rows]

    @staticmethod
    async def retry_delivery(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        delivery_id: str,
        settings: Settings,
        email_override: str | None = None,
        email_adapter: EmailNotificationAdapter | None = None,
    ) -> NotificationDeliveryResponse:
        row = await db.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.id == delivery_id,
                NotificationDelivery.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Notification delivery not found.")
        if row.status != NotificationDeliveryStatus.FAILED.value:
            raise ConflictError(f"Only FAILED deliveries can be retried (current={row.status}).")
        if row.attempt_count >= row.max_attempts:
            raise ConflictError(
                f"Maximum retry attempts ({row.max_attempts}) already reached for this delivery."
            )

        notif = await db.scalar(
            select(Notification).where(
                Notification.id == row.notification_id,
                Notification.organization_id == ctx.organization_id,
            )
        )
        if notif is None:
            raise NotFoundError("Parent notification not found.")

        row.attempt_count += 1
        row.updated_at = utcnow()
        if row.channel == NotificationChannel.EMAIL.value:
            adapter = email_adapter or SimulationEmailAdapter()
            target = (email_override or "recovered@example.com").strip()
            res = await adapter.send_email(
                to_email=target,
                subject=notif.title,
                body=notif.body,
                execution_mode=settings.default_execution_mode,
            )
            if res.delivered:
                row.status = NotificationDeliveryStatus.DELIVERED.value
                row.provider_message_id = res.provider_message_id
                row.last_error = None
                row.delivered_at = utcnow()
            else:
                row.status = NotificationDeliveryStatus.FAILED.value
                row.last_error = res.error_message
        elif row.channel == NotificationChannel.IN_APP.value:
            row.status = NotificationDeliveryStatus.DELIVERED.value
            row.last_error = None
            row.delivered_at = utcnow()
        else:
            row.status = NotificationDeliveryStatus.FAILED.value
            row.last_error = (
                f"Retry for channel '{row.channel}' requires valid channel destination configuration."
            )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=notif.workspace_id,
                actor_user_id=ctx.user_id,
                action="notifications.delivery.retried",
                resource_type="notification_delivery",
                resource_id=row.id,
                outcome=(
                    AuditOutcome.SUCCESS
                    if row.status == NotificationDeliveryStatus.DELIVERED.value
                    else AuditOutcome.FAILURE
                ),
                request_id=ctx.request_id,
                execution_mode=row.execution_mode,
                metadata={
                    "channel": row.channel,
                    "attempt_count": row.attempt_count,
                    "status": row.status,
                },
            )
            await db.commit()

        return _delivery_to_resp(row)
