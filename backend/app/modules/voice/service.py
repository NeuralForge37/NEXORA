"""Business logic for Module 12 (Voice AI & Telephony Operations)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.logging import (
    hash_pii_identifier,
    mask_phone_number,
    normalize_phone_digits,
    redact_pii_text,
)
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.models import AIAgent
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.crm.models import ActivityType, CRMActivity, CRMContact, CRMEntityType
from app.modules.notifications.models import NotificationChannel, NotificationSeverity
from app.modules.notifications.schemas import NotificationDispatchRequest
from app.modules.notifications.service import NotificationService
from app.modules.voice.adapters import (
    SimulationSTTAdapter,
    SimulationTelephonyAdapter,
    SimulationTTSAdapter,
    STTProvider,
    TTSProvider,
    extract_voice_intent,
    summarize_voice_transcript,
    validate_audio_upload,
)
from app.modules.voice.models import (
    VoiceSession,
    VoiceSessionStatus,
    VoiceSpeaker,
    VoiceTranscriptSegment,
)
from app.modules.voice.schemas import (
    VoiceApproveCRMActivityRequest,
    VoiceConsentUpdateRequest,
    VoiceHandoffRequest,
    VoiceSessionCreateRequest,
    VoiceSessionResponse,
    VoiceTranscriptSegmentResponse,
    VoiceTurnRequest,
)


def _seg_to_resp(row: VoiceTranscriptSegment) -> VoiceTranscriptSegmentResponse:
    return VoiceTranscriptSegmentResponse(
        id=row.id,
        session_id=row.session_id,
        sequence_number=row.sequence_number,
        speaker=row.speaker,
        raw_text_redacted=row.raw_text_redacted,
        audio_filename=row.audio_filename,
        audio_content_type=row.audio_content_type,
        audio_bytes_size=row.audio_bytes_size,
        confidence_score=row.confidence_score,
        stt_provider=row.stt_provider,
        created_at=row.created_at,
    )


def _session_to_resp(
    row: VoiceSession, segments: list[VoiceTranscriptSegment] | None = None
) -> VoiceSessionResponse:
    return VoiceSessionResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        session_ref=row.session_ref,
        direction=row.direction,
        channel_mode=row.channel_mode,
        provider_name=row.provider_name,
        caller_masked=row.caller_masked,
        crm_contact_id=row.crm_contact_id,
        agent_id=row.agent_id,
        status=row.status,
        consent_recorded=row.consent_recorded,
        consent_timestamp=row.consent_timestamp,
        pii_redacted=row.pii_redacted,
        detected_intent=row.detected_intent,
        summary_text=row.summary_text,
        ai_response_draft=row.ai_response_draft,
        crm_activity_id=row.crm_activity_id,
        crm_activity_approved=row.crm_activity_approved,
        handoff_reason=row.handoff_reason,
        handoff_assigned_user_id=row.handoff_assigned_user_id,
        error_message=row.error_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
        segments=[_seg_to_resp(s) for s in (segments or [])],
    )


class VoiceOpsService:
    """Consent-enforced, PII-redacted Voice AI & Telephony Operations service."""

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
        for c in contacts:
            if c.phone and normalize_phone_digits(c.phone) == normalized_phone:
                return c
        return None

    @staticmethod
    async def _load_segments(
        db: AsyncSession, *, organization_id: str, session_id: str
    ) -> list[VoiceTranscriptSegment]:
        return list(
            (
                await db.scalars(
                    select(VoiceTranscriptSegment)
                    .where(
                        VoiceTranscriptSegment.organization_id == organization_id,
                        VoiceTranscriptSegment.session_id == session_id,
                    )
                    .order_by(VoiceTranscriptSegment.sequence_number.asc())
                )
            ).all()
        )

    @classmethod
    async def create_session(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: VoiceSessionCreateRequest,
        settings: Settings,
    ) -> VoiceSessionResponse:
        if payload.channel_mode != "SIMULATION" and not settings.voice_external_telephony_enabled:
            raise ForbiddenError(
                "External telephony / live calls are disabled (VOICE_EXTERNAL_TELEPHONY_ENABLED=false). "
                "Use SIMULATION mode for local voice operations."
            )

        if payload.agent_id:
            agent = await db.scalar(
                select(AIAgent).where(
                    AIAgent.id == payload.agent_id,
                    AIAgent.organization_id == ctx.organization_id,
                )
            )
            if agent is None:
                raise NotFoundError("AI agent not found in this organization.")

        caller_hash: str | None = None
        caller_masked = "LOCAL_CALLER"
        crm_contact_id: str | None = None
        if payload.caller_phone and payload.caller_phone.strip():
            norm = normalize_phone_digits(payload.caller_phone)
            if norm:
                caller_hash = hash_pii_identifier(norm)
                caller_masked = mask_phone_number(norm)
                matched = await cls._lookup_crm_contact_by_phone(
                    db, organization_id=ctx.organization_id, normalized_phone=norm
                )
                if matched is not None:
                    crm_contact_id = matched.id

        telephony = SimulationTelephonyAdapter()
        now = utcnow()
        row = VoiceSession(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            session_ref=f"CALL-{new_uuid().replace('-', '')[:10].upper()}",
            direction=payload.direction.value,
            channel_mode=payload.channel_mode,
            provider_name=telephony.provider_name,
            caller_hash=caller_hash,
            caller_masked=caller_masked,
            crm_contact_id=crm_contact_id,
            agent_id=payload.agent_id,
            status=VoiceSessionStatus.INITIATED.value,
            consent_recorded=payload.consent_recorded,
            consent_timestamp=now if payload.consent_recorded else None,
            pii_redacted=False,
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
                action="voice.session.created",
                resource_type="voice_session",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.channel_mode,
                metadata={
                    "session_ref": row.session_ref,
                    "direction": row.direction,
                    "caller_masked": caller_masked,
                    "consent_recorded": row.consent_recorded,
                    "crm_contact_matched": bool(crm_contact_id),
                },
            )
            await db.commit()
        return _session_to_resp(row, [])

    @classmethod
    async def update_consent(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
        payload: VoiceConsentUpdateRequest,
    ) -> VoiceSessionResponse:
        row = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Voice session not found.")
        row.consent_recorded = payload.consent_recorded
        row.consent_timestamp = utcnow() if payload.consent_recorded else None
        row.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="voice.session.consent_updated",
                resource_type="voice_session",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.channel_mode,
                metadata={"consent_recorded": row.consent_recorded},
            )
            await db.commit()
        segs = await cls._load_segments(db, organization_id=ctx.organization_id, session_id=row.id)
        return _session_to_resp(row, segs)

    @classmethod
    async def _process_transcript_text(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session: VoiceSession,
        speaker: VoiceSpeaker,
        raw_text: str,
        audio_filename: str | None,
        audio_content_type: str | None,
        audio_bytes_size: int,
        confidence_score: float,
        stt_provider: str,
        settings: Settings,
        tts_provider: TTSProvider | None = None,
    ) -> VoiceSessionResponse:
        if not session.consent_recorded:
            raise ForbiddenError(
                "Recording and AI transcription consent has not been recorded for this voice session."
            )
        if session.status == VoiceSessionStatus.COMPLETED.value:
            raise ConflictError("Voice session is already COMPLETED.")

        redacted_text, had_pii = redact_pii_text(raw_text)
        max_seq = int(
            (
                await db.scalar(
                    select(func.coalesce(func.max(VoiceTranscriptSegment.sequence_number), 0)).where(
                        VoiceTranscriptSegment.session_id == session.id,
                        VoiceTranscriptSegment.organization_id == ctx.organization_id,
                    )
                )
            )
            or 0
        )
        seg = VoiceTranscriptSegment(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            session_id=session.id,
            sequence_number=max_seq + 1,
            speaker=speaker.value,
            raw_text_redacted=redacted_text,
            audio_filename=audio_filename,
            audio_content_type=audio_content_type,
            audio_bytes_size=audio_bytes_size,
            confidence_score=confidence_score,
            stt_provider=stt_provider,
        )
        db.add(seg)
        await db.flush()

        all_segs = await cls._load_segments(
            db, organization_id=ctx.organization_id, session_id=session.id
        )
        caller_texts = [s.raw_text_redacted for s in all_segs]
        intent = extract_voice_intent(" ".join(caller_texts))
        summary = summarize_voice_transcript(caller_texts, intent)

        # Prepare AI response draft (Agent Engine if configured, else deterministic draft)
        ai_draft = ""
        if session.agent_id:
            ag_res = await AgentService.run_agent(
                db,
                ctx=ctx,
                agent_id=session.agent_id,
                payload=AgentRunRequest(
                    input_text=(
                        f"Voice call transcript (intent={intent}, PII redacted): {redacted_text}"
                    ),
                    workspace_id=session.workspace_id,
                ),
                settings=settings,
            )
            ai_draft, _ = redact_pii_text((ag_res.output_text or "")[:1500])
        else:
            ai_draft = (
                f"[SIMULATION DRAFT — {intent}] Thank you for calling. "
                f"We have logged your request regarding {intent.lower().replace('_', ' ')} "
                "and prepared next steps for review."
            )

        tts = tts_provider or SimulationTTSAdapter()
        await tts.synthesize_preview(text=ai_draft, execution_mode=session.channel_mode)

        session.pii_redacted = session.pii_redacted or had_pii
        session.detected_intent = intent
        session.summary_text = summary
        session.ai_response_draft = ai_draft
        if session.status in {
            VoiceSessionStatus.INITIATED.value,
            VoiceSessionStatus.IN_PROGRESS.value,
        }:
            session.status = VoiceSessionStatus.TRANSCRIBED.value
        session.updated_at = utcnow()
        if session.crm_contact_id and not session.crm_activity_approved:
            from app.modules.approvals.models import (
                ApprovalRiskLevel,
                ApprovalSourceModule,
            )
            from app.modules.approvals.schemas import UnifiedApprovalCreateRequest
            from app.modules.approvals.service import UnifiedApprovalService

            await UnifiedApprovalService.register_request(
                db,
                ctx=ctx,
                payload=UnifiedApprovalCreateRequest(
                    workspace_id=session.workspace_id,
                    source_module=ApprovalSourceModule.VOICE,
                    source_entity_type="voice_session",
                    source_entity_id=session.id,
                    action_type="voice_crm_activity_log",
                    title=f"Voice CRM call activity approval ({session.session_ref})",
                    description=summary[:400],
                    risk_level=ApprovalRiskLevel.MEDIUM,
                    payload={
                        "session_id": session.id,
                        "crm_contact_id": session.crm_contact_id,
                        "detected_intent": intent,
                    },
                    prevent_self_approval=False,
                    idempotency_key=f"voice_crm:{session.id}",
                ),
                settings=settings,
                commit=False,
                emit_notification=False,
            )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=session.workspace_id,
                actor_user_id=ctx.user_id,
                action="voice.session.transcribed",
                resource_type="voice_session",
                resource_id=session.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=session.channel_mode,
                metadata={
                    "segment_sequence": seg.sequence_number,
                    "stt_provider": stt_provider,
                    "pii_redacted": session.pii_redacted,
                    "detected_intent": intent,
                },
            )
            await db.commit()

        return _session_to_resp(session, all_segs)

    @classmethod
    async def ingest_audio_file(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
        filename: str,
        content_type: str | None,
        audio_bytes: bytes,
        transcript_hint: str | None,
        settings: Settings,
        stt_provider: STTProvider | None = None,
    ) -> VoiceSessionResponse:
        session = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if session is None:
            raise NotFoundError("Voice session not found.")
        if not session.consent_recorded:
            raise ForbiddenError(
                "Recording and AI transcription consent is required before uploading audio."
            )

        ext, ctype = validate_audio_upload(
            filename=filename,
            content_type=content_type,
            data=audio_bytes,
            max_bytes=settings.voice_max_audio_bytes,
        )
        stt = stt_provider or SimulationSTTAdapter()
        stt_res = await stt.transcribe(
            audio_bytes=audio_bytes,
            filename=filename,
            ext=ext,
            transcript_hint=transcript_hint,
        )
        return await cls._process_transcript_text(
            db,
            ctx=ctx,
            session=session,
            speaker=VoiceSpeaker.CALLER,
            raw_text=stt_res.text,
            audio_filename=filename[:200],
            audio_content_type=ctype,
            audio_bytes_size=len(audio_bytes),
            confidence_score=stt_res.confidence,
            stt_provider=stt_res.provider_name,
            settings=settings,
        )

    @classmethod
    async def submit_turn(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
        payload: VoiceTurnRequest,
        settings: Settings,
    ) -> VoiceSessionResponse:
        session = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if session is None:
            raise NotFoundError("Voice session not found.")
        return await cls._process_transcript_text(
            db,
            ctx=ctx,
            session=session,
            speaker=payload.speaker,
            raw_text=payload.transcript_text,
            audio_filename=None,
            audio_content_type=None,
            audio_bytes_size=0,
            confidence_score=0.98,
            stt_provider="simulation_text_turn",
            settings=settings,
        )

    @classmethod
    async def approve_crm_activity(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
        payload: VoiceApproveCRMActivityRequest,
    ) -> VoiceSessionResponse:
        session = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if session is None:
            raise NotFoundError("Voice session not found.")
        if session.crm_activity_approved and session.crm_activity_id:
            raise ConflictError("CRM activity has already been approved and logged for this session.")
        if not session.summary_text:
            raise ValidationDomainError("Voice session has no transcript summary yet.")

        target_contact_id = payload.crm_contact_id or session.crm_contact_id
        if not target_contact_id:
            raise ValidationDomainError(
                "No CRM contact matched automatically; specify crm_contact_id explicitly."
            )
        contact = await db.scalar(
            select(CRMContact).where(
                CRMContact.id == target_contact_id,
                CRMContact.organization_id == ctx.organization_id,
            )
        )
        if contact is None:
            raise NotFoundError("CRM contact not found in this organization.")

        subject = (
            payload.subject_override.strip()
            if payload.subject_override and payload.subject_override.strip()
            else f"Voice Call ({session.session_ref}) — {session.detected_intent or 'CALL'}"
        )
        activity = CRMActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=session.workspace_id,
            entity_type=CRMEntityType.CONTACT.value,
            entity_id=contact.id,
            activity_type=ActivityType.CALL.value,
            subject=subject[:180],
            body=session.summary_text[:3500],
            actor_user_id=ctx.user_id,
        )
        db.add(activity)
        await db.flush()

        session.crm_contact_id = contact.id
        session.crm_activity_id = activity.id
        session.crm_activity_approved = True
        session.updated_at = utcnow()
        from app.modules.approvals.models import (
            ApprovalSourceModule,
            UnifiedApprovalStatus,
        )
        from app.modules.approvals.service import UnifiedApprovalService

        await UnifiedApprovalService.sync_external_decision(
            db,
            organization_id=ctx.organization_id,
            source_module=ApprovalSourceModule.VOICE.value,
            source_entity_id=session.id,
            new_status=UnifiedApprovalStatus.APPROVED,
            actor_user_id=ctx.user_id,
            reason="Voice CRM activity approved",
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=session.workspace_id,
                actor_user_id=ctx.user_id,
                action="voice.session.crm_activity_approved",
                resource_type="voice_session",
                resource_id=session.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=session.channel_mode,
                metadata={
                    "crm_contact_id": contact.id,
                    "crm_activity_id": activity.id,
                    "detected_intent": session.detected_intent,
                },
            )
            await db.commit()

        segs = await cls._load_segments(
            db, organization_id=ctx.organization_id, session_id=session.id
        )
        return _session_to_resp(session, segs)

    @classmethod
    async def request_handoff(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
        payload: VoiceHandoffRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> VoiceSessionResponse:
        session = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if session is None:
            raise NotFoundError("Voice session not found.")

        session.status = VoiceSessionStatus.HANDOFF_REQUESTED.value
        session.handoff_reason = payload.reason.strip()
        session.handoff_assigned_user_id = payload.assigned_user_id or ctx.user_id
        session.updated_at = utcnow()

        await NotificationService.emit_notification(
            db,
            ctx=ctx,
            payload=NotificationDispatchRequest(
                recipient_user_id=session.handoff_assigned_user_id,
                workspace_id=session.workspace_id,
                category="VOICE_HANDOFF",
                severity=NotificationSeverity.WARNING,
                title=f"Voice human handoff requested ({session.session_ref})",
                body=f"{session.handoff_reason} — Intent: {session.detected_intent or 'UNKNOWN'}",
                channels=[NotificationChannel.IN_APP, NotificationChannel.VOICE_ALERT],
                source_module="voice",
                source_entity_type="voice_session",
                source_entity_id=session.id,
                metadata={
                    "session_ref": session.session_ref,
                    "caller_masked": session.caller_masked,
                    "detected_intent": session.detected_intent,
                },
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            commit=False,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=session.workspace_id,
                actor_user_id=ctx.user_id,
                action="voice.session.handoff_requested",
                resource_type="voice_session",
                resource_id=session.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=session.channel_mode,
                metadata={
                    "assigned_user_id": session.handoff_assigned_user_id,
                    "reason": session.handoff_reason,
                },
            )
            await db.commit()

        segs = await cls._load_segments(
            db, organization_id=ctx.organization_id, session_id=session.id
        )
        return _session_to_resp(session, segs)

    @classmethod
    async def complete_session(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        session_id: str,
    ) -> VoiceSessionResponse:
        session = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if session is None:
            raise NotFoundError("Voice session not found.")
        session.status = VoiceSessionStatus.COMPLETED.value
        session.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=session.workspace_id,
                actor_user_id=ctx.user_id,
                action="voice.session.completed",
                resource_type="voice_session",
                resource_id=session.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=session.channel_mode,
                metadata={"detected_intent": session.detected_intent},
            )
            await db.commit()
        segs = await cls._load_segments(
            db, organization_id=ctx.organization_id, session_id=session.id
        )
        return _session_to_resp(session, segs)

    @classmethod
    async def list_sessions(
        cls, db: AsyncSession, *, ctx: AuthContext
    ) -> list[VoiceSessionResponse]:
        rows = list(
            (
                await db.scalars(
                    select(VoiceSession)
                    .where(VoiceSession.organization_id == ctx.organization_id)
                    .order_by(VoiceSession.created_at.desc())
                    .limit(50)
                )
            ).all()
        )
        return [_session_to_resp(r, []) for r in rows]

    @classmethod
    async def get_session(
        cls, db: AsyncSession, *, ctx: AuthContext, session_id: str
    ) -> VoiceSessionResponse:
        row = await db.scalar(
            select(VoiceSession).where(
                VoiceSession.id == session_id,
                VoiceSession.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Voice session not found.")
        segs = await cls._load_segments(db, organization_id=ctx.organization_id, session_id=row.id)
        return _session_to_resp(row, segs)
