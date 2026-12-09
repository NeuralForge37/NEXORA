"""API router for Module 10 (Workflow Automation Center)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import apply_scoped_rate_limit
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.beta_controls.service import BetaControlsService
from app.modules.workflows.schemas import (
    WorkflowApprovalDecisionRequest,
    WorkflowCreateRequest,
    WorkflowExecuteRequest,
    WorkflowReplayRequest,
    WorkflowVersionCreateRequest,
    WorkflowVersionUpdateRequest,
)
from app.modules.workflows.service import WorkflowService, _wf_to_resp

router = APIRouter(prefix="/workflows", tags=["Workflow Automation Center"])


@router.get("/actions/catalog")
async def list_action_catalog(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
):
    return build_envelope(
        WorkflowService.list_action_catalog(),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/templates")
async def list_business_templates(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await WorkflowService.list_business_templates(db, organization_id=ctx.organization_id)
    return build_envelope(
        items,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/scheduler/status")
async def get_scheduler_status(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
):
    worker = getattr(request.app.state, "workflow_scheduler", None)
    settings = request.app.state.settings
    return build_envelope(
        {
            "background_worker_enabled": bool(settings.workflow_scheduler_enabled),
            "background_worker_running": bool(worker and worker.is_running),
            "poll_seconds": settings.workflow_scheduler_poll_seconds,
            "ticks_completed": worker.ticks_completed if worker else 0,
            "last_tick_at": (
                worker.last_tick_at.isoformat() if worker and worker.last_tick_at else None
            ),
            "last_error": worker.last_error if worker else None,
        },
        request_id=ctx.request_id,
        execution_mode=settings.default_execution_mode,
    )


@router.post("/scheduler/tick")
async def trigger_scheduler_tick(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_EXECUTE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Run one tenant-scoped idempotent scheduled-workflow evaluation pass."""
    worker = request.app.state.workflow_scheduler
    result = await worker.run_due_once(db, organization_id=ctx.organization_id)
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("")
async def list_workflows(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
):
    items = await WorkflowService.list_workflows(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workflow(
    request: Request,
    payload: WorkflowCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkflowService.create_workflow(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.get("/runs")
async def list_runs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workflow_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    items = await WorkflowService.list_runs(
        db, organization_id=ctx.organization_id, workflow_id=workflow_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/runs/{run_id}/cancel")
async def cancel_run(
    request: Request,
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_CANCEL))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkflowService.cancel_run(db, ctx=ctx, run_id=run_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.post(
    "/runs/{run_id}/replay",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_scoped_rate_limit("workflow_replay", scope="expensive"))],
)
async def replay_failed_workflow_run(
    request: Request,
    run_id: str,
    payload: WorkflowReplayRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_EXECUTE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    async with BetaControlsService.guard_execution(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        metric_key="workflow_runs",
    ):
        item = await WorkflowService.replay_failed_run(
            db,
            ctx=ctx,
            run_id=run_id,
            mode=payload.mode,
            input_override=payload.input_override,
            approval_id=payload.approval_id,
            settings=request.app.state.settings,
            vault_cipher=request.app.state.vault_cipher,
        )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=item.environment_mode,
    )


@router.get("/approvals")
async def list_approvals(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await WorkflowService.list_approvals(db, organization_id=ctx.organization_id)
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    request: Request,
    approval_id: str,
    payload: WorkflowApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await WorkflowService.decide_approval(
        db, ctx=ctx, approval_id=approval_id, payload=payload
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{workflow_id}")
async def get_workflow(
    request: Request,
    workflow_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    wf, vers = await WorkflowService.get_workflow_with_versions(
        db, organization_id=ctx.organization_id, workflow_id=workflow_id
    )
    return build_envelope(
        _wf_to_resp(wf, vers).model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=wf.environment_mode,
    )


@router.post("/{workflow_id}/versions", status_code=status.HTTP_201_CREATED)
async def create_version(
    request: Request,
    workflow_id: str,
    payload: WorkflowVersionCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await WorkflowService.create_version(
        db, ctx=ctx, workflow_id=workflow_id, payload=payload
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/{workflow_id}/versions/{version_number}")
async def update_draft_version(
    request: Request,
    workflow_id: str,
    version_number: int,
    payload: WorkflowVersionUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await WorkflowService.update_draft_version(
        db,
        ctx=ctx,
        workflow_id=workflow_id,
        version_number=version_number,
        payload=payload,
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/{workflow_id}/versions/{version_number}/validate")
async def validate_version(
    request: Request,
    workflow_id: str,
    version_number: int,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await WorkflowService.validate_version(
        db,
        organization_id=ctx.organization_id,
        workflow_id=workflow_id,
        version_number=version_number,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{workflow_id}/versions/{version_number}/publish")
async def publish_version(
    request: Request,
    workflow_id: str,
    version_number: int,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_PUBLISH))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ver = await WorkflowService.publish_version(
        db, ctx=ctx, workflow_id=workflow_id, version_number=version_number
    )
    return build_envelope(
        ver.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/{workflow_id}/disable")
async def disable_workflow(
    request: Request,
    workflow_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_PUBLISH))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    wf = await WorkflowService.disable_workflow(db, ctx=ctx, workflow_id=workflow_id)
    return build_envelope(
        wf.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=wf.environment_mode,
    )


@router.post(
    "/{workflow_id}/execute",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_scoped_rate_limit("workflow_execute", scope="expensive"))],
)
async def execute_workflow(
    request: Request,
    workflow_id: str,
    payload: WorkflowExecuteRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.WORKFLOWS_EXECUTE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    async with BetaControlsService.guard_execution(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        metric_key="workflow_runs",
    ):
        run = await WorkflowService.execute_workflow(
            db,
            ctx=ctx,
            workflow_id=workflow_id,
            payload=payload,
            settings=request.app.state.settings,
            vault_cipher=request.app.state.vault_cipher,
        )
    return build_envelope(
        run.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=run.environment_mode,
    )
