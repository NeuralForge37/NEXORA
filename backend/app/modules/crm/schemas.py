"""Pydantic schemas for Module 2 (CRM Management)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.modules.crm.models import (
    ActivityType,
    CRMEntityType,
    LeadStatus,
    OpportunityStage,
)


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    workspace_id: str | None = Field(default=None, max_length=36)
    domain: str | None = Field(default=None, max_length=160)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    size: str | None = Field(default=None, max_length=64)
    owner_user_id: str | None = Field(default=None, max_length=36)
    notes: str = Field(default="", max_length=4000)


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    domain: str | None = Field(default=None, max_length=160)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    size: str | None = Field(default=None, max_length=64)
    owner_user_id: str | None = Field(default=None, max_length=36)
    notes: str | None = Field(default=None, max_length=4000)


class CompanyResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    domain: str | None
    industry: str | None
    website: str | None
    size: str | None
    status: str
    owner_user_id: str | None
    notes: str
    created_at: datetime
    updated_at: datetime


class ContactCreateRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    workspace_id: str | None = Field(default=None, max_length=36)
    company_id: str | None = Field(default=None, max_length=36)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=100)
    owner_user_id: str | None = Field(default=None, max_length=36)


class ContactUpdateRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    company_id: str | None = Field(default=None, max_length=36)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=100)
    owner_user_id: str | None = Field(default=None, max_length=36)


class ContactResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    company_id: str | None
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    title: str | None
    status: str
    owner_user_id: str | None
    created_at: datetime
    updated_at: datetime


class LeadCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    workspace_id: str | None = Field(default=None, max_length=36)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company_name: str | None = Field(default=None, max_length=160)
    source: str = Field(default="manual", min_length=2, max_length=64)
    score: int = Field(default=0, ge=0, le=100)
    owner_user_id: str | None = Field(default=None, max_length=36)
    notes: str = Field(default="", max_length=4000)


class LeadUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    company_name: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, min_length=2, max_length=64)
    status: LeadStatus | None = None
    score: int | None = Field(default=None, ge=0, le=100)
    owner_user_id: str | None = Field(default=None, max_length=36)
    notes: str | None = Field(default=None, max_length=4000)


class LeadConvertRequest(BaseModel):
    opportunity_title: str = Field(min_length=2, max_length=180)
    amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    expected_close_date: date | None = None
    probability: int = Field(default=25, ge=0, le=100)


class LeadResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    full_name: str
    email: str | None
    phone: str | None
    company_name: str | None
    source: str
    status: str
    score: int
    owner_user_id: str | None
    converted_company_id: str | None
    converted_contact_id: str | None
    converted_opportunity_id: str | None
    notes: str
    created_at: datetime
    updated_at: datetime


class OpportunityCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    workspace_id: str | None = Field(default=None, max_length=36)
    company_id: str | None = Field(default=None, max_length=36)
    contact_id: str | None = Field(default=None, max_length=36)
    stage: OpportunityStage = OpportunityStage.PROSPECTING
    amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    probability: int = Field(default=20, ge=0, le=100)
    expected_close_date: date | None = None
    owner_user_id: str | None = Field(default=None, max_length=36)


class OpportunityUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    company_id: str | None = Field(default=None, max_length=36)
    contact_id: str | None = Field(default=None, max_length=36)
    amount: Decimal | None = Field(default=None, ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    probability: int | None = Field(default=None, ge=0, le=100)
    expected_close_date: date | None = None
    owner_user_id: str | None = Field(default=None, max_length=36)


class OpportunityStageTransitionRequest(BaseModel):
    stage: OpportunityStage
    loss_reason: str | None = Field(default=None, max_length=255)


class OpportunityResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    title: str
    company_id: str | None
    contact_id: str | None
    stage: str
    status: str
    amount: str
    currency: str
    probability: int
    expected_close_date: date | None
    closed_at: datetime | None
    owner_user_id: str | None
    loss_reason: str | None
    created_at: datetime
    updated_at: datetime


class ActivityCreateRequest(BaseModel):
    entity_type: CRMEntityType
    entity_id: str = Field(min_length=1, max_length=36)
    workspace_id: str | None = Field(default=None, max_length=36)
    activity_type: ActivityType = ActivityType.NOTE
    subject: str = Field(min_length=2, max_length=180)
    body: str = Field(default="", max_length=4000)
    due_at: datetime | None = None


class ActivityResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    entity_type: str
    entity_id: str
    activity_type: str
    subject: str
    body: str
    due_at: datetime | None
    completed_at: datetime | None
    actor_user_id: str | None
    created_at: datetime
