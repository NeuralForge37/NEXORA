"""API router for Module 8 (AI Evaluation & Testing)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.evaluations.schemas import (
    EvalCaseCreateRequest,
    EvalDatasetCreateRequest,
    EvalRunCreateRequest,
)
from app.modules.evaluations.service import EvaluationService

router = APIRouter(prefix="/evals", tags=["AI Evaluation & Testing"])


@router.get("/datasets")
async def list_datasets(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await EvaluationService.list_datasets(db, organization_id=ctx.organization_id)
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/datasets", status_code=status.HTTP_201_CREATED)
async def create_dataset(
    request: Request,
    payload: EvalDatasetCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await EvaluationService.create_dataset(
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


@router.post("/datasets/{dataset_id}/cases", status_code=status.HTTP_201_CREATED)
async def add_case(
    request: Request,
    dataset_id: str,
    payload: EvalCaseCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await EvaluationService.add_case(
        db,
        ctx=ctx,
        dataset_id=dataset_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/runs")
async def list_runs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    items = await EvaluationService.list_runs(
        db, organization_id=ctx.organization_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/runs", status_code=status.HTTP_201_CREATED)
async def create_run(
    request: Request,
    payload: EvalRunCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await EvaluationService.run_evaluation(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION" if item.evaluation_category == "SIMULATION_BASED" else "LIVE",
    )


@router.get("/compare")
async def compare_runs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    baseline_run_id: Annotated[str, Query(min_length=1)],
    candidate_run_id: Annotated[str, Query(min_length=1)],
):
    item = await EvaluationService.compare_runs(
        db,
        organization_id=ctx.organization_id,
        baseline_run_id=baseline_run_id,
        candidate_run_id=candidate_run_id,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/runs/{run_id}")
async def get_run(
    request: Request,
    run_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.EVALS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await EvaluationService.get_run(
        db, organization_id=ctx.organization_id, run_id=run_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="SIMULATION" if item.evaluation_category == "SIMULATION_BASED" else "LIVE",
    )
