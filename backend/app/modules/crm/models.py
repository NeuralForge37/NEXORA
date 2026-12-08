"""SQLAlchemy 2.x models for Module 2 (CRM Management)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class RecordStatus(StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class LeadStatus(StrEnum):
    NEW = "NEW"
    CONTACTED = "CONTACTED"
    QUALIFIED = "QUALIFIED"
    CONVERTED = "CONVERTED"
    DISQUALIFIED = "DISQUALIFIED"
    ARCHIVED = "ARCHIVED"


class OpportunityStage(StrEnum):
    PROSPECTING = "PROSPECTING"
    QUALIFICATION = "QUALIFICATION"
    PROPOSAL = "PROPOSAL"
    NEGOTIATION = "NEGOTIATION"
    CLOSED_WON = "CLOSED_WON"
    CLOSED_LOST = "CLOSED_LOST"


class OpportunityStatus(StrEnum):
    OPEN = "OPEN"
    WON = "WON"
    LOST = "LOST"
    ARCHIVED = "ARCHIVED"


class CRMEntityType(StrEnum):
    COMPANY = "company"
    CONTACT = "contact"
    LEAD = "lead"
    OPPORTUNITY = "opportunity"


class ActivityType(StrEnum):
    NOTE = "NOTE"
    CALL = "CALL"
    EMAIL = "EMAIL"
    MEETING = "MEETING"
    FOLLOW_UP = "FOLLOW_UP"
    STAGE_CHANGE = "STAGE_CHANGE"


class CRMCompany(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped customer company / account."""

    __tablename__ = "crm_companies"
    __table_args__ = (
        Index("ix_crm_companies_org_status", "organization_id", "status"),
        Index("ix_crm_companies_org_domain", "organization_id", "domain"),
        Index("ix_crm_companies_org_ws", "organization_id", "workspace_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    domain: Mapped[str | None] = mapped_column(String(160), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)
    size: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=RecordStatus.ACTIVE.value
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class CRMContact(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped contact linked optionally to a company."""

    __tablename__ = "crm_contacts"
    __table_args__ = (
        Index("ix_crm_contacts_org_email", "organization_id", "email"),
        Index("ix_crm_contacts_org_company", "organization_id", "company_id"),
        Index("ix_crm_contacts_org_ws", "organization_id", "workspace_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_companies.id", ondelete="SET NULL"), nullable=True
    )
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=RecordStatus.ACTIVE.value
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CRMLead(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Inbound or outbound sales lead convertible into Company + Contact + Opportunity."""

    __tablename__ = "crm_leads"
    __table_args__ = (
        Index("ix_crm_leads_org_status", "organization_id", "status"),
        Index("ix_crm_leads_org_email", "organization_id", "email"),
        Index("ix_crm_leads_org_ws", "organization_id", "workspace_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=LeadStatus.NEW.value)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    converted_company_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    converted_contact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    converted_opportunity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class CRMOpportunity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Sales pipeline opportunity using Decimal monetary storage."""

    __tablename__ = "crm_opportunities"
    __table_args__ = (
        Index("ix_crm_opps_org_stage_status", "organization_id", "stage", "status"),
        Index("ix_crm_opps_org_ws", "organization_id", "workspace_id"),
        Index("ix_crm_opps_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    company_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_companies.id", ondelete="SET NULL"), nullable=True
    )
    contact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True
    )
    stage: Mapped[str] = mapped_column(
        String(32), nullable=False, default=OpportunityStage.PROSPECTING.value
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=OpportunityStatus.OPEN.value
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    probability: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    expected_close_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    loss_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CRMActivity(Base, UUIDPrimaryKeyMixin):
    """Activity timeline, notes, and follow-ups attached to a CRM record."""

    __tablename__ = "crm_activities"
    __table_args__ = (
        Index("ix_crm_activities_org_entity", "organization_id", "entity_type", "entity_id"),
        Index("ix_crm_activities_org_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(24), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    activity_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ActivityType.NOTE.value
    )
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
