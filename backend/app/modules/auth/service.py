"""Authentication, RBAC, and Tenant membership business logic."""

from __future__ import annotations

import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.rbac import (
    ROLE_PERMISSIONS,
    AuthContext,
    RoleName,
    get_permissions_for_role,
)
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import (
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    RefreshToken,
    User,
    UserStatus,
)
from app.modules.auth.schemas import (
    AuthMeResponse,
    AuthSessionResponse,
    LoginRequest,
    OrganizationSummary,
    OrgMemberCreateRequest,
    OrgMemberResponse,
    OrgMemberUpdateRequest,
    RegisterRequest,
    TokenPairResponse,
)
from app.modules.workspaces.models import (
    Workspace,
    WorkspaceAccessLevel,
    WorkspaceActivity,
    WorkspaceMember,
    WorkspaceStatus,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug[:100] or "org"


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[1]:
        raise ValidationDomainError("A valid email address is required.")
    return cleaned


def _ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class AuthService:
    """Handles registration, login, rotating refresh tokens, logout, and org members."""

    @staticmethod
    async def _build_me_response(
        db: AsyncSession, *, user: User, active_org_id: str
    ) -> AuthMeResponse:
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                Organization.status == OrganizationStatus.ACTIVE.value,
            )
            .order_by(Organization.created_at.asc())
        )
        rows = list((await db.execute(stmt)).all())
        if not rows:
            raise ForbiddenError("User does not belong to any active organization.")

        orgs: list[OrganizationSummary] = []
        active_org: OrganizationSummary | None = None
        active_role = RoleName.VIEWER
        for membership, org in rows:
            summary = OrganizationSummary(
                id=org.id,
                name=org.name,
                slug=org.slug,
                role=membership.role,
                status=org.status,
            )
            orgs.append(summary)
            if org.id == active_org_id:
                active_org = summary
                active_role = RoleName(membership.role)

        if active_org is None:
            raise ForbiddenError("Active organization membership not found.")

        perms = sorted(p.value for p in get_permissions_for_role(active_role))
        return AuthMeResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            status=user.status,
            active_organization=active_org,
            organizations=orgs,
            permissions=perms,
        )

    @staticmethod
    async def _issue_tokens(
        db: AsyncSession,
        *,
        settings: Settings,
        user: User,
        organization_id: str,
        role: str,
        family_id: str | None = None,
    ) -> tuple[TokenPairResponse, RefreshToken]:
        access_token = create_access_token(
            user_id=user.id,
            organization_id=organization_id,
            role=role,
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
            expires_minutes=settings.jwt_access_token_expire_minutes,
        )
        raw_refresh = generate_refresh_token()
        refresh_record = RefreshToken(
            id=new_uuid(),
            user_id=user.id,
            organization_id=organization_id,
            family_id=family_id or new_uuid(),
            token_hash=hash_token(raw_refresh),
            expires_at=utcnow() + timedelta(days=settings.jwt_refresh_token_expire_days),
        )
        db.add(refresh_record)
        await db.flush()
        return (
            TokenPairResponse(
                access_token=access_token,
                refresh_token=raw_refresh,
                expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
            ),
            refresh_record,
        )

    @classmethod
    async def register(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        payload: RegisterRequest,
        request_id: str,
    ) -> AuthSessionResponse:
        email = _normalize_email(payload.email)
        existing = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        base_slug = _slugify(payload.organization_name)
        slug = base_slug
        slug_exists = (
            await db.execute(select(Organization.id).where(Organization.slug == slug))
        ).scalar_one_or_none()
        if slug_exists is not None:
            slug = f"{base_slug}-{secrets.token_hex(3)}"

        org = Organization(
            id=new_uuid(),
            name=payload.organization_name.strip(),
            slug=slug,
            status=OrganizationStatus.ACTIVE.value,
        )
        user = User(
            id=new_uuid(),
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
            status=UserStatus.ACTIVE.value,
        )
        membership = OrganizationMembership(
            id=new_uuid(),
            organization_id=org.id,
            user_id=user.id,
            role=RoleName.TENANT_ADMIN.value,
            status=MembershipStatus.ACTIVE.value,
        )
        default_ws = Workspace(
            id=new_uuid(),
            organization_id=org.id,
            name="General Workspace",
            slug="general",
            description="Default operational workspace for agents, workflows, and vault bindings.",
            status=WorkspaceStatus.ACTIVE.value,
            settings_json={"default_execution_mode": settings.default_execution_mode},
            created_by=user.id,
        )
        ws_member = WorkspaceMember(
            id=new_uuid(),
            workspace_id=default_ws.id,
            organization_id=org.id,
            user_id=user.id,
            access_level=WorkspaceAccessLevel.ADMIN.value,
        )
        ws_activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=default_ws.id,
            organization_id=org.id,
            actor_user_id=user.id,
            action="WORKSPACE_CREATED",
            summary="Default workspace initialized during organization onboarding.",
            metadata_json={"workspace_slug": default_ws.slug},
        )

        async with AuditService.org_chain_guard(org.id):
            db.add_all([org, user])
            await db.flush()
            db.add_all([membership, default_ws])
            await db.flush()
            db.add_all([ws_member, ws_activity])
            await db.flush()
            tokens, _ = await cls._issue_tokens(
                db,
                settings=settings,
                user=user,
                organization_id=org.id,
                role=membership.role,
            )
            await AuditService.append_event(
                db,
                organization_id=org.id,
                workspace_id=default_ws.id,
                actor_user_id=user.id,
                actor_email=user.email,
                action="AUTH_REGISTER",
                resource_type="user",
                resource_id=user.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"organization_slug": org.slug, "role": membership.role},
            )
            await db.commit()

        me = await cls._build_me_response(db, user=user, active_org_id=org.id)
        return AuthSessionResponse(tokens=tokens, user=me)

    @classmethod
    async def login(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        payload: LoginRequest,
        request_id: str,
    ) -> AuthSessionResponse:
        email = payload.email.strip().lower()
        user = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

        if user is None or not verify_password(payload.password, user.password_hash):
            if user is not None:
                first_membership = (
                    await db.execute(
                        select(OrganizationMembership).where(
                            OrganizationMembership.user_id == user.id
                        )
                    )
                ).scalars().first()
                if first_membership is not None:
                    await AuditService.record_and_commit(
                        db,
                        organization_id=first_membership.organization_id,
                        actor_user_id=user.id,
                        actor_email=user.email,
                        action="AUTH_LOGIN",
                        resource_type="user",
                        resource_id=user.id,
                        outcome=AuditOutcome.FAILURE,
                        request_id=request_id,
                        execution_mode=settings.default_execution_mode,
                        metadata={"reason": "invalid_password"},
                    )
            raise UnauthorizedError("Invalid email or password.")

        if user.status != UserStatus.ACTIVE.value:
            raise UnauthorizedError("Account is disabled or locked.")

        mem_stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, Organization.id == OrganizationMembership.organization_id)
            .where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                Organization.status == OrganizationStatus.ACTIVE.value,
            )
            .order_by(Organization.created_at.asc())
        )
        if payload.organization_id:
            mem_stmt = mem_stmt.where(
                OrganizationMembership.organization_id == payload.organization_id
            )
        row = (await db.execute(mem_stmt)).first()
        if row is None:
            raise ForbiddenError("No active organization membership found for this account.")

        membership, org = row
        async with AuditService.org_chain_guard(org.id):
            tokens, _ = await cls._issue_tokens(
                db,
                settings=settings,
                user=user,
                organization_id=org.id,
                role=membership.role,
            )
            await AuditService.append_event(
                db,
                organization_id=org.id,
                actor_user_id=user.id,
                actor_email=user.email,
                action="AUTH_LOGIN",
                resource_type="user",
                resource_id=user.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"role": membership.role},
            )
            await db.commit()

        me = await cls._build_me_response(db, user=user, active_org_id=org.id)
        return AuthSessionResponse(tokens=tokens, user=me)

    @classmethod
    async def refresh(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        raw_refresh_token: str,
        request_id: str,
    ) -> TokenPairResponse:
        digest = hash_token(raw_refresh_token)
        stored = (
            await db.execute(select(RefreshToken).where(RefreshToken.token_hash == digest))
        ).scalar_one_or_none()
        if stored is None:
            raise UnauthorizedError("Invalid refresh token.")

        if stored.revoked_at is not None:
            # Replay detection: revoke the entire token family immediately!
            async with AuditService.org_chain_guard(stored.organization_id):
                family_tokens = list(
                    (
                        await db.execute(
                            select(RefreshToken).where(
                                RefreshToken.family_id == stored.family_id,
                                RefreshToken.revoked_at.is_(None),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                now = utcnow()
                for tok in family_tokens:
                    tok.revoked_at = now
                await AuditService.append_event(
                    db,
                    organization_id=stored.organization_id,
                    actor_user_id=stored.user_id,
                    action="AUTH_TOKEN_REPLAY_DETECTED",
                    resource_type="refresh_token_family",
                    resource_id=stored.family_id,
                    outcome=AuditOutcome.DENIED,
                    request_id=request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"revoked_family_count": len(family_tokens)},
                )
                await db.commit()
            raise UnauthorizedError("Refresh token reuse detected; session family revoked.")

        if _ensure_aware_utc(stored.expires_at) <= utcnow():
            stored.revoked_at = utcnow()
            await db.commit()
            raise UnauthorizedError("Refresh token has expired.")

        user = await db.get(User, stored.user_id)
        if user is None or user.status != UserStatus.ACTIVE.value:
            raise UnauthorizedError("User account is inactive.")

        membership = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == stored.user_id,
                    OrganizationMembership.organization_id == stored.organization_id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).scalar_one_or_none()
        if membership is None:
            raise ForbiddenError("Organization membership is no longer active.")

        async with AuditService.org_chain_guard(stored.organization_id):
            new_tokens, new_record = await cls._issue_tokens(
                db,
                settings=settings,
                user=user,
                organization_id=stored.organization_id,
                role=membership.role,
                family_id=stored.family_id,
            )
            stored.revoked_at = utcnow()
            stored.replaced_by_token_id = new_record.id
            await AuditService.append_event(
                db,
                organization_id=stored.organization_id,
                actor_user_id=user.id,
                actor_email=user.email,
                action="AUTH_TOKEN_REFRESH",
                resource_type="refresh_token",
                resource_id=new_record.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"family_id": stored.family_id},
            )
            await db.commit()

        return new_tokens

    @classmethod
    async def logout(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        raw_refresh_token: str | None,
        execution_mode: str,
    ) -> dict[str, int]:
        revoked_count = 0
        now = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            if raw_refresh_token:
                digest = hash_token(raw_refresh_token)
                stored = (
                    await db.execute(
                        select(RefreshToken).where(
                            RefreshToken.token_hash == digest,
                            RefreshToken.user_id == ctx.user_id,
                            RefreshToken.organization_id == ctx.organization_id,
                        )
                    )
                ).scalar_one_or_none()
                if stored is not None:
                    family_tokens = list(
                        (
                            await db.execute(
                                select(RefreshToken).where(
                                    RefreshToken.family_id == stored.family_id,
                                    RefreshToken.revoked_at.is_(None),
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for tok in family_tokens:
                        tok.revoked_at = now
                        revoked_count += 1
            else:
                active_tokens = list(
                    (
                        await db.execute(
                            select(RefreshToken).where(
                                RefreshToken.user_id == ctx.user_id,
                                RefreshToken.organization_id == ctx.organization_id,
                                RefreshToken.revoked_at.is_(None),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for tok in active_tokens:
                    tok.revoked_at = now
                    revoked_count += 1

            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="AUTH_LOGOUT",
                resource_type="session",
                resource_id=ctx.user_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"revoked_tokens": revoked_count},
            )
            await db.commit()

        return {"revoked_tokens": revoked_count}

    @classmethod
    async def get_me(cls, db: AsyncSession, *, ctx: AuthContext) -> AuthMeResponse:
        user = await db.get(User, ctx.user_id)
        if user is None:
            raise UnauthorizedError("User not found.")
        return await cls._build_me_response(db, user=user, active_org_id=ctx.organization_id)

    @staticmethod
    async def list_org_members(db: AsyncSession, *, organization_id: str) -> list[OrgMemberResponse]:
        stmt = (
            select(OrganizationMembership, User)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(OrganizationMembership.organization_id == organization_id)
            .order_by(OrganizationMembership.created_at.asc())
        )
        rows = list((await db.execute(stmt)).all())
        return [
            OrgMemberResponse(
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                user_status=user.status,
                role=membership.role,
                membership_status=membership.status,
                joined_at=membership.created_at,
            )
            for membership, user in rows
        ]

    @staticmethod
    async def add_org_member(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: OrgMemberCreateRequest,
        execution_mode: str,
    ) -> OrgMemberResponse:
        email = _normalize_email(payload.email)
        if payload.role == RoleName.SUPER_ADMIN and not ctx.is_super_admin:
            raise ForbiddenError("Only platform super-admins may assign SUPER_ADMIN.")

        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            if not payload.password:
                raise ValidationDomainError(
                    "Password is required when creating a brand new user account."
                )
            user = User(
                id=new_uuid(),
                email=email,
                full_name=payload.full_name.strip(),
                password_hash=hash_password(payload.password),
                status=UserStatus.ACTIVE.value,
            )
            db.add(user)
            await db.flush()
        else:
            existing_membership = (
                await db.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.organization_id == ctx.organization_id,
                        OrganizationMembership.user_id == user.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_membership is not None:
                raise ConflictError("User is already a member of this organization.")

        membership = OrganizationMembership(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            user_id=user.id,
            role=payload.role.value,
            status=MembershipStatus.ACTIVE.value,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(membership)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="ORG_MEMBER_ADDED",
                resource_type="organization_membership",
                resource_id=membership.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"target_email": user.email, "role": membership.role},
            )
            await db.commit()

        return OrgMemberResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            user_status=user.status,
            role=membership.role,
            membership_status=membership.status,
            joined_at=membership.created_at,
        )

    @staticmethod
    async def update_org_member(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        target_user_id: str,
        payload: OrgMemberUpdateRequest,
        execution_mode: str,
    ) -> OrgMemberResponse:
        stmt = (
            select(OrganizationMembership, User)
            .join(User, User.id == OrganizationMembership.user_id)
            .where(
                OrganizationMembership.organization_id == ctx.organization_id,
                OrganizationMembership.user_id == target_user_id,
            )
        )
        row = (await db.execute(stmt)).first()
        if row is None:
            raise NotFoundError("Organization member was not found.")
        membership, user = row

        if payload.role == RoleName.SUPER_ADMIN and not ctx.is_super_admin:
            raise ForbiddenError("Only platform super-admins may assign SUPER_ADMIN.")

        is_currently_admin = (
            membership.role == RoleName.TENANT_ADMIN.value
            and membership.status == MembershipStatus.ACTIVE.value
        )
        will_lose_admin = (
            (payload.role is not None and payload.role != RoleName.TENANT_ADMIN)
            or (payload.status is not None and payload.status != MembershipStatus.ACTIVE)
        )
        if is_currently_admin and will_lose_admin:
            active_admins = int(
                (
                    await db.execute(
                        select(func.count(OrganizationMembership.id)).where(
                            OrganizationMembership.organization_id == ctx.organization_id,
                            OrganizationMembership.role == RoleName.TENANT_ADMIN.value,
                            OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                        )
                    )
                ).scalar_one()
            )
            if active_admins <= 1:
                raise ConflictError("Cannot demote or disable the last active TENANT_ADMIN.")

        if payload.role is not None:
            membership.role = payload.role.value
        if payload.status is not None:
            membership.status = payload.status.value

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="ORG_MEMBER_UPDATED",
                resource_type="organization_membership",
                resource_id=membership.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "target_user_id": user.id,
                    "role": membership.role,
                    "status": membership.status,
                },
            )
            await db.commit()

        return OrgMemberResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            user_status=user.status,
            role=membership.role,
            membership_status=membership.status,
            joined_at=membership.created_at,
        )

    @staticmethod
    def list_role_definitions() -> list[dict[str, object]]:
        return [
            {
                "role": role.value,
                "permissions": sorted(perm.value for perm in perms),
            }
            for role, perms in ROLE_PERMISSIONS.items()
        ]
