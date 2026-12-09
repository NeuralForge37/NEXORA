"""API router for Module 27 (Integration Marketplace & Automation Platform Adapters)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.marketplace.schemas import (
    ProviderConnectionCreateRequest,
    ProviderReauthorizeRequest,
    ProviderTriggerRequest,
)
from app.modules.marketplace.service import MarketplaceService

router = APIRouter(prefix="/marketplace", tags=["Integration Marketplace"])


@router.get("/catalog")
async def list_marketplace_catalog(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MARKETPLACE_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    category: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
):
    items = await MarketplaceService.get_catalog(
        db, organization_id=ctx.organization_id, category=category, search=search
    )
    return build_envelope(
        items,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/providers")
async def list_providers(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MARKETPLACE_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await MarketplaceService.list_providers(db, organization_id=ctx.organization_id)
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/providers", status_code=status.HTTP_201_CREATED)
async def register_provider(
    request: Request,
    payload: ProviderConnectionCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.INTEGRATIONS_REGISTER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MarketplaceService.register_provider(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.post("/providers/{provider_id}/approve")
async def approve_provider(
    request: Request,
    provider_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.INTEGRATIONS_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MarketplaceService.approve_provider(db, ctx=ctx, provider_id=provider_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.post("/providers/{provider_id}/disable")
async def disable_provider(
    request: Request,
    provider_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.INTEGRATIONS_DISABLE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MarketplaceService.disable_provider(db, ctx=ctx, provider_id=provider_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.post("/providers/{provider_id}/reauthorize")
async def reauthorize_provider(
    request: Request,
    provider_id: str,
    payload: ProviderReauthorizeRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.INTEGRATIONS_REGISTER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MarketplaceService.reauthorize_provider(
        db,
        ctx=ctx,
        provider_id=provider_id,
        payload=payload,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.delete("/providers/{provider_id}")
async def disconnect_provider(
    request: Request,
    provider_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.INTEGRATIONS_DISABLE))],
    db: Annotated[AsyncSession, Depends(get_db)],
    revoke_secret: Annotated[bool, Query()] = True,
):
    res = await MarketplaceService.disconnect_provider(
        db,
        ctx=ctx,
        provider_id=provider_id,
        revoke_secret=revoke_secret,
    )
    return build_envelope(
        res,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/providers/{provider_id}/health")
async def check_provider_health(
    request: Request,
    provider_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MARKETPLACE_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await MarketplaceService.check_provider_health(
        db,
        ctx=ctx,
        provider_id=provider_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res,
        request_id=ctx.request_id,
        execution_mode=res["adapter_status"],
    )


@router.post("/providers/{provider_id}/trigger", status_code=status.HTTP_201_CREATED)
async def trigger_provider(
    request: Request,
    provider_id: str,
    payload: ProviderTriggerRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROVIDERS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await MarketplaceService.trigger_provider(
        db,
        ctx=ctx,
        provider_id=provider_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        res,
        request_id=ctx.request_id,
        execution_mode=res["adapter_status"],
    )
