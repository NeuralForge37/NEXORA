"""API router for Module 3 (Business Operations Management)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.operations.schemas import (
    ProjectCreateRequest,
    ProjectUpdateRequest,
    TaskAssignRequest,
    TaskCommentCreateRequest,
    TaskCreateRequest,
    TaskTransitionRequest,
    TaskUpdateRequest,
    WorkflowCreateRequest,
)
from app.modules.operations.service import OperationsService

router = APIRouter(prefix="/ops", tags=["Business Operations"])


@router.get("/workflows")
async def list_workflows(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
):
    items = await OperationsService.list_workflows(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/workflows", status_code=status.HTTP_201_CREATED)
async def create_workflow(
    request: Request,
    payload: WorkflowCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.create_workflow(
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


@router.get("/projects")
async def list_projects(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
):
    items = await OperationsService.list_projects(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    payload: ProjectCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.create_project(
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


@router.patch("/projects/{project_id}")
async def update_project(
    request: Request,
    project_id: str,
    payload: ProjectUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.update_project(
        db,
        ctx=ctx,
        project_id=project_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/tasks")
async def list_tasks(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    parent_task_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    assignee_user_id: str | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    items, pagination = await OperationsService.list_tasks(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        project_id=project_id,
        parent_task_id=parent_task_id,
        status=status_filter,
        priority=priority,
        assignee_user_id=assignee_user_id,
        overdue_only=overdue_only,
        search=search,
        page=page,
        page_size=page_size,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
        pagination=pagination,
    )


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(
    request: Request,
    payload: TaskCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.create_task(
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


@router.get("/tasks/{task_id}")
async def get_task_detail(
    request: Request,
    task_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.get_task_detail(
        db, organization_id=ctx.organization_id, task_id=task_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/tasks/{task_id}")
async def update_task(
    request: Request,
    task_id: str,
    payload: TaskUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.update_task(
        db,
        ctx=ctx,
        task_id=task_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/tasks/{task_id}/transition")
async def transition_task(
    request: Request,
    task_id: str,
    payload: TaskTransitionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.transition_task(
        db,
        ctx=ctx,
        task_id=task_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/tasks/{task_id}/assign")
async def assign_task(
    request: Request,
    task_id: str,
    payload: TaskAssignRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_ASSIGN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.assign_task(
        db,
        ctx=ctx,
        task_id=task_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/tasks/{task_id}/comments", status_code=status.HTTP_201_CREATED)
async def add_task_comment(
    request: Request,
    task_id: str,
    payload: TaskCommentCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await OperationsService.add_comment(
        db,
        ctx=ctx,
        task_id=task_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/tasks/{task_id}/notifications")
async def list_task_notifications(
    request: Request,
    task_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.OPS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await OperationsService.list_task_notifications(
        db, organization_id=ctx.organization_id, task_id=task_id
    )
    return build_envelope(
        items,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
