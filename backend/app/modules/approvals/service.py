"""Business logic for Module 16 (Unified Human Approval Center)."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.core.logging import redact_pii_text, redact_sensitive_data
from app.core.rbac import AuthContext, RoleName
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.approvals.models import (
    ApprovalExecutionStatus,
    ApprovalRiskLevel,
    ApprovalSourceModule,
    UnifiedApprovalEvent,
    UnifiedApprovalRequest,
    UnifiedApprovalStatus,
)
from app.modules.approvals.schemas import (
    UnifiedApprovalCancelRequest,
    UnifiedApprovalConsumeRequest,
    UnifiedApprovalCreateRequest,
    UnifiedApprovalDecisionRequest,
    UnifiedApprovalEscalateRequest,
    UnifiedApprovalEventResponse,
    UnifiedApprovalQueueResponse,
    UnifiedApprovalResponse,
)
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import OrganizationMembership
from app.modules.notifications.models import NotificationChannel, NotificationSeverity
from app.modules.notifications.schemas import NotificationDispatchRequest
from app.modules.notifications.service import NotificationService

_MAX_CALLBACK_RETRIES = 3


def compute_approval_payload_sha256(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash binding an approval strictly to its payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(canonical).hexdigest()


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _event_to_resp(row: UnifiedApprovalEvent) -> UnifiedApprovalEventResponse:
    return UnifiedApprovalEventResponse(
        id=row.id,
        approval_id=row.approval_id,
        event_type=row.event_type,
        actor_user_id=row.actor_user_id,
        note=row.note,
        metadata_json=dict(row.metadata_json or {}),
        created_at=row.created_at,
    )


def _req_to_resp(
    row: UnifiedApprovalRequest, events: list[UnifiedApprovalEvent] | None = None
) -> UnifiedApprovalResponse:
    now = utcnow()
    is_exp = _ensure_utc(row.expires_at) <= now and row.status == UnifiedApprovalStatus.PENDING.value
    return UnifiedApprovalResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        source_module=row.source_module,
        source_entity_type=row.source_entity_type,
        source_entity_id=row.source_entity_id,
        action_type=row.action_type,
        title=row.title,
        description=row.description,
        risk_level=row.risk_level,
        payload_sha256=row.payload_sha256,
        payload_preview_json=dict(row.payload_preview_json or {}),
        status=row.status,
        requested_by=row.requested_by,
        assigned_approver_id=row.assigned_approver_id,
        prevent_self_approval=row.prevent_self_approval,
        decided_by=row.decided_by,
        decision_reason=row.decision_reason,
        decided_at=row.decided_at,
        expires_at=row.expires_at,
        is_expired=is_exp,
        escalated_at=row.escalated_at,
        escalated_to_user_id=row.escalated_to_user_id,
        escalation_count=row.escalation_count,
        consumed_at=row.consumed_at,
        execution_status=row.execution_status,
        execution_error=row.execution_error,
        retry_count=row.retry_count,
        idempotency_key=row.idempotency_key,
        created_at=row.created_at,
        updated_at=row.updated_at,
        events=[_event_to_resp(e) for e in (events or [])],
    )


class UnifiedApprovalService:
    """Centralized human approval lifecycle, escalation, replay defense & cross-module dispatch."""

    @staticmethod
    async def _load_events(
        db: AsyncSession, *, organization_id: str, approval_id: str
    ) -> list[UnifiedApprovalEvent]:
        return list(
            (
                await db.scalars(
                    select(UnifiedApprovalEvent)
                    .where(
                        UnifiedApprovalEvent.organization_id == organization_id,
                        UnifiedApprovalEvent.approval_id == approval_id,
                    )
                    .order_by(UnifiedApprovalEvent.created_at.asc())
                )
            ).all()
        )

    @staticmethod
    async def _validate_user_in_org(
        db: AsyncSession, *, organization_id: str, user_id: str | None
    ) -> str | None:
        if not user_id:
            return None
        member = await db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.user_id == user_id,
            )
        )
        if member is None:
            raise NotFoundError("Assigned or escalated user not found in this organization.")
        return user_id

    @classmethod
    async def register_request(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: UnifiedApprovalCreateRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        payload_sha256_override: str | None = None,
        expires_at_override: datetime | None = None,
        commit: bool = True,
        emit_notification: bool = True,
    ) -> UnifiedApprovalResponse:
        """Create or idempotently return a unified approval request."""
        idemp_key = (
            payload.idempotency_key.strip()
            if payload.idempotency_key and payload.idempotency_key.strip()
            else f"{payload.source_module.value}:{payload.source_entity_type}:{payload.source_entity_id}"
        )
        computed_sha = payload_sha256_override or compute_approval_payload_sha256(payload.payload)

        existing = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
                UnifiedApprovalRequest.idempotency_key == idemp_key,
            )
        )
        if existing is not None:
            if existing.payload_sha256 != computed_sha:
                raise ConflictError(
                    "Duplicate approval idempotency_key with a different payload digest."
                )
            events = await cls._load_events(
                db, organization_id=ctx.organization_id, approval_id=existing.id
            )
            return _req_to_resp(existing, events)

        assigned = await cls._validate_user_in_org(
            db, organization_id=ctx.organization_id, user_id=payload.assigned_approver_id
        )
        ttl_mins = payload.ttl_minutes or settings.approval_default_ttl_minutes
        expires_at = expires_at_override or (utcnow() + timedelta(minutes=ttl_mins))

        safe_title, _ = redact_pii_text(payload.title.strip())
        safe_desc, _ = redact_pii_text(payload.description.strip())
        redacted_preview = redact_sensitive_data(dict(payload.payload or {}))
        if not isinstance(redacted_preview, dict):
            redacted_preview = {}

        requester_id = (
            ctx.user_id
            if ctx.user_id not in {"webhook-system", "whatsapp-webhook", "voice-system"}
            else None
        )
        row = UnifiedApprovalRequest(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            source_module=payload.source_module.value,
            source_entity_type=payload.source_entity_type.strip(),
            source_entity_id=payload.source_entity_id.strip(),
            action_type=payload.action_type.strip(),
            title=safe_title,
            description=safe_desc,
            risk_level=payload.risk_level.value,
            payload_sha256=computed_sha,
            payload_preview_json=redacted_preview,
            status=UnifiedApprovalStatus.PENDING.value,
            requested_by=requester_id,
            assigned_approver_id=assigned,
            prevent_self_approval=payload.prevent_self_approval,
            expires_at=expires_at,
            idempotency_key=idemp_key,
        )
        db.add(row)
        await db.flush()

        ev = UnifiedApprovalEvent(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            approval_id=row.id,
            event_type="CREATED",
            actor_user_id=requester_id,
            note=f"Registered from {row.source_module} ({row.action_type})",
            metadata_json={"risk_level": row.risk_level, "source_entity_id": row.source_entity_id},
        )
        db.add(ev)
        await db.flush()

        if emit_notification:
            await NotificationService.emit_notification(
                db,
                ctx=ctx,
                payload=NotificationDispatchRequest(
                    recipient_user_id=assigned,
                    workspace_id=row.workspace_id,
                    category="APPROVAL_REQUIRED",
                    severity=(
                        NotificationSeverity.CRITICAL
                        if row.risk_level == ApprovalRiskLevel.CRITICAL.value
                        else NotificationSeverity.HIGH
                    ),
                    title=f"Approval required: {safe_title}",
                    body=f"[{row.source_module}] {row.action_type} — Risk: {row.risk_level}",
                    channels=[NotificationChannel.IN_APP],
                    source_module="approvals",
                    source_entity_type="unified_approval_request",
                    source_entity_id=row.id,
                ),
                settings=settings,
                vault_cipher=vault_cipher,
                commit=False,
            )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=requester_id,
                action="approvals.request.created",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "source_module": row.source_module,
                    "source_entity_id": row.source_entity_id,
                    "action_type": row.action_type,
                    "risk_level": row.risk_level,
                    "prevent_self_approval": row.prevent_self_approval,
                },
            )
            if commit:
                await db.commit()

        return _req_to_resp(row, [ev])

    @classmethod
    async def sync_external_decision(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        source_module: str,
        source_entity_id: str,
        new_status: UnifiedApprovalStatus,
        actor_user_id: str | None,
        reason: str = "",
    ) -> None:
        """Keep the unified queue synchronized when a legacy module-specific endpoint decides."""
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.organization_id == organization_id,
                UnifiedApprovalRequest.source_module == source_module,
                UnifiedApprovalRequest.source_entity_id == source_entity_id,
            )
        )
        if row is None or row.status == new_status.value:
            return
        row.status = new_status.value
        row.decided_by = actor_user_id
        row.decision_reason = reason or row.decision_reason
        row.decided_at = utcnow()
        if new_status == UnifiedApprovalStatus.APPROVED:
            row.execution_status = ApprovalExecutionStatus.EXECUTED.value
        row.updated_at = utcnow()
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=organization_id,
                approval_id=row.id,
                event_type=new_status.value,
                actor_user_id=actor_user_id,
                note=f"Synced from {source_module} endpoint: {reason}".strip(),
                metadata_json={"synced": True},
            )
        )
        await db.flush()

    @classmethod
    async def _execute_downstream_callback(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        row: UnifiedApprovalRequest,
        decision: str,
        reason: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None,
    ) -> tuple[bool, str | None]:
        """Dispatch approved/rejected decision back into the originating NEXORA module."""
        try:
            if row.source_module == ApprovalSourceModule.MCP_GATEWAY.value:
                from app.modules.mcp_gateway.models import (
                    ApprovalRequestStatus,
                    MCPApprovalRequest,
                )

                mcp_row = await db.scalar(
                    select(MCPApprovalRequest).where(
                        MCPApprovalRequest.id == row.source_entity_id,
                        MCPApprovalRequest.organization_id == ctx.organization_id,
                    )
                )
                if mcp_row is not None and mcp_row.status == ApprovalRequestStatus.PENDING.value:
                    mcp_row.status = (
                        ApprovalRequestStatus.APPROVED.value
                        if decision == "APPROVE"
                        else ApprovalRequestStatus.REJECTED.value
                    )
                    mcp_row.decided_by = ctx.user_id
                    mcp_row.decision_reason = reason
                    mcp_row.decided_at = utcnow()
                return True, None

            if row.source_module == ApprovalSourceModule.WORKFLOWS.value:
                from app.modules.workflows.models import AutomationWorkflowApproval

                wf_row = await db.scalar(
                    select(AutomationWorkflowApproval).where(
                        AutomationWorkflowApproval.id == row.source_entity_id,
                        AutomationWorkflowApproval.organization_id == ctx.organization_id,
                    )
                )
                if wf_row is not None and wf_row.status == "PENDING":
                    wf_row.status = "APPROVED" if decision == "APPROVE" else "REJECTED"
                    wf_row.decided_by = ctx.user_id
                    wf_row.decision_reason = reason
                    wf_row.decided_at = utcnow()
                return True, None

            if row.source_module == ApprovalSourceModule.WHATSAPP.value:
                from app.modules.whatsapp.models import (
                    WhatsAppMessage,
                    WhatsAppMessageStatus,
                )
                from app.modules.whatsapp.schemas import WhatsAppApprovalDecisionRequest
                from app.modules.whatsapp.service import WhatsAppService

                wa_msg = await db.scalar(
                    select(WhatsAppMessage).where(
                        WhatsAppMessage.id == row.source_entity_id,
                        WhatsAppMessage.organization_id == ctx.organization_id,
                    )
                )
                if wa_msg is None or wa_msg.status != WhatsAppMessageStatus.PENDING_APPROVAL.value:
                    return True, None
                if decision == "APPROVE":
                    if vault_cipher is None:
                        return False, "Vault cipher unavailable for WhatsApp dispatch."
                    res = await WhatsAppService.approve_message(
                        db,
                        ctx=ctx,
                        message_id=wa_msg.id,
                        settings=settings,
                        vault_cipher=vault_cipher,
                    )
                    if res.status == WhatsAppMessageStatus.FAILED.value:
                        return False, res.error_message or "WhatsApp dispatch failed."
                else:
                    await WhatsAppService.reject_message(
                        db,
                        ctx=ctx,
                        message_id=wa_msg.id,
                        payload=WhatsAppApprovalDecisionRequest(reason=reason),
                    )
                return True, None

            if row.source_module == ApprovalSourceModule.VOICE.value:
                if decision == "APPROVE":
                    from app.modules.voice.models import VoiceSession
                    from app.modules.voice.schemas import VoiceApproveCRMActivityRequest
                    from app.modules.voice.service import VoiceOpsService

                    vs = await db.scalar(
                        select(VoiceSession).where(
                            VoiceSession.id == row.source_entity_id,
                            VoiceSession.organization_id == ctx.organization_id,
                        )
                    )
                    if vs is not None and not vs.crm_activity_approved and vs.crm_contact_id:
                        await VoiceOpsService.approve_crm_activity(
                            db,
                            ctx=ctx,
                            session_id=vs.id,
                            payload=VoiceApproveCRMActivityRequest(),
                        )
                return True, None

            return True, None
        except (AppError, RuntimeError, ValueError) as exc:
            return False, str(getattr(exc, "detail", exc))[:300]

    @classmethod
    async def decide_request(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: UnifiedApprovalDecisionRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> UnifiedApprovalResponse:
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")

        # Replay / duplicate decision protection
        if row.status != UnifiedApprovalStatus.PENDING.value:
            db.add(
                UnifiedApprovalEvent(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    approval_id=row.id,
                    event_type="REPLAY_BLOCKED",
                    actor_user_id=ctx.user_id,
                    note=f"Blocked duplicate/replay decision while status={row.status}",
                    metadata_json={"attempted_decision": payload.decision},
                )
            )
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=row.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="approvals.decision.replay_blocked",
                    resource_type="unified_approval_request",
                    resource_id=row.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"current_status": row.status, "attempted": payload.decision},
                )
                await db.commit()
            raise ConflictError(f"Approval request is already '{row.status}' (replay blocked).")

        # Expiration check
        if _ensure_utc(row.expires_at) <= utcnow():
            row.status = UnifiedApprovalStatus.EXPIRED.value
            row.updated_at = utcnow()
            db.add(
                UnifiedApprovalEvent(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    approval_id=row.id,
                    event_type="EXPIRED",
                    actor_user_id=ctx.user_id,
                    note="Approval expired prior to decision.",
                    metadata_json={},
                )
            )
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=row.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="approvals.request.expired",
                    resource_type="unified_approval_request",
                    resource_id=row.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"source_module": row.source_module},
                )
                await db.commit()
            raise ConflictError("Approval request has expired.")

        # Self-approval prevention
        if (
            payload.decision == "APPROVE"
            and row.prevent_self_approval
            and row.requested_by
            and row.requested_by == ctx.user_id
        ):
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=row.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="approvals.self_approval.blocked",
                    resource_type="unified_approval_request",
                    resource_id=row.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"source_module": row.source_module},
                )
                await db.commit()
            raise ForbiddenError(
                "Self-approval is prohibited for this request; a different authorized approver must review it."
            )

        now = utcnow()
        reason_clean = payload.reason.strip()
        row.status = (
            UnifiedApprovalStatus.APPROVED.value
            if payload.decision == "APPROVE"
            else UnifiedApprovalStatus.REJECTED.value
        )
        row.decided_by = ctx.user_id
        row.decision_reason = reason_clean
        row.decided_at = now
        row.updated_at = now

        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type=row.status,
                actor_user_id=ctx.user_id,
                note=reason_clean or f"Marked {row.status}",
                metadata_json={"source_module": row.source_module},
            )
        )
        await db.flush()

        ok, cb_err = await cls._execute_downstream_callback(
            db,
            ctx=ctx,
            row=row,
            decision=payload.decision,
            reason=reason_clean,
            settings=settings,
            vault_cipher=vault_cipher,
        )
        row.execution_status = (
            ApprovalExecutionStatus.EXECUTED.value if ok else ApprovalExecutionStatus.FAILED.value
        )
        row.execution_error = cb_err
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type="EXECUTION_SUCCEEDED" if ok else "EXECUTION_FAILED",
                actor_user_id=ctx.user_id,
                note=cb_err or "Downstream module callback completed.",
                metadata_json={"source_module": row.source_module},
            )
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action=f"approvals.request.{payload.decision.lower()}d",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "source_module": row.source_module,
                    "source_entity_id": row.source_entity_id,
                    "execution_status": row.execution_status,
                },
            )
            await db.commit()

        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)

    @classmethod
    async def consume_approval(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: UnifiedApprovalConsumeRequest,
        settings: Settings,
    ) -> UnifiedApprovalResponse:
        """Single-use payload-bound consumption check (blocks tampering, expiry, and replay)."""
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")
        if row.status != UnifiedApprovalStatus.APPROVED.value or row.consumed_at is not None:
            raise ConflictError(
                f"Approval cannot be consumed (status={row.status}, already_consumed={row.consumed_at is not None})."
            )
        if _ensure_utc(row.expires_at) <= utcnow():
            row.status = UnifiedApprovalStatus.EXPIRED.value
            await db.commit()
            raise ConflictError("Approved token expired before consumption.")
        if row.payload_sha256 != payload.payload_sha256:
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=row.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="approvals.payload_tamper.blocked",
                    resource_type="unified_approval_request",
                    resource_id=row.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"source_module": row.source_module},
                )
                await db.commit()
            raise ForbiddenError("Approval payload digest mismatch (tampered arguments blocked).")

        row.status = UnifiedApprovalStatus.CONSUMED.value
        row.consumed_at = utcnow()
        row.updated_at = utcnow()
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type="CONSUMED",
                actor_user_id=ctx.user_id,
                note="Single-use approval consumed with verified payload digest.",
                metadata_json={},
            )
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="approvals.request.consumed",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"source_module": row.source_module},
            )
            await db.commit()

        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)

    @classmethod
    async def cancel_request(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: UnifiedApprovalCancelRequest,
        settings: Settings,
    ) -> UnifiedApprovalResponse:
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")
        if row.status != UnifiedApprovalStatus.PENDING.value:
            raise ConflictError(f"Only PENDING approvals can be cancelled (status={row.status}).")
        is_requester = row.requested_by == ctx.user_id
        is_manager = ctx.role in {RoleName.SUPER_ADMIN, RoleName.TENANT_ADMIN, RoleName.OPS_MANAGER}
        if not (is_requester or is_manager):
            raise ForbiddenError("Only the requester or an administrator may cancel this approval.")

        row.status = UnifiedApprovalStatus.CANCELLED.value
        row.decision_reason = payload.reason.strip()
        row.decided_by = ctx.user_id
        row.decided_at = utcnow()
        row.updated_at = utcnow()
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type="CANCELLED",
                actor_user_id=ctx.user_id,
                note=row.decision_reason or "Cancelled",
                metadata_json={},
            )
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="approvals.request.cancelled",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"source_module": row.source_module},
            )
            await db.commit()
        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)

    @classmethod
    async def escalate_request(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: UnifiedApprovalEscalateRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> UnifiedApprovalResponse:
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")
        if row.status != UnifiedApprovalStatus.PENDING.value:
            raise ConflictError(f"Only PENDING approvals can be escalated (status={row.status}).")

        target_uid = await cls._validate_user_in_org(
            db, organization_id=ctx.organization_id, user_id=payload.escalate_to_user_id
        )
        if not target_uid:
            admin_mem = await db.scalar(
                select(OrganizationMembership)
                .where(
                    OrganizationMembership.organization_id == ctx.organization_id,
                    OrganizationMembership.role.in_(
                        [RoleName.TENANT_ADMIN.value, RoleName.SUPER_ADMIN.value]
                    ),
                )
                .limit(1)
            )
            target_uid = admin_mem.user_id if admin_mem else ctx.user_id

        row.escalated_at = utcnow()
        row.escalated_to_user_id = target_uid
        row.assigned_approver_id = target_uid
        row.escalation_count += 1
        row.updated_at = utcnow()
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type="ESCALATED",
                actor_user_id=ctx.user_id,
                note=payload.reason.strip(),
                metadata_json={"escalated_to_user_id": target_uid, "count": row.escalation_count},
            )
        )

        await NotificationService.emit_notification(
            db,
            ctx=ctx,
            payload=NotificationDispatchRequest(
                recipient_user_id=target_uid,
                workspace_id=row.workspace_id,
                category="APPROVAL_ESCALATED",
                severity=NotificationSeverity.CRITICAL,
                title=f"Escalated approval: {row.title}",
                body=payload.reason.strip(),
                channels=[NotificationChannel.IN_APP],
                source_module="approvals",
                source_entity_type="unified_approval_request",
                source_entity_id=row.id,
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            commit=False,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="approvals.request.escalated",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"escalated_to_user_id": target_uid, "count": row.escalation_count},
            )
            await db.commit()

        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)

    @classmethod
    async def retry_execution(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> UnifiedApprovalResponse:
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")
        if row.execution_status != ApprovalExecutionStatus.FAILED.value:
            raise ConflictError("Only approvals with FAILED execution_status can be retried.")
        if row.retry_count >= _MAX_CALLBACK_RETRIES:
            raise ConflictError(f"Maximum retry count ({_MAX_CALLBACK_RETRIES}) reached.")

        row.retry_count += 1
        ok, err = await cls._execute_downstream_callback(
            db,
            ctx=ctx,
            row=row,
            decision="APPROVE" if row.status == UnifiedApprovalStatus.APPROVED.value else "REJECT",
            reason=row.decision_reason or "Retry execution",
            settings=settings,
            vault_cipher=vault_cipher,
        )
        row.execution_status = (
            ApprovalExecutionStatus.EXECUTED.value if ok else ApprovalExecutionStatus.FAILED.value
        )
        row.execution_error = err
        row.updated_at = utcnow()
        db.add(
            UnifiedApprovalEvent(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                approval_id=row.id,
                event_type="EXECUTION_RETRIED",
                actor_user_id=ctx.user_id,
                note=err or "Retry succeeded.",
                metadata_json={"retry_count": row.retry_count, "succeeded": ok},
            )
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="approvals.execution.retried",
                resource_type="unified_approval_request",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"retry_count": row.retry_count, "execution_status": row.execution_status},
            )
            await db.commit()
        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)

    @classmethod
    async def sweep_expired(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
    ) -> int:
        """Transition all overdue PENDING approvals in the org to EXPIRED."""
        now = utcnow()
        pending = list(
            (
                await db.scalars(
                    select(UnifiedApprovalRequest).where(
                        UnifiedApprovalRequest.organization_id == ctx.organization_id,
                        UnifiedApprovalRequest.status == UnifiedApprovalStatus.PENDING.value,
                    )
                )
            ).all()
        )
        expired_count = 0
        for row in pending:
            if _ensure_utc(row.expires_at) <= now:
                row.status = UnifiedApprovalStatus.EXPIRED.value
                row.updated_at = now
                db.add(
                    UnifiedApprovalEvent(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        approval_id=row.id,
                        event_type="EXPIRED",
                        actor_user_id=ctx.user_id,
                        note="Marked expired by SLA sweep.",
                        metadata_json={},
                    )
                )
                expired_count += 1
        if expired_count:
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user_id,
                    action="approvals.sweep.expired",
                    resource_type="unified_approval_request",
                    outcome=AuditOutcome.SUCCESS,
                    request_id=ctx.request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"expired_count": expired_count},
                )
                await db.commit()
        return expired_count

    @classmethod
    async def list_queue(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        status_filter: str | None = None,
        source_module: str | None = None,
        limit: int = 50,
    ) -> UnifiedApprovalQueueResponse:
        stmt = (
            select(UnifiedApprovalRequest)
            .where(UnifiedApprovalRequest.organization_id == ctx.organization_id)
            .order_by(UnifiedApprovalRequest.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        if status_filter and status_filter.upper() != "ALL":
            stmt = stmt.where(UnifiedApprovalRequest.status == status_filter.strip().upper())
        if source_module:
            stmt = stmt.where(UnifiedApprovalRequest.source_module == source_module.strip().lower())
        rows = list((await db.scalars(stmt)).all())

        count_rows = (
            await db.execute(
                select(UnifiedApprovalRequest.status, func.count(UnifiedApprovalRequest.id))
                .where(UnifiedApprovalRequest.organization_id == ctx.organization_id)
                .group_by(UnifiedApprovalRequest.status)
            )
        ).all()
        counts = {str(st): int(cnt) for st, cnt in count_rows}
        total = sum(counts.values())

        return UnifiedApprovalQueueResponse(
            items=[_req_to_resp(r, []) for r in rows],
            counts_by_status=counts,
            total=total,
        )

    @classmethod
    async def get_detail(
        cls, db: AsyncSession, *, ctx: AuthContext, approval_id: str
    ) -> UnifiedApprovalResponse:
        row = await db.scalar(
            select(UnifiedApprovalRequest).where(
                UnifiedApprovalRequest.id == approval_id,
                UnifiedApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Approval request not found.")
        events = await cls._load_events(
            db, organization_id=ctx.organization_id, approval_id=row.id
        )
        return _req_to_resp(row, events)
