"""API router for Module 15 (Secrets Vault). Never exposes raw secret values."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.vault.schemas import SecretCreateRequest, SecretUpdateRequest
from app.modules.vault.service import VaultService

router = APIRouter(prefix="/vault/secrets", tags=["Secrets Vault"])


@router.get("")
async def list_vault_secrets(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VAULT_READ_META))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await VaultService.list_secrets(db, organization_id=ctx.organization_id)
    return build_envelope(
        [item.model_dump(mode="json") for item in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{secret_id}")
async def get_vault_secret_metadata(
    request: Request,
    secret_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VAULT_READ_META))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await VaultService.get_secret_metadata(
        db, organization_id=ctx.organization_id, secret_id=secret_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_vault_secret(
    request: Request,
    payload: SecretCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VAULT_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await VaultService.create_secret(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.put("/{secret_id}")
async def update_vault_secret(
    request: Request,
    secret_id: str,
    payload: SecretUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VAULT_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await VaultService.update_secret(
        db,
        ctx=ctx,
        cipher=request.app.state.vault_cipher,
        secret_id=secret_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.delete("/{secret_id}")
async def delete_vault_secret(
    request: Request,
    secret_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.VAULT_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await VaultService.delete_secret(
        db,
        ctx=ctx,
        secret_id=secret_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
