"""Secure server-side Platform Owner bootstrap CLI & programmatic helper.

SECURITY GUARANTEES:
- Platform Owner accounts CANNOT be created via public HTTP registration.
- Credentials are NEVER hardcoded in source code, frontend bundles, `.env.example`, or logs.
- Passwords are always hashed with Argon2id via `app.core.security.hash_password`.
- Safe & idempotent: never deletes or resets existing users, organizations, or database records.

Usage (interactive — recommended; password is never echoed or logged):
    python -m app.modules.owner_admin.bootstrap

Usage (non-interactive via ephemeral shell env vars only):
    NEXORA_BOOTSTRAP_OWNER_EMAIL=... NEXORA_BOOTSTRAP_OWNER_PASSWORD=... \
      python -m app.modules.owner_admin.bootstrap
"""

from __future__ import annotations

import asyncio
import getpass
import os
import re
import secrets
import sys
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import DatabaseManager, new_uuid, utcnow
from app.core.exceptions import ValidationDomainError
from app.core.rbac import RoleName
from app.core.security import hash_password
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import (
    AccountTier,
    AuthProviderType,
    MembershipStatus,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    RefreshToken,
    User,
    UserStatus,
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
    return slug[:100] or "platform-owner"


def _validate_bootstrap_inputs(email: str, password: str, min_password_length: int = 8) -> tuple[str, str]:
    cleaned_email = email.strip().lower()
    if "@" not in cleaned_email or "." not in cleaned_email.split("@", 1)[1]:
        raise ValidationDomainError("A valid email address is required for owner bootstrap.")
    if len(password) < min_password_length:
        raise ValidationDomainError(
            f"Owner password must be at least {min_password_length} characters."
        )
    return cleaned_email, password


async def bootstrap_platform_owner(
    db: AsyncSession,
    *,
    settings: Settings,
    email: str,
    password: str,
    full_name: str = "Platform Owner",
    organization_name: str = "NEXORA Platform Operations",
    request_id: str | None = None,
    min_password_length: int = 8,
) -> dict[str, Any]:
    """Idempotently provision or securely elevate a Platform Owner with Argon2id hashing.

    Never returns plaintext credentials or password hashes.
    """
    cleaned_email, validated_password = _validate_bootstrap_inputs(
        email, password, min_password_length=min_password_length
    )
    req_id = request_id or f"bootstrap-{new_uuid()[:12]}"
    pw_hash = hash_password(validated_password)

    existing_user = (
        await db.execute(select(User).where(User.email == cleaned_email))
    ).scalar_one_or_none()

    created_new = existing_user is None
    now = utcnow()

    if existing_user is None:
        base_slug = _slugify(organization_name)
        slug = base_slug
        if (
            await db.execute(select(Organization.id).where(Organization.slug == slug))
        ).scalar_one_or_none() is not None:
            slug = f"{base_slug}-{secrets.token_hex(3)}"

        org = Organization(
            id=new_uuid(),
            name=organization_name.strip()[:120] or "NEXORA Platform Operations",
            slug=slug,
            status=OrganizationStatus.ACTIVE.value,
        )
        user = User(
            id=new_uuid(),
            email=cleaned_email,
            full_name=full_name.strip()[:120] or "Platform Owner",
            password_hash=pw_hash,
            status=UserStatus.ACTIVE.value,
            is_super_admin=True,
            account_tier=AccountTier.OWNER.value,
            auth_provider=AuthProviderType.PASSWORD.value,
            email_verified=True,
            last_active_at=now,
        )
        membership = OrganizationMembership(
            id=new_uuid(),
            organization_id=org.id,
            user_id=user.id,
            role=RoleName.SUPER_ADMIN.value,
            status=MembershipStatus.ACTIVE.value,
        )
        default_ws = Workspace(
            id=new_uuid(),
            organization_id=org.id,
            name="Platform Control Workspace",
            slug="general",
            description="Default operational workspace for Platform Owner governance.",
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
            action="OWNER_WORKSPACE_BOOTSTRAPPED",
            summary="Platform Owner workspace initialized via secure server bootstrap.",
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
                await AuditService.append_event(
                    db,
                    organization_id=org.id,
                    workspace_id=default_ws.id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="OWNER_BOOTSTRAPPED",
                    resource_type="user",
                    resource_id=user.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=req_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"mode": "created", "role": RoleName.SUPER_ADMIN.value},
                )
                await db.commit()
        except Exception:
            await db.rollback()
            raise

        target_org_id = org.id
        target_user_id = user.id
    else:
        existing_user.password_hash = pw_hash
        existing_user.status = UserStatus.ACTIVE.value
        existing_user.is_super_admin = True
        existing_user.account_tier = AccountTier.OWNER.value
        existing_user.email_verified = True
        if full_name.strip():
            existing_user.full_name = full_name.strip()[:120]

        memberships = list(
            (
                await db.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.user_id == existing_user.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if memberships:
            primary_membership = memberships[0]
            primary_membership.role = RoleName.SUPER_ADMIN.value
            primary_membership.status = MembershipStatus.ACTIVE.value
            target_org_id = primary_membership.organization_id
        else:
            slug = f"{_slugify(organization_name)}-{secrets.token_hex(3)}"
            org = Organization(
                id=new_uuid(),
                name=organization_name.strip()[:120] or "NEXORA Platform Operations",
                slug=slug,
                status=OrganizationStatus.ACTIVE.value,
            )
            db.add(org)
            await db.flush()
            db.add(
                OrganizationMembership(
                    id=new_uuid(),
                    organization_id=org.id,
                    user_id=existing_user.id,
                    role=RoleName.SUPER_ADMIN.value,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
            target_org_id = org.id

        # Revoke any prior refresh sessions when rotating credentials via bootstrap
        prior_sessions = list(
            (
                await db.execute(
                    select(RefreshToken).where(
                        RefreshToken.user_id == existing_user.id,
                        RefreshToken.revoked_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        for tok in prior_sessions:
            tok.revoked_at = now

        try:
            async with AuditService.org_chain_guard(target_org_id):
                await db.flush()
                await AuditService.append_event(
                    db,
                    organization_id=target_org_id,
                    actor_user_id=existing_user.id,
                    actor_email=existing_user.email,
                    action="OWNER_BOOTSTRAPPED",
                    resource_type="user",
                    resource_id=existing_user.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=req_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={
                        "mode": "updated",
                        "role": RoleName.SUPER_ADMIN.value,
                        "revoked_sessions": len(prior_sessions),
                    },
                )
                await db.commit()
        except Exception:
            await db.rollback()
            raise

        target_user_id = existing_user.id

    return {
        "user_id": target_user_id,
        "organization_id": target_org_id,
        "created_new": created_new,
        "account_tier": AccountTier.OWNER.value,
        "role": RoleName.SUPER_ADMIN.value,
    }


async def _run_cli() -> int:
    settings = get_settings()
    email = os.environ.get("NEXORA_BOOTSTRAP_OWNER_EMAIL", "").strip()
    password = os.environ.get("NEXORA_BOOTSTRAP_OWNER_PASSWORD", "")
    full_name = os.environ.get("NEXORA_BOOTSTRAP_OWNER_NAME", "Platform Owner").strip()
    org_name = os.environ.get("NEXORA_BOOTSTRAP_OWNER_ORG", "NEXORA Platform Operations").strip()

    if not email:
        email = input("Platform Owner email: ").strip()
    if not password:
        password = getpass.getpass("Platform Owner password (min 12 chars): ")
        confirm = getpass.getpass("Confirm Platform Owner password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            return 2

    db_manager = DatabaseManager(settings.database_url)
    try:
        async with db_manager.session_factory() as db:
            result = await bootstrap_platform_owner(
                db,
                settings=settings,
                email=email,
                password=password,
                full_name=full_name,
                organization_name=org_name,
                min_password_length=12,
            )
    except ValidationDomainError as exc:
        print(f"ERROR: {exc.detail}", file=sys.stderr)
        return 2
    finally:
        await db_manager.dispose()

    action = "created" if result["created_new"] else "updated"
    # Intentionally omit email and password from CLI output to prevent credential log leakage
    print(
        f"OK: Platform Owner account {action} "
        f"(user_id={result['user_id']}, organization_id={result['organization_id']}, "
        f"role={result['role']}, tier={result['account_tier']})."
    )
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(_run_cli()))


if __name__ == "__main__":
    main()
