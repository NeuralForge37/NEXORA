"""API router for tenant-scoped BYOK (Bring Your Own Key) AI provider credentials."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.byok.schemas import (
    BYOKCredentialCreateRequest,
    BYOKCredentialUpdateRequest,
)
from app.modules.byok.service import BYOKService

router = APIRouter(prefix="/byok", tags=["BYOK AI Provider Credentials"])


@router.get("/providers")
async def list_byok_providers(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_READ))],
):
    providers = BYOKService.list_supported_providers()
    return build_envelope(
        [p.model_dump(mode="json") for p in providers],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/credentials")
async def list_byok_credentials(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    creds = await BYOKService.list_credentials(db, organization_id=ctx.organization_id)
    return build_envelope(
        [c.model_dump(mode="json") for c in creds],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/credentials", status_code=status.HTTP_201_CREATED)
async def create_byok_credential(
    request: Request,
    payload: BYOKCredentialCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    cred = await BYOKService.create_credential(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        cred.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.put("/credentials/{credential_id}")
async def update_byok_credential(
    request: Request,
    credential_id: str,
    payload: BYOKCredentialUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    cred = await BYOKService.update_credential(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        credential_id=credential_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        cred.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/credentials/{credential_id}/test")
async def test_byok_credential(
    request: Request,
    credential_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    tester = getattr(request.app.state, "byok_credential_tester", None)
    result = await BYOKService.test_credential(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        credential_id=credential_id,
        execution_mode=request.app.state.settings.default_execution_mode,
        tester=tester,
    )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/credentials/{credential_id}/revoke")
async def revoke_byok_credential(
    request: Request,
    credential_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    cred = await BYOKService.revoke_credential(
        db,
        ctx=ctx,
        credential_id=credential_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        cred.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.delete("/credentials/{credential_id}")
async def delete_byok_credential(
    request: Request,
    credential_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.BYOK_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await BYOKService.delete_credential(
        db,
        ctx=ctx,
        credential_id=credential_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
