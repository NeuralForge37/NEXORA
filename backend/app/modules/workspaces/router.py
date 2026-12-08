"""API router for Module 4 (Workspace Management)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.workspaces.schemas import (
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceUpdateRequest,
)
from app.modules.workspaces.service import WorkspaceService

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


@router.get("")
async def list_workspaces(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await WorkspaceService.list_workspaces(db, organization_id=ctx.organization_id)
    return build_envelope(
        [item.model_dump(mode="json") for item in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    request: Request,
    payload: WorkspaceCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkspaceService.create_workspace(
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


@router.get("/{workspace_id}")
async def get_workspace(
    request: Request,
    workspace_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkspaceService.get_workspace(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/{workspace_id}")
async def update_workspace(
    request: Request,
    workspace_id: str,
    payload: WorkspaceUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkspaceService.update_workspace(
        db,
        ctx=ctx,
        workspace_id=workspace_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{workspace_id}/members")
async def list_workspace_members(
    request: Request,
    workspace_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    members = await WorkspaceService.list_members(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [m.model_dump(mode="json") for m in members],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def add_workspace_member(
    request: Request,
    workspace_id: str,
    payload: WorkspaceMemberAddRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    member = await WorkspaceService.add_member(
        db,
        ctx=ctx,
        workspace_id=workspace_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        member.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.delete("/{workspace_id}/members/{user_id}")
async def remove_workspace_member(
    request: Request,
    workspace_id: str,
    user_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await WorkspaceService.remove_member(
        db,
        ctx=ctx,
        workspace_id=workspace_id,
        target_user_id=user_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{workspace_id}/activities")
async def list_workspace_activities(
    request: Request,
    workspace_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKSPACES_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await WorkspaceService.list_activities(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [item.model_dump(mode="json") for item in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
