"""API router for Module 19 (Data Management)."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ValidationDomainError
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.data_management.models import (
    DuplicateStrategy,
    ExportEntityType,
    ImportEntityType,
)
from app.modules.data_management.service import DataManagementService

router = APIRouter(prefix="/data", tags=["Data Management"])


def _parse_mapping(column_mapping_json: str | None) -> dict[str, str]:
    if not column_mapping_json or not column_mapping_json.strip():
        return {}
    try:
        parsed = json.loads(column_mapping_json)
    except json.JSONDecodeError as exc:
        raise ValidationDomainError("column_mapping must be valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ValidationDomainError("column_mapping must be a JSON object.")
    return {str(k): str(v) for k, v in parsed.items()}


@router.post("/import/preview")
async def preview_csv_import(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DATA_IMPORT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
    entity_type: Annotated[ImportEntityType, Form(...)],
    duplicate_strategy: Annotated[DuplicateStrategy, Form()] = DuplicateStrategy.SKIP,
    column_mapping: Annotated[str | None, Form()] = None,
):
    raw_bytes = await file.read()
    mapping = _parse_mapping(column_mapping)
    preview = await DataManagementService.preview_import(
        db,
        organization_id=ctx.organization_id,
        entity_type=entity_type,
        filename=file.filename,
        raw_bytes=raw_bytes,
        column_mapping=mapping,
        duplicate_strategy=duplicate_strategy,
    )
    return build_envelope(
        preview.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/import/commit")
async def commit_csv_import(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DATA_IMPORT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(...)],
    entity_type: Annotated[ImportEntityType, Form(...)],
    workspace_id: Annotated[str | None, Form()] = None,
    duplicate_strategy: Annotated[DuplicateStrategy, Form()] = DuplicateStrategy.SKIP,
    transactional: Annotated[bool, Form()] = True,
    column_mapping: Annotated[str | None, Form()] = None,
):
    raw_bytes = await file.read()
    mapping = _parse_mapping(column_mapping)
    job = await DataManagementService.commit_import(
        db,
        ctx=ctx,
        entity_type=entity_type,
        workspace_id=workspace_id or None,
        filename=file.filename,
        raw_bytes=raw_bytes,
        column_mapping=mapping,
        duplicate_strategy=duplicate_strategy,
        transactional=transactional,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        job.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/export/{entity_type}")
async def export_entity_csv(
    request: Request,
    entity_type: ExportEntityType,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DATA_EXPORT))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    limit: int = Query(default=1000, ge=1, le=5000),
):
    filename, csv_text = await DataManagementService.export_csv(
        db,
        ctx=ctx,
        entity_type=entity_type,
        workspace_id=workspace_id,
        limit=limit,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Request-ID": ctx.request_id,
        },
    )


@router.get("/jobs")
async def list_data_jobs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DATA_IMPORT))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    jobs = await DataManagementService.list_jobs(db, organization_id=ctx.organization_id)
    return build_envelope(
        jobs,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
