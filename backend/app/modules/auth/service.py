"""Authentication, RBAC, and Tenant membership business logic."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
import smtplib
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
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
    Permission,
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
    AccountTier,
    AuthProviderType,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    PasswordResetToken,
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
    PasswordResetConfirmPayload,
    PasswordResetConfirmResponse,
    PasswordResetRequestPayload,
    PasswordResetRequestResponse,
    PasswordResetStatusResponse,
    RegisterRequest,
    TokenPairResponse,
)

logger = logging.getLogger("nexora.auth")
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
        db: AsyncSession,
        *,
        user: User,
        active_org_id: str,
        settings: Settings | None = None,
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

        account_tier = getattr(user, "account_tier", AccountTier.STANDARD.value) or AccountTier.STANDARD.value
        owner_emails = settings.owner_emails_set if settings is not None else frozenset()
        is_explicit_owner = (
            bool(user.is_super_admin)
            or active_role == RoleName.SUPER_ADMIN
            or account_tier == AccountTier.OWNER.value
            or (user.email.strip().lower() in owner_emails)
        )
        is_local_dev_owner = (
            settings is not None
            and settings.app_env == "development"
            and not settings.beta_mode_enabled
            and account_tier != AccountTier.BETA.value
            and active_role == RoleName.TENANT_ADMIN
        )
        is_platform_owner = is_explicit_owner or is_local_dev_owner
        effective_tier = AccountTier.OWNER.value if is_platform_owner else account_tier
        is_beta_user = not is_platform_owner and effective_tier == AccountTier.BETA.value
        role_perms = frozenset(Permission) if is_platform_owner else get_permissions_for_role(active_role)
        perms = sorted(p.value for p in role_perms)
        return AuthMeResponse(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            status=user.status,
            account_tier=effective_tier,
            auth_provider=getattr(user, "auth_provider", AuthProviderType.PASSWORD.value)
            or AuthProviderType.PASSWORD.value,
            email_verified=bool(getattr(user, "email_verified", False)),
            is_platform_owner=is_platform_owner,
            is_beta_user=is_beta_user,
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

        is_owner_email = email in settings.owner_emails_set
        if settings.beta_mode_enabled and not is_owner_email:
            from app.modules.beta_controls.service import BetaControlsService

            await BetaControlsService.enforce_beta_signup_capacity(db)

        assigned_tier = (
            AccountTier.OWNER.value
            if is_owner_email
            else (AccountTier.BETA.value if settings.beta_mode_enabled else AccountTier.STANDARD.value)
        )
        assigned_role = RoleName.SUPER_ADMIN.value if is_owner_email else RoleName.TENANT_ADMIN.value

        org = Organization(
            id=new_uuid(),
            name=payload.organization_name.strip(),
            slug=slug,
            status=OrganizationStatus.ACTIVE.value,
        )
        user = User(
            id=new_uuid(),
            email=email,
            full_name=(payload.full_name or "").strip(),
            password_hash=hash_password(payload.password),
            status=UserStatus.ACTIVE.value,
            is_super_admin=is_owner_email,
            account_tier=assigned_tier,
            auth_provider=AuthProviderType.PASSWORD.value,
            email_verified=False,
            last_active_at=utcnow(),
        )
        membership = OrganizationMembership(
            id=new_uuid(),
            organization_id=org.id,
            user_id=user.id,
            role=assigned_role,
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

        try:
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
        except IntegrityError as exc:
            await db.rollback()
            raise ConflictError("An account with this email already exists.") from exc
        except Exception:
            await db.rollback()
            raise

        me = await cls._build_me_response(
            db, user=user, active_org_id=org.id, settings=settings
        )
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
            raise UnauthorizedError(
                "This account is disabled or locked. Contact your organization administrator."
            )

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
        user.last_active_at = utcnow()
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

        me = await cls._build_me_response(
            db, user=user, active_org_id=org.id, settings=settings
        )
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
            user.last_active_at = utcnow()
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
    async def get_me(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings | None = None,
    ) -> AuthMeResponse:
        user = await db.get(User, ctx.user_id)
        if user is None:
            raise UnauthorizedError("User not found.")
        return await cls._build_me_response(
            db, user=user, active_org_id=ctx.organization_id, settings=settings
        )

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

    @staticmethod
    def get_password_reset_status(settings: Settings) -> PasswordResetStatusResponse:
        configured = settings.smtp_configured
        return PasswordResetStatusResponse(
            smtp_configured=configured,
            delivery_mode="SMTP_CONFIGURED" if configured else "SMTP_NOT_CONFIGURED",
            token_ttl_minutes=settings.password_reset_token_expire_minutes,
            verification_status="CONFIGURED_UNVERIFIED" if configured else "NOT_TESTED",
            required_env_vars=[
                "SMTP_HOST",
                "SMTP_PORT",
                "SMTP_USERNAME",
                "SMTP_PASSWORD",
                "SMTP_FROM_EMAIL",
            ],
        )

    @staticmethod
    def _send_password_reset_email_sync(
        *,
        settings: Settings,
        recipient_email: str,
        reset_link: str,
        ttl_minutes: int,
    ) -> None:
        msg = EmailMessage()
        msg["Subject"] = "NEXORA — Password Reset Request"
        msg["From"] = settings.smtp_from_email.strip()
        msg["To"] = recipient_email
        msg.set_content(
            "A password reset was requested for your NEXORA account.\n\n"
            f"Reset link (single-use, expires in {ttl_minutes} minutes):\n"
            f"{reset_link}\n\n"
            "If you did not request this reset, you can safely ignore this message."
        )
        with smtplib.SMTP(settings.smtp_host.strip(), settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username.strip():
                smtp.login(settings.smtp_username.strip(), settings.smtp_password)
            smtp.send_message(msg)

    @classmethod
    async def create_password_reset_token(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        user: User,
        request_id: str,
        requested_ip: str | None = None,
    ) -> tuple[str, PasswordResetToken]:
        """Create a single-use CSPRNG reset token, persisting ONLY its SHA-256 hash."""
        now = utcnow()
        prior_tokens = list(
            (
                await db.execute(
                    select(PasswordResetToken).where(
                        PasswordResetToken.user_id == user.id,
                        PasswordResetToken.used_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        for prior in prior_tokens:
            prior.used_at = now

        raw_token = secrets.token_urlsafe(32)
        record = PasswordResetToken(
            id=new_uuid(),
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.password_reset_token_expire_minutes),
            used_at=None,
            requested_ip=(requested_ip or "")[:64] or None,
        )
        db.add(record)

        first_membership = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).scalars().first()
        if first_membership is not None:
            async with AuditService.org_chain_guard(first_membership.organization_id):
                await db.flush()
                await AuditService.append_event(
                    db,
                    organization_id=first_membership.organization_id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="AUTH_PASSWORD_RESET_REQUESTED",
                    resource_type="password_reset_token",
                    resource_id=record.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"smtp_configured": settings.smtp_configured},
                )
                await db.commit()
        else:
            await db.commit()
        return raw_token, record

    @classmethod
    async def request_password_reset(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        payload: PasswordResetRequestPayload,
        request_id: str,
        requested_ip: str | None = None,
    ) -> PasswordResetRequestResponse:
        """Non-enumerating password reset request. Never fakes email delivery."""
        email = _normalize_email(payload.email)
        user = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

        smtp_ready = settings.smtp_configured
        delivery_status = "SMTP_NOT_CONFIGURED" if not smtp_ready else "SENT"

        if user is not None and user.status == UserStatus.ACTIVE.value:
            raw_token, _ = await cls.create_password_reset_token(
                db,
                settings=settings,
                user=user,
                request_id=request_id,
                requested_ip=requested_ip,
            )
            if smtp_ready:
                reset_base = settings.frontend_base_url.rstrip("/")
                reset_link = f"{reset_base}/reset-password?token={raw_token}"
                try:
                    await asyncio.to_thread(
                        cls._send_password_reset_email_sync,
                        settings=settings,
                        recipient_email=user.email,
                        reset_link=reset_link,
                        ttl_minutes=settings.password_reset_token_expire_minutes,
                    )
                except Exception:  # noqa: BLE001
                    logger.warning(
                        "SMTP password reset delivery failed",
                        extra={"extra_data": {"request_id": request_id}},
                    )
                    delivery_status = "SMTP_DELIVERY_FAILED"

        if not smtp_ready:
            msg = (
                "If an active account matches this email, a single-use reset token was generated. "
                "Automatic email delivery is not configured on this server (SMTP_HOST and "
                "SMTP_FROM_EMAIL must be configured to send real reset emails)."
            )
        elif delivery_status == "SMTP_DELIVERY_FAILED":
            msg = (
                "If an active account matches this email, the reset request was recorded, "
                "but the server could not deliver the email via SMTP. Contact your administrator."
            )
        else:
            msg = (
                "If an active account matches this email, password reset instructions have been sent."
            )

        return PasswordResetRequestResponse(
            accepted=True,
            email_delivery_status=delivery_status,
            smtp_configured=smtp_ready,
            token_ttl_minutes=settings.password_reset_token_expire_minutes,
            message=msg,
        )

    @classmethod
    async def confirm_password_reset(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        payload: PasswordResetConfirmPayload,
        request_id: str,
    ) -> PasswordResetConfirmResponse:
        """Consume a single-use reset token, update Argon2id hash, and revoke all refresh sessions."""
        digest = hash_token(payload.token.strip())
        record = (
            await db.execute(
                select(PasswordResetToken).where(PasswordResetToken.token_hash == digest)
            )
        ).scalar_one_or_none()
        if record is None:
            raise ValidationDomainError("Invalid or expired password reset token.")

        if record.used_at is not None:
            raise ValidationDomainError(
                "This password reset link has already been used. Please request a new one."
            )

        now = utcnow()
        if _ensure_aware_utc(record.expires_at) <= now:
            raise ValidationDomainError(
                "This password reset link has expired. Please request a new one."
            )

        user = (
            await db.execute(select(User).where(User.id == record.user_id))
        ).scalar_one_or_none()
        if user is None or user.status != UserStatus.ACTIVE.value:
            raise UnauthorizedError(
                "This account is disabled or unavailable. Contact your organization administrator."
            )

        user.password_hash = hash_password(payload.new_password)
        if user.auth_provider == AuthProviderType.GOOGLE.value:
            user.auth_provider = AuthProviderType.HYBRID.value
        record.used_at = now

        # Revoke ALL active refresh sessions for this user across every organization
        active_tokens = list(
            (
                await db.execute(
                    select(RefreshToken).where(
                        RefreshToken.user_id == user.id,
                        RefreshToken.revoked_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        for tok in active_tokens:
            tok.revoked_at = now

        first_membership = (
            await db.execute(
                select(OrganizationMembership).where(
                    OrganizationMembership.user_id == user.id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).scalars().first()
        try:
            if first_membership is not None:
                async with AuditService.org_chain_guard(first_membership.organization_id):
                    await db.flush()
                    await AuditService.append_event(
                        db,
                        organization_id=first_membership.organization_id,
                        actor_user_id=user.id,
                        actor_email=user.email,
                        action="AUTH_PASSWORD_RESET_COMPLETED",
                        resource_type="user",
                        resource_id=user.id,
                        outcome=AuditOutcome.SUCCESS,
                        request_id=request_id,
                        execution_mode=settings.default_execution_mode,
                        metadata={"revoked_sessions": len(active_tokens)},
                    )
                    await db.commit()
            else:
                await db.commit()
        except Exception:
            await db.rollback()
            raise

        return PasswordResetConfirmResponse(
            reset_completed=True,
            revoked_sessions=len(active_tokens),
            message="Your password has been updated and all previous sessions have been signed out.",
        )
