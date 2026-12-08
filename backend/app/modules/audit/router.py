"""API router for Module 18 (Audit Trail & Chain Verification)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.audit.schemas import AuditChainVerifyResponse, AuditLogResponse
from app.modules.audit.service import AuditService

router = APIRouter(prefix="/audit", tags=["Audit Trail"])


@router.get("/logs")
async def list_audit_logs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AUDIT_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None),
    workspace_id: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
):
    rows, pagination = await AuditService.list_logs(
        db,
        organization_id=ctx.organization_id,
        page=page,
        page_size=page_size,
        action=action,
        workspace_id=workspace_id,
        resource_type=resource_type,
        outcome=outcome,
    )
    items = [
        AuditLogResponse(
            id=row.id,
            organization_id=row.organization_id,
            workspace_id=row.workspace_id,
            sequence_number=row.sequence_number,
            actor_user_id=row.actor_user_id,
            actor_email=row.actor_email,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            outcome=row.outcome,
            request_id=row.request_id,
            execution_mode=row.execution_mode,
            metadata_json=row.metadata_json,
            prev_hash=row.prev_hash,
            record_hash=row.record_hash,
            created_at=row.created_at,
        ).model_dump(mode="json")
        for row in rows
    ]
    return build_envelope(
        items,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
        pagination=pagination,
    )


@router.get("/verify-chain")
async def verify_audit_chain(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AUDIT_VERIFY))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await AuditService.verify_chain(db, organization_id=ctx.organization_id)
    payload = AuditChainVerifyResponse(**result).model_dump(mode="json")
    return build_envelope(
        payload,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
