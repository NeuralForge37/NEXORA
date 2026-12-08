"""FastAPI router for Module 16 (Unified Human Approval Center)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.approvals.schemas import (
    UnifiedApprovalCancelRequest,
    UnifiedApprovalConsumeRequest,
    UnifiedApprovalCreateRequest,
    UnifiedApprovalDecisionRequest,
    UnifiedApprovalEscalateRequest,
)
from app.modules.approvals.service import UnifiedApprovalService

router = APIRouter(prefix="/approvals", tags=["Unified Human Approval Center"])


@router.get("")
async def list_approval_queue(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: str | None = Query(default=None),
    source_module: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
):
    data = await UnifiedApprovalService.list_queue(
        db, ctx=ctx, status_filter=status_filter, source_module=source_module, limit=limit
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_approval_request(
    request: Request,
    payload: UnifiedApprovalCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_CREATE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.register_request(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/sweep-expired")
async def sweep_expired_approvals(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_ESCALATE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    expired = await UnifiedApprovalService.sweep_expired(
        db, ctx=ctx, settings=request.app.state.settings
    )
    return build_envelope(
        {"expired_count": expired},
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{approval_id}")
async def get_approval_detail(
    approval_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.get_detail(db, ctx=ctx, approval_id=approval_id)
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    request: Request,
    payload: UnifiedApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_DECIDE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.decide_request(
        db,
        ctx=ctx,
        approval_id=approval_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{approval_id}/consume")
async def consume_approval(
    approval_id: str,
    request: Request,
    payload: UnifiedApprovalConsumeRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_DECIDE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.consume_approval(
        db,
        ctx=ctx,
        approval_id=approval_id,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{approval_id}/cancel")
async def cancel_approval(
    approval_id: str,
    request: Request,
    payload: UnifiedApprovalCancelRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_CREATE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.cancel_request(
        db,
        ctx=ctx,
        approval_id=approval_id,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{approval_id}/escalate")
async def escalate_approval(
    approval_id: str,
    request: Request,
    payload: UnifiedApprovalEscalateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_ESCALATE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.escalate_request(
        db,
        ctx=ctx,
        approval_id=approval_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{approval_id}/retry-execution")
async def retry_approval_execution(
    approval_id: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.APPROVALS_DECIDE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    data = await UnifiedApprovalService.retry_execution(
        db,
        ctx=ctx,
        approval_id=approval_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        data.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
