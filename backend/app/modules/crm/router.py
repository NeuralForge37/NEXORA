"""API router for Module 2 (CRM Management)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.crm.schemas import (
    ActivityCreateRequest,
    CompanyCreateRequest,
    CompanyUpdateRequest,
    ContactCreateRequest,
    ContactUpdateRequest,
    LeadConvertRequest,
    LeadCreateRequest,
    LeadUpdateRequest,
    OpportunityCreateRequest,
    OpportunityStageTransitionRequest,
    OpportunityUpdateRequest,
)
from app.modules.crm.service import CRMService

router = APIRouter(prefix="/crm", tags=["CRM Management"])


@router.get("/companies")
async def list_companies(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    sort: str = Query(default="created_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    items, pagination = await CRMService.list_companies(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        status=status_filter,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
        pagination=pagination,
    )


@router.post("/companies", status_code=status.HTTP_201_CREATED)
async def create_company(
    request: Request,
    payload: CompanyCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.create_company(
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


@router.get("/companies/{company_id}")
async def get_company(
    request: Request,
    company_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.get_company(
        db, organization_id=ctx.organization_id, company_id=company_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/companies/{company_id}")
async def update_company(
    request: Request,
    company_id: str,
    payload: CompanyUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.update_company(
        db,
        ctx=ctx,
        company_id=company_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/companies/{company_id}/archive")
async def archive_company(
    request: Request,
    company_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_ARCHIVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.archive_company(
        db,
        ctx=ctx,
        company_id=company_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/contacts")
async def list_contacts(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    company_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    items, pagination = await CRMService.list_contacts(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        company_id=company_id,
        status=status_filter,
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


@router.post("/contacts", status_code=status.HTTP_201_CREATED)
async def create_contact(
    request: Request,
    payload: ContactCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.create_contact(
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


@router.get("/contacts/{contact_id}")
async def get_contact(
    request: Request,
    contact_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.get_contact(
        db, organization_id=ctx.organization_id, contact_id=contact_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/contacts/{contact_id}")
async def update_contact(
    request: Request,
    contact_id: str,
    payload: ContactUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.update_contact(
        db,
        ctx=ctx,
        contact_id=contact_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/contacts/{contact_id}/archive")
async def archive_contact(
    request: Request,
    contact_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_ARCHIVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.archive_contact(
        db,
        ctx=ctx,
        contact_id=contact_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/leads")
async def list_leads(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    source: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    items, pagination = await CRMService.list_leads(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        status=status_filter,
        source=source,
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


@router.post("/leads", status_code=status.HTTP_201_CREATED)
async def create_lead(
    request: Request,
    payload: LeadCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.create_lead(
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


@router.patch("/leads/{lead_id}")
async def update_lead(
    request: Request,
    lead_id: str,
    payload: LeadUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.update_lead(
        db,
        ctx=ctx,
        lead_id=lead_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/leads/{lead_id}/convert")
async def convert_lead(
    request: Request,
    lead_id: str,
    payload: LeadConvertRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await CRMService.convert_lead(
        db,
        ctx=ctx,
        lead_id=lead_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        result,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/opportunities")
async def list_opportunities(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    company_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    sort: str = Query(default="created_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    items, pagination = await CRMService.list_opportunities(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        stage=stage,
        status=status_filter,
        company_id=company_id,
        search=search,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
        pagination=pagination,
    )


@router.post("/opportunities", status_code=status.HTTP_201_CREATED)
async def create_opportunity(
    request: Request,
    payload: OpportunityCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.create_opportunity(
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


@router.get("/opportunities/{opportunity_id}")
async def get_opportunity(
    request: Request,
    opportunity_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.get_opportunity(
        db, organization_id=ctx.organization_id, opportunity_id=opportunity_id
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/opportunities/{opportunity_id}")
async def update_opportunity(
    request: Request,
    opportunity_id: str,
    payload: OpportunityUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.update_opportunity(
        db,
        ctx=ctx,
        opportunity_id=opportunity_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/opportunities/{opportunity_id}/stage")
async def transition_opportunity_stage(
    request: Request,
    opportunity_id: str,
    payload: OpportunityStageTransitionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.transition_opportunity_stage(
        db,
        ctx=ctx,
        opportunity_id=opportunity_id,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/opportunities/{opportunity_id}/archive")
async def archive_opportunity(
    request: Request,
    opportunity_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_ARCHIVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.archive_opportunity(
        db,
        ctx=ctx,
        opportunity_id=opportunity_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/pipeline")
async def get_pipeline_summary(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
):
    summary = await CRMService.get_pipeline_summary(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        summary,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/activities")
async def list_activities(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
):
    items = await CRMService.list_activities(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        entity_type=entity_type,
        entity_id=entity_id,
        limit=limit,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/activities", status_code=status.HTTP_201_CREATED)
async def create_activity(
    request: Request,
    payload: ActivityCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CRM_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await CRMService.create_activity(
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
