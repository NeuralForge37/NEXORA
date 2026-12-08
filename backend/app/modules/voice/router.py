"""FastAPI router for Module 12 (Voice AI & Telephony Operations)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.voice.schemas import (
    VoiceApproveCRMActivityRequest,
    VoiceConsentUpdateRequest,
    VoiceHandoffRequest,
    VoiceSessionCreateRequest,
    VoiceTurnRequest,
)
from app.modules.voice.service import VoiceOpsService

router = APIRouter(prefix="/voice", tags=["Voice AI & Telephony"])


@router.get("/sessions")
async def list_voice_sessions(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rows = await VoiceOpsService.list_sessions(db, ctx=ctx)
    return build_envelope(
        {"items": [r.model_dump(mode="json") for r in rows]},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_voice_session(
    request: Request,
    payload: VoiceSessionCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.create_session(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.get("/sessions/{session_id}")
async def get_voice_session(
    session_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.get_session(db, ctx=ctx, session_id=session_id)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/consent")
async def update_voice_consent(
    session_id: str,
    request: Request,
    payload: VoiceConsentUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.update_consent(
        db, ctx=ctx, session_id=session_id, payload=payload
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/transcribe-audio")
async def transcribe_voice_audio(
    session_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
    transcript_hint: Annotated[str | None, Form()] = None,
):
    audio_bytes = await file.read()
    row = await VoiceOpsService.ingest_audio_file(
        db,
        ctx=ctx,
        session_id=session_id,
        filename=file.filename or "audio.wav",
        content_type=file.content_type,
        audio_bytes=audio_bytes,
        transcript_hint=transcript_hint,
        settings=request.app.state.settings,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/turn")
async def submit_voice_turn(
    session_id: str,
    request: Request,
    payload: VoiceTurnRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.submit_turn(
        db,
        ctx=ctx,
        session_id=session_id,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/approve-crm-activity")
async def approve_voice_crm_activity(
    session_id: str,
    request: Request,
    payload: VoiceApproveCRMActivityRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.approve_crm_activity(
        db, ctx=ctx, session_id=session_id, payload=payload
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/handoff")
async def handoff_voice_session(
    session_id: str,
    request: Request,
    payload: VoiceHandoffRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.request_handoff(
        db,
        ctx=ctx,
        session_id=session_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )


@router.post("/sessions/{session_id}/complete")
async def complete_voice_session(
    session_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VOICE_USE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    row = await VoiceOpsService.complete_session(db, ctx=ctx, session_id=session_id)
    return build_envelope(
        row.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=row.channel_mode,
    )
