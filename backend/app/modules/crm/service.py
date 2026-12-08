"""Tenant-isolated business logic for Module 2 (CRM Management)."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.core.schemas import PaginationMeta
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import MembershipStatus, OrganizationMembership
from app.modules.crm.models import (
    ActivityType,
    CRMActivity,
    CRMCompany,
    CRMContact,
    CRMEntityType,
    CRMLead,
    CRMOpportunity,
    LeadStatus,
    OpportunityStage,
    OpportunityStatus,
    RecordStatus,
)
from app.modules.crm.schemas import (
    ActivityCreateRequest,
    ActivityResponse,
    CompanyCreateRequest,
    CompanyResponse,
    CompanyUpdateRequest,
    ContactCreateRequest,
    ContactResponse,
    ContactUpdateRequest,
    LeadConvertRequest,
    LeadCreateRequest,
    LeadResponse,
    LeadUpdateRequest,
    OpportunityCreateRequest,
    OpportunityResponse,
    OpportunityStageTransitionRequest,
    OpportunityUpdateRequest,
)
from app.modules.workspaces.models import Workspace

ALLOWED_STAGE_TRANSITIONS: dict[OpportunityStage, frozenset[OpportunityStage]] = {
    OpportunityStage.PROSPECTING: frozenset(
        {OpportunityStage.QUALIFICATION, OpportunityStage.CLOSED_LOST}
    ),
    OpportunityStage.QUALIFICATION: frozenset(
        {OpportunityStage.PROPOSAL, OpportunityStage.CLOSED_LOST}
    ),
    OpportunityStage.PROPOSAL: frozenset(
        {OpportunityStage.NEGOTIATION, OpportunityStage.CLOSED_WON, OpportunityStage.CLOSED_LOST}
    ),
    OpportunityStage.NEGOTIATION: frozenset(
        {OpportunityStage.CLOSED_WON, OpportunityStage.CLOSED_LOST}
    ),
    OpportunityStage.CLOSED_WON: frozenset(),
    OpportunityStage.CLOSED_LOST: frozenset(),
}

ALLOWED_LEAD_TRANSITIONS: dict[LeadStatus, frozenset[LeadStatus]] = {
    LeadStatus.NEW: frozenset(
        {LeadStatus.CONTACTED, LeadStatus.QUALIFIED, LeadStatus.DISQUALIFIED, LeadStatus.ARCHIVED}
    ),
    LeadStatus.CONTACTED: frozenset(
        {LeadStatus.QUALIFIED, LeadStatus.DISQUALIFIED, LeadStatus.ARCHIVED}
    ),
    LeadStatus.QUALIFIED: frozenset(
        {LeadStatus.CONVERTED, LeadStatus.DISQUALIFIED, LeadStatus.ARCHIVED}
    ),
    LeadStatus.CONVERTED: frozenset({LeadStatus.ARCHIVED}),
    LeadStatus.DISQUALIFIED: frozenset({LeadStatus.NEW, LeadStatus.ARCHIVED}),
    LeadStatus.ARCHIVED: frozenset(),
}


def _normalize_optional_email(email: str | None) -> str | None:
    if email is None or not email.strip():
        return None
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[1]:
        raise ValidationDomainError("Invalid email address format.")
    return cleaned


def _normalize_optional_domain(domain: str | None) -> str | None:
    if domain is None or not domain.strip():
        return None
    return domain.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")


def _company_to_resp(row: CRMCompany) -> CompanyResponse:
    return CompanyResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        name=row.name,
        domain=row.domain,
        industry=row.industry,
        website=row.website,
        size=row.size,
        status=row.status,
        owner_user_id=row.owner_user_id,
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _contact_to_resp(row: CRMContact) -> ContactResponse:
    return ContactResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        company_id=row.company_id,
        first_name=row.first_name,
        last_name=row.last_name,
        email=row.email,
        phone=row.phone,
        title=row.title,
        status=row.status,
        owner_user_id=row.owner_user_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _lead_to_resp(row: CRMLead) -> LeadResponse:
    return LeadResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        full_name=row.full_name,
        email=row.email,
        phone=row.phone,
        company_name=row.company_name,
        source=row.source,
        status=row.status,
        score=row.score,
        owner_user_id=row.owner_user_id,
        converted_company_id=row.converted_company_id,
        converted_contact_id=row.converted_contact_id,
        converted_opportunity_id=row.converted_opportunity_id,
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _opp_to_resp(row: CRMOpportunity) -> OpportunityResponse:
    return OpportunityResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        title=row.title,
        company_id=row.company_id,
        contact_id=row.contact_id,
        stage=row.stage,
        status=row.status,
        amount=f"{Decimal(row.amount):.2f}",
        currency=row.currency,
        probability=row.probability,
        expected_close_date=row.expected_close_date,
        closed_at=row.closed_at,
        owner_user_id=row.owner_user_id,
        loss_reason=row.loss_reason,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _activity_to_resp(row: CRMActivity) -> ActivityResponse:
    return ActivityResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        activity_type=row.activity_type,
        subject=row.subject,
        body=row.body,
        due_at=row.due_at,
        completed_at=row.completed_at,
        actor_user_id=row.actor_user_id,
        created_at=row.created_at,
    )


class CRMService:
    """Tenant-isolated CRM service covering companies, contacts, leads, deals, and activities."""

    @staticmethod
    async def _validate_workspace(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None
    ) -> None:
        if workspace_id is None:
            return
        ws = (
            await db.execute(
                select(Workspace.id).where(
                    Workspace.id == workspace_id,
                    Workspace.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if ws is None:
            raise NotFoundError("Workspace not found in this organization.")

    @staticmethod
    async def _validate_owner(
        db: AsyncSession, *, organization_id: str, owner_user_id: str | None
    ) -> None:
        if owner_user_id is None:
            return
        member = (
            await db.execute(
                select(OrganizationMembership.id).where(
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.user_id == owner_user_id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise NotFoundError("Owner user is not an active member of this organization.")

    @staticmethod
    async def _get_org_company(
        db: AsyncSession, *, organization_id: str, company_id: str
    ) -> CRMCompany:
        row = (
            await db.execute(
                select(CRMCompany).where(
                    CRMCompany.id == company_id,
                    CRMCompany.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Company not found.")
        return row

    @staticmethod
    async def _get_org_contact(
        db: AsyncSession, *, organization_id: str, contact_id: str
    ) -> CRMContact:
        row = (
            await db.execute(
                select(CRMContact).where(
                    CRMContact.id == contact_id,
                    CRMContact.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Contact not found.")
        return row

    @staticmethod
    async def _get_org_lead(db: AsyncSession, *, organization_id: str, lead_id: str) -> CRMLead:
        row = (
            await db.execute(
                select(CRMLead).where(
                    CRMLead.id == lead_id,
                    CRMLead.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Lead not found.")
        return row

    @staticmethod
    async def _get_org_opportunity(
        db: AsyncSession, *, organization_id: str, opportunity_id: str
    ) -> CRMOpportunity:
        row = (
            await db.execute(
                select(CRMOpportunity).where(
                    CRMOpportunity.id == opportunity_id,
                    CRMOpportunity.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Opportunity not found.")
        return row

    # ---------------- COMPANIES ----------------

    @staticmethod
    async def list_companies(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
        sort: str = "created_desc",
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[CompanyResponse], PaginationMeta]:
        filters = [CRMCompany.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMCompany.workspace_id == workspace_id)
        if status:
            filters.append(CRMCompany.status == status)
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    CRMCompany.name.ilike(like),
                    CRMCompany.domain.ilike(like),
                    CRMCompany.industry.ilike(like),
                )
            )

        total = int((await db.execute(select(func.count(CRMCompany.id)).where(*filters))).scalar_one())
        order_col = (
            CRMCompany.name.asc()
            if sort == "name_asc"
            else CRMCompany.name.desc()
            if sort == "name_desc"
            else CRMCompany.created_at.desc()
        )
        rows = list(
            (
                await db.execute(
                    select(CRMCompany)
                    .where(*filters)
                    .order_by(order_col)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
        return [_company_to_resp(r) for r in rows], pagination

    @classmethod
    async def create_company(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: CompanyCreateRequest,
        execution_mode: str,
    ) -> CompanyResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        owner_id = payload.owner_user_id or ctx.user_id
        await cls._validate_owner(db, organization_id=ctx.organization_id, owner_user_id=owner_id)

        norm_name = payload.name.strip()
        norm_domain = _normalize_optional_domain(payload.domain)

        dup_conditions = [func.lower(CRMCompany.name) == norm_name.lower()]
        if norm_domain:
            dup_conditions.append(func.lower(CRMCompany.domain) == norm_domain)
        existing = (
            await db.execute(
                select(CRMCompany.id).where(
                    CRMCompany.organization_id == ctx.organization_id,
                    CRMCompany.status == RecordStatus.ACTIVE.value,
                    or_(*dup_conditions),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An active company with the same name or domain already exists.")

        company = CRMCompany(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            name=norm_name,
            domain=norm_domain,
            industry=payload.industry.strip() if payload.industry else None,
            website=payload.website.strip() if payload.website else None,
            size=payload.size.strip() if payload.size else None,
            status=RecordStatus.ACTIVE.value,
            owner_user_id=owner_id,
            notes=payload.notes.strip(),
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(company)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=company.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_COMPANY_CREATED",
                resource_type="crm_company",
                resource_id=company.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": company.name, "domain": company.domain},
            )
            await db.commit()
            await db.refresh(company)
        return _company_to_resp(company)

    @classmethod
    async def get_company(
        cls, db: AsyncSession, *, organization_id: str, company_id: str
    ) -> CompanyResponse:
        return _company_to_resp(
            await cls._get_org_company(db, organization_id=organization_id, company_id=company_id)
        )

    @classmethod
    async def update_company(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        company_id: str,
        payload: CompanyUpdateRequest,
        execution_mode: str,
    ) -> CompanyResponse:
        company = await cls._get_org_company(
            db, organization_id=ctx.organization_id, company_id=company_id
        )
        if payload.owner_user_id is not None:
            await cls._validate_owner(
                db, organization_id=ctx.organization_id, owner_user_id=payload.owner_user_id
            )
            company.owner_user_id = payload.owner_user_id
        if payload.name is not None:
            company.name = payload.name.strip()
        if payload.domain is not None:
            company.domain = _normalize_optional_domain(payload.domain)
        if payload.industry is not None:
            company.industry = payload.industry.strip() or None
        if payload.website is not None:
            company.website = payload.website.strip() or None
        if payload.size is not None:
            company.size = payload.size.strip() or None
        if payload.notes is not None:
            company.notes = payload.notes.strip()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=company.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_COMPANY_UPDATED",
                resource_type="crm_company",
                resource_id=company.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": company.name},
            )
            await db.commit()
            await db.refresh(company)
        return _company_to_resp(company)

    @classmethod
    async def archive_company(
        cls, db: AsyncSession, *, ctx: AuthContext, company_id: str, execution_mode: str
    ) -> CompanyResponse:
        company = await cls._get_org_company(
            db, organization_id=ctx.organization_id, company_id=company_id
        )
        company.status = RecordStatus.ARCHIVED.value
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=company.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_COMPANY_ARCHIVED",
                resource_type="crm_company",
                resource_id=company.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": company.name},
            )
            await db.commit()
            await db.refresh(company)
        return _company_to_resp(company)

    # ---------------- CONTACTS ----------------

    @staticmethod
    async def list_contacts(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        company_id: str | None = None,
        status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[ContactResponse], PaginationMeta]:
        filters = [CRMContact.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMContact.workspace_id == workspace_id)
        if company_id:
            filters.append(CRMContact.company_id == company_id)
        if status:
            filters.append(CRMContact.status == status)
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    CRMContact.first_name.ilike(like),
                    CRMContact.last_name.ilike(like),
                    CRMContact.email.ilike(like),
                )
            )

        total = int((await db.execute(select(func.count(CRMContact.id)).where(*filters))).scalar_one())
        rows = list(
            (
                await db.execute(
                    select(CRMContact)
                    .where(*filters)
                    .order_by(CRMContact.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
        return [_contact_to_resp(r) for r in rows], pagination

    @classmethod
    async def create_contact(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ContactCreateRequest,
        execution_mode: str,
    ) -> ContactResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        if payload.company_id:
            await cls._get_org_company(
                db, organization_id=ctx.organization_id, company_id=payload.company_id
            )
        owner_id = payload.owner_user_id or ctx.user_id
        await cls._validate_owner(db, organization_id=ctx.organization_id, owner_user_id=owner_id)
        norm_email = _normalize_optional_email(payload.email)
        if norm_email:
            dup = (
                await db.execute(
                    select(CRMContact.id).where(
                        CRMContact.organization_id == ctx.organization_id,
                        CRMContact.status == RecordStatus.ACTIVE.value,
                        func.lower(CRMContact.email) == norm_email,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError("An active contact with this email already exists.")

        contact = CRMContact(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            company_id=payload.company_id,
            first_name=payload.first_name.strip(),
            last_name=payload.last_name.strip(),
            email=norm_email,
            phone=payload.phone.strip() if payload.phone else None,
            title=payload.title.strip() if payload.title else None,
            status=RecordStatus.ACTIVE.value,
            owner_user_id=owner_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(contact)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=contact.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_CONTACT_CREATED",
                resource_type="crm_contact",
                resource_id=contact.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"company_id": contact.company_id},
            )
            await db.commit()
            await db.refresh(contact)
        return _contact_to_resp(contact)

    @classmethod
    async def get_contact(
        cls, db: AsyncSession, *, organization_id: str, contact_id: str
    ) -> ContactResponse:
        return _contact_to_resp(
            await cls._get_org_contact(db, organization_id=organization_id, contact_id=contact_id)
        )

    @classmethod
    async def update_contact(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        contact_id: str,
        payload: ContactUpdateRequest,
        execution_mode: str,
    ) -> ContactResponse:
        contact = await cls._get_org_contact(
            db, organization_id=ctx.organization_id, contact_id=contact_id
        )
        if payload.company_id is not None:
            await cls._get_org_company(
                db, organization_id=ctx.organization_id, company_id=payload.company_id
            )
            contact.company_id = payload.company_id
        if payload.owner_user_id is not None:
            await cls._validate_owner(
                db, organization_id=ctx.organization_id, owner_user_id=payload.owner_user_id
            )
            contact.owner_user_id = payload.owner_user_id
        if payload.first_name is not None:
            contact.first_name = payload.first_name.strip()
        if payload.last_name is not None:
            contact.last_name = payload.last_name.strip()
        if payload.email is not None:
            contact.email = _normalize_optional_email(payload.email)
        if payload.phone is not None:
            contact.phone = payload.phone.strip() or None
        if payload.title is not None:
            contact.title = payload.title.strip() or None

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=contact.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_CONTACT_UPDATED",
                resource_type="crm_contact",
                resource_id=contact.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"company_id": contact.company_id},
            )
            await db.commit()
            await db.refresh(contact)
        return _contact_to_resp(contact)

    @classmethod
    async def archive_contact(
        cls, db: AsyncSession, *, ctx: AuthContext, contact_id: str, execution_mode: str
    ) -> ContactResponse:
        contact = await cls._get_org_contact(
            db, organization_id=ctx.organization_id, contact_id=contact_id
        )
        contact.status = RecordStatus.ARCHIVED.value
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=contact.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_CONTACT_ARCHIVED",
                resource_type="crm_contact",
                resource_id=contact.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
            )
            await db.commit()
            await db.refresh(contact)
        return _contact_to_resp(contact)

    # ---------------- LEADS ----------------

    @staticmethod
    async def list_leads(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        status: str | None = None,
        source: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[LeadResponse], PaginationMeta]:
        filters = [CRMLead.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMLead.workspace_id == workspace_id)
        if status:
            filters.append(CRMLead.status == status)
        if source:
            filters.append(CRMLead.source == source)
        if search:
            like = f"%{search.strip()}%"
            filters.append(
                or_(
                    CRMLead.full_name.ilike(like),
                    CRMLead.email.ilike(like),
                    CRMLead.company_name.ilike(like),
                )
            )
        total = int((await db.execute(select(func.count(CRMLead.id)).where(*filters))).scalar_one())
        rows = list(
            (
                await db.execute(
                    select(CRMLead)
                    .where(*filters)
                    .order_by(CRMLead.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
        return [_lead_to_resp(r) for r in rows], pagination

    @classmethod
    async def create_lead(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: LeadCreateRequest,
        execution_mode: str,
    ) -> LeadResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        owner_id = payload.owner_user_id or ctx.user_id
        await cls._validate_owner(db, organization_id=ctx.organization_id, owner_user_id=owner_id)
        norm_email = _normalize_optional_email(payload.email)
        if norm_email:
            dup = (
                await db.execute(
                    select(CRMLead.id).where(
                        CRMLead.organization_id == ctx.organization_id,
                        CRMLead.status.notin_(
                            [LeadStatus.ARCHIVED.value, LeadStatus.DISQUALIFIED.value]
                        ),
                        func.lower(CRMLead.email) == norm_email,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError("An open lead with this email already exists.")

        lead = CRMLead(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            full_name=payload.full_name.strip(),
            email=norm_email,
            phone=payload.phone.strip() if payload.phone else None,
            company_name=payload.company_name.strip() if payload.company_name else None,
            source=payload.source.strip().lower(),
            status=LeadStatus.NEW.value,
            score=payload.score,
            owner_user_id=owner_id,
            notes=payload.notes.strip(),
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(lead)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=lead.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_LEAD_CREATED",
                resource_type="crm_lead",
                resource_id=lead.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"source": lead.source, "status": lead.status},
            )
            await db.commit()
            await db.refresh(lead)
        return _lead_to_resp(lead)

    @classmethod
    async def update_lead(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        lead_id: str,
        payload: LeadUpdateRequest,
        execution_mode: str,
    ) -> LeadResponse:
        lead = await cls._get_org_lead(db, organization_id=ctx.organization_id, lead_id=lead_id)
        if payload.status is not None and payload.status.value != lead.status:
            current_status = LeadStatus(lead.status)
            if payload.status not in ALLOWED_LEAD_TRANSITIONS[current_status]:
                raise ConflictError(
                    f"Invalid lead status transition from {current_status.value} to {payload.status.value}."
                )
            lead.status = payload.status.value
        if payload.owner_user_id is not None:
            await cls._validate_owner(
                db, organization_id=ctx.organization_id, owner_user_id=payload.owner_user_id
            )
            lead.owner_user_id = payload.owner_user_id
        if payload.full_name is not None:
            lead.full_name = payload.full_name.strip()
        if payload.email is not None:
            lead.email = _normalize_optional_email(payload.email)
        if payload.phone is not None:
            lead.phone = payload.phone.strip() or None
        if payload.company_name is not None:
            lead.company_name = payload.company_name.strip() or None
        if payload.source is not None:
            lead.source = payload.source.strip().lower()
        if payload.score is not None:
            lead.score = payload.score
        if payload.notes is not None:
            lead.notes = payload.notes.strip()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=lead.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_LEAD_UPDATED",
                resource_type="crm_lead",
                resource_id=lead.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"status": lead.status, "score": lead.score},
            )
            await db.commit()
            await db.refresh(lead)
        return _lead_to_resp(lead)

    @classmethod
    async def convert_lead(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        lead_id: str,
        payload: LeadConvertRequest,
        execution_mode: str,
    ) -> dict[str, object]:
        """Atomically convert a lead into Company + Contact + Opportunity + Activity."""
        lead = await cls._get_org_lead(db, organization_id=ctx.organization_id, lead_id=lead_id)
        if lead.status in (
            LeadStatus.CONVERTED.value,
            LeadStatus.DISQUALIFIED.value,
            LeadStatus.ARCHIVED.value,
        ):
            raise ConflictError(f"Lead in status '{lead.status}' cannot be converted.")

        company_id: str | None = None
        created_company: CRMCompany | None = None
        if lead.company_name:
            existing_company = (
                await db.execute(
                    select(CRMCompany).where(
                        CRMCompany.organization_id == ctx.organization_id,
                        CRMCompany.status == RecordStatus.ACTIVE.value,
                        func.lower(CRMCompany.name) == lead.company_name.strip().lower(),
                    )
                )
            ).scalar_one_or_none()
            if existing_company is not None:
                company_id = existing_company.id
                created_company = existing_company
            else:
                created_company = CRMCompany(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=lead.workspace_id,
                    name=lead.company_name.strip(),
                    status=RecordStatus.ACTIVE.value,
                    owner_user_id=lead.owner_user_id or ctx.user_id,
                )
                company_id = created_company.id

        name_parts = lead.full_name.strip().split(" ", 1)
        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else "-"

        existing_contact: CRMContact | None = None
        if lead.email:
            existing_contact = (
                await db.execute(
                    select(CRMContact).where(
                        CRMContact.organization_id == ctx.organization_id,
                        CRMContact.status == RecordStatus.ACTIVE.value,
                        func.lower(CRMContact.email) == lead.email.lower(),
                    )
                )
            ).scalar_one_or_none()

        contact = existing_contact or CRMContact(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=lead.workspace_id,
            company_id=company_id,
            first_name=first_name,
            last_name=last_name,
            email=lead.email,
            phone=lead.phone,
            status=RecordStatus.ACTIVE.value,
            owner_user_id=lead.owner_user_id or ctx.user_id,
        )

        opportunity = CRMOpportunity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=lead.workspace_id,
            title=payload.opportunity_title.strip(),
            company_id=company_id,
            contact_id=contact.id,
            stage=OpportunityStage.QUALIFICATION.value,
            status=OpportunityStatus.OPEN.value,
            amount=payload.amount,
            currency=payload.currency.upper(),
            probability=payload.probability,
            expected_close_date=payload.expected_close_date,
            owner_user_id=lead.owner_user_id or ctx.user_id,
        )
        activity = CRMActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=lead.workspace_id,
            entity_type=CRMEntityType.OPPORTUNITY.value,
            entity_id=opportunity.id,
            activity_type=ActivityType.STAGE_CHANGE.value,
            subject="Converted from lead",
            body=f"Lead '{lead.full_name}' converted into opportunity '{opportunity.title}'.",
            actor_user_id=ctx.user_id,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            if created_company is not None and created_company not in db:
                db.add(created_company)
                await db.flush()
            if existing_contact is None:
                db.add(contact)
                await db.flush()
            db.add(opportunity)
            await db.flush()
            db.add(activity)
            lead.status = LeadStatus.CONVERTED.value
            lead.converted_company_id = company_id
            lead.converted_contact_id = contact.id
            lead.converted_opportunity_id = opportunity.id
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=lead.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_LEAD_CONVERTED",
                resource_type="crm_lead",
                resource_id=lead.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "company_id": company_id,
                    "contact_id": contact.id,
                    "opportunity_id": opportunity.id,
                    "amount": f"{Decimal(opportunity.amount):.2f}",
                    "currency": opportunity.currency,
                },
            )
            await db.commit()
            await db.refresh(lead)
            await db.refresh(opportunity)
            await db.refresh(contact)

        return {
            "lead": _lead_to_resp(lead).model_dump(mode="json"),
            "company": _company_to_resp(created_company).model_dump(mode="json")
            if created_company
            else None,
            "contact": _contact_to_resp(contact).model_dump(mode="json"),
            "opportunity": _opp_to_resp(opportunity).model_dump(mode="json"),
        }

    # ---------------- OPPORTUNITIES & PIPELINE ----------------

    @staticmethod
    async def list_opportunities(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        stage: str | None = None,
        status: str | None = None,
        company_id: str | None = None,
        search: str | None = None,
        sort: str = "created_desc",
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[OpportunityResponse], PaginationMeta]:
        filters = [CRMOpportunity.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMOpportunity.workspace_id == workspace_id)
        if stage:
            filters.append(CRMOpportunity.stage == stage)
        if status:
            filters.append(CRMOpportunity.status == status)
        if company_id:
            filters.append(CRMOpportunity.company_id == company_id)
        if search:
            filters.append(CRMOpportunity.title.ilike(f"%{search.strip()}%"))

        total = int(
            (await db.execute(select(func.count(CRMOpportunity.id)).where(*filters))).scalar_one()
        )
        order_col = (
            CRMOpportunity.amount.desc()
            if sort == "amount_desc"
            else CRMOpportunity.expected_close_date.asc()
            if sort == "close_asc"
            else CRMOpportunity.created_at.desc()
        )
        rows = list(
            (
                await db.execute(
                    select(CRMOpportunity)
                    .where(*filters)
                    .order_by(order_col)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
        return [_opp_to_resp(r) for r in rows], pagination

    @classmethod
    async def create_opportunity(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: OpportunityCreateRequest,
        execution_mode: str,
    ) -> OpportunityResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        if payload.company_id:
            await cls._get_org_company(
                db, organization_id=ctx.organization_id, company_id=payload.company_id
            )
        if payload.contact_id:
            await cls._get_org_contact(
                db, organization_id=ctx.organization_id, contact_id=payload.contact_id
            )
        owner_id = payload.owner_user_id or ctx.user_id
        await cls._validate_owner(db, organization_id=ctx.organization_id, owner_user_id=owner_id)

        if payload.stage in (OpportunityStage.CLOSED_WON, OpportunityStage.CLOSED_LOST):
            raise ValidationDomainError(
                "New opportunities must start in an open pipeline stage before closing."
            )

        opp = CRMOpportunity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            title=payload.title.strip(),
            company_id=payload.company_id,
            contact_id=payload.contact_id,
            stage=payload.stage.value,
            status=OpportunityStatus.OPEN.value,
            amount=payload.amount,
            currency=payload.currency.upper(),
            probability=payload.probability,
            expected_close_date=payload.expected_close_date,
            owner_user_id=owner_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(opp)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=opp.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_OPPORTUNITY_CREATED",
                resource_type="crm_opportunity",
                resource_id=opp.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "stage": opp.stage,
                    "amount": f"{Decimal(opp.amount):.2f}",
                    "currency": opp.currency,
                },
            )
            await db.commit()
            await db.refresh(opp)
        return _opp_to_resp(opp)

    @classmethod
    async def get_opportunity(
        cls, db: AsyncSession, *, organization_id: str, opportunity_id: str
    ) -> OpportunityResponse:
        return _opp_to_resp(
            await cls._get_org_opportunity(
                db, organization_id=organization_id, opportunity_id=opportunity_id
            )
        )

    @classmethod
    async def update_opportunity(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        opportunity_id: str,
        payload: OpportunityUpdateRequest,
        execution_mode: str,
    ) -> OpportunityResponse:
        opp = await cls._get_org_opportunity(
            db, organization_id=ctx.organization_id, opportunity_id=opportunity_id
        )
        if opp.status == OpportunityStatus.ARCHIVED.value:
            raise ConflictError("Archived opportunities cannot be modified.")
        if payload.company_id is not None:
            await cls._get_org_company(
                db, organization_id=ctx.organization_id, company_id=payload.company_id
            )
            opp.company_id = payload.company_id
        if payload.contact_id is not None:
            await cls._get_org_contact(
                db, organization_id=ctx.organization_id, contact_id=payload.contact_id
            )
            opp.contact_id = payload.contact_id
        if payload.owner_user_id is not None:
            await cls._validate_owner(
                db, organization_id=ctx.organization_id, owner_user_id=payload.owner_user_id
            )
            opp.owner_user_id = payload.owner_user_id
        if payload.title is not None:
            opp.title = payload.title.strip()
        if payload.amount is not None:
            opp.amount = payload.amount
        if payload.currency is not None:
            opp.currency = payload.currency.upper()
        if payload.probability is not None:
            opp.probability = payload.probability
        if payload.expected_close_date is not None:
            opp.expected_close_date = payload.expected_close_date

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=opp.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_OPPORTUNITY_UPDATED",
                resource_type="crm_opportunity",
                resource_id=opp.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"amount": f"{Decimal(opp.amount):.2f}", "currency": opp.currency},
            )
            await db.commit()
            await db.refresh(opp)
        return _opp_to_resp(opp)

    @classmethod
    async def transition_opportunity_stage(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        opportunity_id: str,
        payload: OpportunityStageTransitionRequest,
        execution_mode: str,
    ) -> OpportunityResponse:
        opp = await cls._get_org_opportunity(
            db, organization_id=ctx.organization_id, opportunity_id=opportunity_id
        )
        if opp.status == OpportunityStatus.ARCHIVED.value:
            raise ConflictError("Archived opportunities cannot change stage.")
        current_stage = OpportunityStage(opp.stage)
        if payload.stage not in ALLOWED_STAGE_TRANSITIONS[current_stage]:
            raise ConflictError(
                f"Invalid pipeline transition from {current_stage.value} to {payload.stage.value}."
            )

        old_stage = opp.stage
        opp.stage = payload.stage.value
        if payload.stage == OpportunityStage.CLOSED_WON:
            opp.status = OpportunityStatus.WON.value
            opp.probability = 100
            opp.closed_at = utcnow()
        elif payload.stage == OpportunityStage.CLOSED_LOST:
            opp.status = OpportunityStatus.LOST.value
            opp.probability = 0
            opp.closed_at = utcnow()
            opp.loss_reason = payload.loss_reason.strip() if payload.loss_reason else None

        activity = CRMActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=opp.workspace_id,
            entity_type=CRMEntityType.OPPORTUNITY.value,
            entity_id=opp.id,
            activity_type=ActivityType.STAGE_CHANGE.value,
            subject=f"Stage changed: {old_stage} -> {opp.stage}",
            body=payload.loss_reason or "",
            actor_user_id=ctx.user_id,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(activity)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=opp.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_OPPORTUNITY_STAGE_CHANGED",
                resource_type="crm_opportunity",
                resource_id=opp.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"from_stage": old_stage, "to_stage": opp.stage, "status": opp.status},
            )
            await db.commit()
            await db.refresh(opp)
        return _opp_to_resp(opp)

    @classmethod
    async def archive_opportunity(
        cls, db: AsyncSession, *, ctx: AuthContext, opportunity_id: str, execution_mode: str
    ) -> OpportunityResponse:
        opp = await cls._get_org_opportunity(
            db, organization_id=ctx.organization_id, opportunity_id=opportunity_id
        )
        opp.status = OpportunityStatus.ARCHIVED.value
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=opp.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_OPPORTUNITY_ARCHIVED",
                resource_type="crm_opportunity",
                resource_id=opp.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
            )
            await db.commit()
            await db.refresh(opp)
        return _opp_to_resp(opp)

    @staticmethod
    async def get_pipeline_summary(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None = None
    ) -> list[dict[str, object]]:
        filters = [
            CRMOpportunity.organization_id == organization_id,
            CRMOpportunity.status != OpportunityStatus.ARCHIVED.value,
        ]
        if workspace_id:
            filters.append(CRMOpportunity.workspace_id == workspace_id)

        rows = (
            await db.execute(
                select(
                    CRMOpportunity.stage,
                    func.count(CRMOpportunity.id),
                    func.coalesce(func.sum(CRMOpportunity.amount), 0),
                )
                .where(*filters)
                .group_by(CRMOpportunity.stage)
            )
        ).all()
        by_stage = {r[0]: (int(r[1]), Decimal(str(r[2]))) for r in rows}
        return [
            {
                "stage": stage.value,
                "count": by_stage.get(stage.value, (0, Decimal("0.00")))[0],
                "total_value": f"{by_stage.get(stage.value, (0, Decimal('0.00')))[1]:.2f}",
                "allowed_next_stages": sorted(s.value for s in ALLOWED_STAGE_TRANSITIONS[stage]),
            }
            for stage in OpportunityStage
        ]

    # ---------------- ACTIVITIES ----------------

    @classmethod
    async def _verify_crm_entity_exists(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        entity_type: CRMEntityType,
        entity_id: str,
    ) -> None:
        if entity_type == CRMEntityType.COMPANY:
            await cls._get_org_company(db, organization_id=organization_id, company_id=entity_id)
        elif entity_type == CRMEntityType.CONTACT:
            await cls._get_org_contact(db, organization_id=organization_id, contact_id=entity_id)
        elif entity_type == CRMEntityType.LEAD:
            await cls._get_org_lead(db, organization_id=organization_id, lead_id=entity_id)
        elif entity_type == CRMEntityType.OPPORTUNITY:
            await cls._get_org_opportunity(
                db, organization_id=organization_id, opportunity_id=entity_id
            )

    @classmethod
    async def create_activity(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ActivityCreateRequest,
        execution_mode: str,
    ) -> ActivityResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        await cls._verify_crm_entity_exists(
            db,
            organization_id=ctx.organization_id,
            entity_type=payload.entity_type,
            entity_id=payload.entity_id,
        )
        act = CRMActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            entity_type=payload.entity_type.value,
            entity_id=payload.entity_id,
            activity_type=payload.activity_type.value,
            subject=payload.subject.strip(),
            body=payload.body.strip(),
            due_at=payload.due_at,
            actor_user_id=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(act)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=act.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="CRM_ACTIVITY_CREATED",
                resource_type="crm_activity",
                resource_id=act.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"entity_type": act.entity_type, "entity_id": act.entity_id},
            )
            await db.commit()
            await db.refresh(act)
        return _activity_to_resp(act)

    @staticmethod
    async def list_activities(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        limit: int = 50,
    ) -> list[ActivityResponse]:
        filters = [CRMActivity.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMActivity.workspace_id == workspace_id)
        if entity_type:
            filters.append(CRMActivity.entity_type == entity_type)
        if entity_id:
            filters.append(CRMActivity.entity_id == entity_id)
        rows = list(
            (
                await db.execute(
                    select(CRMActivity)
                    .where(*filters)
                    .order_by(CRMActivity.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [_activity_to_resp(r) for r in rows]
