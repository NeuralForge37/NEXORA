"""API router for Module 7 (Prompt Engineering Studio)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.prompts.schemas import (
    PromptRenderRequest,
    PromptTemplateCreateRequest,
    PromptTestRequest,
    PromptVersionCreateRequest,
    PromptVersionUpdateRequest,
)
from app.modules.prompts.service import PromptService, _tpl_to_resp

router = APIRouter(prefix="/prompts", tags=["Prompt Engineering Studio"])


@router.get("")
async def list_templates(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    category: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
):
    items = await PromptService.list_templates(
        db, organization_id=ctx.organization_id, category=category, search=search
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_template(
    request: Request,
    payload: PromptTemplateCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await PromptService.create_template(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{template_id}")
async def get_template(
    request: Request,
    template_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    tpl, versions = await PromptService.get_template_with_versions(
        db, organization_id=ctx.organization_id, template_id=template_id
    )
    return build_envelope(
        _tpl_to_resp(tpl, versions).model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{template_id}/versions", status_code=status.HTTP_201_CREATED)
async def create_version(
    request: Request,
    template_id: str,
    payload: PromptVersionCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await PromptService.create_version(
        db,
        ctx=ctx,
        template_id=template_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/{template_id}/versions/{version_number}")
async def update_draft_version(
    request: Request,
    template_id: str,
    version_number: int,
    payload: PromptVersionUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await PromptService.update_draft_version(
        db,
        ctx=ctx,
        template_id=template_id,
        version_number=version_number,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{template_id}/versions/{version_number}/publish")
async def publish_version(
    request: Request,
    template_id: str,
    version_number: int,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_PUBLISH))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await PromptService.publish_version(
        db,
        ctx=ctx,
        template_id=template_id,
        version_number=version_number,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{template_id}/render")
async def render_template(
    request: Request,
    template_id: str,
    payload: PromptRenderRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await PromptService.render_template(
        db,
        organization_id=ctx.organization_id,
        template_id=template_id,
        payload=payload,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{template_id}/compare")
async def compare_versions(
    request: Request,
    template_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    from_version: Annotated[int, Query(ge=1)],
    to_version: Annotated[int, Query(ge=1)],
):
    res = await PromptService.compare_versions(
        db,
        organization_id=ctx.organization_id,
        template_id=template_id,
        from_version=from_version,
        to_version=to_version,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{template_id}/test")
async def test_prompt(
    request: Request,
    template_id: str,
    payload: PromptTestRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.PROMPTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if not ctx.has(Permission.AGENTS_RUN):
        raise ForbiddenError("Permission 'agents:run' is required to test prompt execution.")
    res = await PromptService.test_prompt(
        db,
        ctx=ctx,
        template_id=template_id,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=res.execution_mode,
    )
