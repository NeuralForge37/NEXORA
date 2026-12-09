"""Centralized RBAC definitions and FastAPI tenant-context dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import DatabaseManager, get_db_session
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.logging import request_id_ctx
from app.core.security import decode_access_token


class RoleName(StrEnum):
    """Canonical platform roles defined centrally."""

    SUPER_ADMIN = "SUPER_ADMIN"
    TENANT_ADMIN = "TENANT_ADMIN"
    OPS_MANAGER = "OPS_MANAGER"
    AI_ENGINEER = "AI_ENGINEER"
    AGENT_OPERATOR = "AGENT_OPERATOR"
    AUDITOR = "AUDITOR"
    VIEWER = "VIEWER"


class Permission(StrEnum):
    """Fine-grained resource:action permissions."""

    ORG_READ = "org:read"
    ORG_MANAGE = "org:manage"
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    RBAC_READ = "rbac:read"
    RBAC_MANAGE = "rbac:manage"
    WORKSPACES_READ = "workspaces:read"
    WORKSPACES_WRITE = "workspaces:write"
    WORKSPACES_MANAGE = "workspaces:manage"
    VAULT_READ_META = "vault:read_meta"
    VAULT_MANAGE = "vault:manage"
    AUDIT_READ = "audit:read"
    AUDIT_VERIFY = "audit:verify"
    SYSTEM_READ = "system:read"
    SYSTEM_ADMIN = "system:admin"
    CAPABILITIES_READ = "capabilities:read"
    # Stage 3: CRM, Operations, Data Management, Dashboard & Reporting
    CRM_READ = "crm:read"
    CRM_WRITE = "crm:write"
    CRM_ARCHIVE = "crm:archive"
    CRM_IMPORT = "crm:import"
    CRM_EXPORT = "crm:export"
    OPS_READ = "ops:read"
    OPS_WRITE = "ops:write"
    OPS_ASSIGN = "ops:assign"
    OPS_MANAGE = "ops:manage"
    DATA_IMPORT = "data:import"
    DATA_EXPORT = "data:export"
    DASHBOARD_READ = "dashboard:read"
    REPORTS_READ = "reports:read"
    REPORTS_EXPORT = "reports:export"
    # Stage 4: AI Agent Engine, RAG Knowledge, Prompt Studio & AI Evaluation
    AGENTS_READ = "agents:read"
    AGENTS_MANAGE = "agents:manage"
    AGENTS_RUN = "agents:run"
    RAG_READ = "rag:read"
    RAG_WRITE = "rag:write"
    RAG_DELETE = "rag:delete"
    PROMPTS_READ = "prompts:read"
    PROMPTS_MANAGE = "prompts:manage"
    PROMPTS_PUBLISH = "prompts:publish"
    EVALS_READ = "evals:read"
    EVALS_RUN = "evals:run"
    # Stage 5: MCP Gateway & Tool Governance (granular least-privilege permissions)
    MCP_SERVERS_READ = "mcp:servers:read"
    MCP_SERVERS_REGISTER = "mcp:servers:register"
    MCP_SERVERS_CONFIGURE = "mcp:servers:configure"
    MCP_SERVERS_APPROVE = "mcp:servers:approve"
    MCP_SERVERS_DISABLE = "mcp:servers:disable"
    MCP_TOOLS_DISCOVER = "mcp:tools:discover"
    MCP_TOOLS_EXECUTE = "mcp:tools:execute"
    MCP_POLICIES_MANAGE = "mcp:policies:manage"
    MCP_EXPOSURE_MANAGE = "mcp:exposure:manage"
    MCP_HISTORY_READ = "mcp:history:read"
    MCP_APPROVALS_DECIDE = "mcp:approvals:decide"
    # Stage 6: Workflow Automation, API & Webhook Hub, Integration Marketplace
    WORKFLOWS_READ = "workflows:read"
    WORKFLOWS_WRITE = "workflows:write"
    WORKFLOWS_PUBLISH = "workflows:publish"
    WORKFLOWS_EXECUTE = "workflows:execute"
    WORKFLOWS_CANCEL = "workflows:cancel"
    WORKFLOWS_APPROVE = "workflows:approve"
    CONNECTORS_READ = "connectors:read"
    CONNECTORS_WRITE = "connectors:write"
    CONNECTORS_DISABLE = "connectors:disable"
    WEBHOOKS_MANAGE = "webhooks:manage"
    WEBHOOKS_HISTORY_READ = "webhooks:history:read"
    INTEGRATIONS_REGISTER = "integrations:register"
    INTEGRATIONS_APPROVE = "integrations:approve"
    INTEGRATIONS_DISABLE = "integrations:disable"
    MARKETPLACE_READ = "marketplace:read"
    PROVIDERS_MANAGE = "providers:manage"
    # Stage 7: Communication Integrations (WhatsApp Hub, Voice AI, Notification Center)
    WHATSAPP_READ = "whatsapp:read"
    WHATSAPP_MANAGE = "whatsapp:manage"
    WHATSAPP_SEND = "whatsapp:send"
    WHATSAPP_APPROVE = "whatsapp:approve"
    VOICE_READ = "voice:read"
    VOICE_USE = "voice:use"
    VOICE_MANAGE = "voice:manage"
    NOTIFICATIONS_READ = "notifications:read"
    NOTIFICATIONS_WRITE = "notifications:write"
    NOTIFICATIONS_MANAGE = "notifications:manage"
    # Stage 8: Unified Human Approval Center, Security Testing Center & AI Reliability Lab
    APPROVALS_READ = "approvals:read"
    APPROVALS_CREATE = "approvals:create"
    APPROVALS_DECIDE = "approvals:decide"
    APPROVALS_ESCALATE = "approvals:escalate"
    SECURITY_READ = "security:read"
    SECURITY_RUN = "security:run"
    RELIABILITY_LAB_READ = "reliability_lab:read"
    RELIABILITY_LAB_MANAGE = "reliability_lab:manage"
    RELIABILITY_LAB_RUN = "reliability_lab:run"
    # Stage 9: Reliability & Error Handling, Monitoring & Observability
    RELIABILITY_READ = "reliability:read"
    RELIABILITY_MANAGE = "reliability:manage"
    OBSERVABILITY_READ = "observability:read"
    OBSERVABILITY_MANAGE = "observability:manage"
    # Modules 24 & 26: Documentation, Onboarding & AI Adoption Training
    DOCS_READ = "docs:read"
    ONBOARDING_MANAGE = "onboarding:manage"
    TRAINING_READ = "training:read"
    TRAINING_MANAGE = "training:manage"
    # Free Beta Foundation: BYOK, Support & Diagnostics, Owner Platform Administration
    BYOK_READ = "byok:read"
    BYOK_MANAGE = "byok:manage"
    SUPPORT_READ = "support:read"
    SUPPORT_WRITE = "support:write"
    OWNER_ADMIN = "owner:admin"


ROLE_PERMISSIONS: dict[RoleName, frozenset[Permission]] = {
    RoleName.SUPER_ADMIN: frozenset(Permission),
    RoleName.TENANT_ADMIN: frozenset(p for p in Permission if p != Permission.OWNER_ADMIN),
    RoleName.OPS_MANAGER: frozenset(
        {
            Permission.ORG_READ,
            Permission.USERS_READ,
            Permission.WORKSPACES_READ,
            Permission.WORKSPACES_WRITE,
            Permission.WORKSPACES_MANAGE,
            Permission.VAULT_READ_META,
            Permission.AUDIT_READ,
            Permission.CAPABILITIES_READ,
            Permission.CRM_READ,
            Permission.CRM_WRITE,
            Permission.CRM_ARCHIVE,
            Permission.CRM_IMPORT,
            Permission.CRM_EXPORT,
            Permission.OPS_READ,
            Permission.OPS_WRITE,
            Permission.OPS_ASSIGN,
            Permission.OPS_MANAGE,
            Permission.DATA_IMPORT,
            Permission.DATA_EXPORT,
            Permission.DASHBOARD_READ,
            Permission.REPORTS_READ,
            Permission.REPORTS_EXPORT,
            Permission.AGENTS_READ,
            Permission.AGENTS_RUN,
            Permission.RAG_READ,
            Permission.RAG_WRITE,
            Permission.PROMPTS_READ,
            Permission.EVALS_READ,
            Permission.EVALS_RUN,
            Permission.MCP_SERVERS_READ,
            Permission.MCP_SERVERS_DISABLE,
            Permission.MCP_TOOLS_DISCOVER,
            Permission.MCP_TOOLS_EXECUTE,
            Permission.MCP_HISTORY_READ,
            Permission.MCP_APPROVALS_DECIDE,
            Permission.WORKFLOWS_READ,
            Permission.WORKFLOWS_WRITE,
            Permission.WORKFLOWS_PUBLISH,
            Permission.WORKFLOWS_EXECUTE,
            Permission.WORKFLOWS_CANCEL,
            Permission.WORKFLOWS_APPROVE,
            Permission.CONNECTORS_READ,
            Permission.CONNECTORS_WRITE,
            Permission.CONNECTORS_DISABLE,
            Permission.WEBHOOKS_MANAGE,
            Permission.WEBHOOKS_HISTORY_READ,
            Permission.INTEGRATIONS_REGISTER,
            Permission.INTEGRATIONS_DISABLE,
            Permission.MARKETPLACE_READ,
            Permission.WHATSAPP_READ,
            Permission.WHATSAPP_MANAGE,
            Permission.WHATSAPP_SEND,
            Permission.WHATSAPP_APPROVE,
            Permission.VOICE_READ,
            Permission.VOICE_USE,
            Permission.VOICE_MANAGE,
            Permission.NOTIFICATIONS_READ,
            Permission.NOTIFICATIONS_WRITE,
            Permission.NOTIFICATIONS_MANAGE,
            Permission.APPROVALS_READ,
            Permission.APPROVALS_CREATE,
            Permission.APPROVALS_DECIDE,
            Permission.APPROVALS_ESCALATE,
            Permission.SECURITY_READ,
            Permission.SECURITY_RUN,
            Permission.RELIABILITY_LAB_READ,
            Permission.RELIABILITY_LAB_RUN,
            Permission.RELIABILITY_READ,
            Permission.RELIABILITY_MANAGE,
            Permission.OBSERVABILITY_READ,
            Permission.OBSERVABILITY_MANAGE,
            Permission.DOCS_READ,
            Permission.ONBOARDING_MANAGE,
            Permission.TRAINING_READ,
            Permission.TRAINING_MANAGE,
            Permission.BYOK_READ,
            Permission.SUPPORT_READ,
            Permission.SUPPORT_WRITE,
        }
    ),
    RoleName.AI_ENGINEER: frozenset(
        {
            Permission.ORG_READ,
            Permission.WORKSPACES_READ,
            Permission.WORKSPACES_WRITE,
            Permission.VAULT_READ_META,
            Permission.CAPABILITIES_READ,
            Permission.CRM_READ,
            Permission.OPS_READ,
            Permission.OPS_WRITE,
            Permission.DASHBOARD_READ,
            Permission.REPORTS_READ,
            Permission.AGENTS_READ,
            Permission.AGENTS_MANAGE,
            Permission.AGENTS_RUN,
            Permission.RAG_READ,
            Permission.RAG_WRITE,
            Permission.RAG_DELETE,
            Permission.PROMPTS_READ,
            Permission.PROMPTS_MANAGE,
            Permission.PROMPTS_PUBLISH,
            Permission.EVALS_READ,
            Permission.EVALS_RUN,
            Permission.MCP_SERVERS_READ,
            Permission.MCP_SERVERS_REGISTER,
            Permission.MCP_SERVERS_CONFIGURE,
            Permission.MCP_TOOLS_DISCOVER,
            Permission.MCP_TOOLS_EXECUTE,
            Permission.MCP_POLICIES_MANAGE,
            Permission.MCP_HISTORY_READ,
            Permission.WORKFLOWS_READ,
            Permission.WORKFLOWS_WRITE,
            Permission.WORKFLOWS_EXECUTE,
            Permission.CONNECTORS_READ,
            Permission.WEBHOOKS_HISTORY_READ,
            Permission.INTEGRATIONS_REGISTER,
            Permission.MARKETPLACE_READ,
            Permission.WHATSAPP_READ,
            Permission.WHATSAPP_SEND,
            Permission.VOICE_READ,
            Permission.VOICE_USE,
            Permission.NOTIFICATIONS_READ,
            Permission.NOTIFICATIONS_WRITE,
            Permission.APPROVALS_READ,
            Permission.APPROVALS_CREATE,
            Permission.SECURITY_READ,
            Permission.RELIABILITY_LAB_READ,
            Permission.RELIABILITY_LAB_MANAGE,
            Permission.RELIABILITY_LAB_RUN,
            Permission.RELIABILITY_READ,
            Permission.OBSERVABILITY_READ,
            Permission.DOCS_READ,
            Permission.ONBOARDING_MANAGE,
            Permission.TRAINING_READ,
            Permission.TRAINING_MANAGE,
            Permission.BYOK_READ,
            Permission.BYOK_MANAGE,
            Permission.SUPPORT_READ,
            Permission.SUPPORT_WRITE,
        }
    ),
    RoleName.AGENT_OPERATOR: frozenset(
        {
            Permission.ORG_READ,
            Permission.WORKSPACES_READ,
            Permission.CAPABILITIES_READ,
            Permission.CRM_READ,
            Permission.CRM_WRITE,
            Permission.OPS_READ,
            Permission.OPS_WRITE,
            Permission.DASHBOARD_READ,
            Permission.REPORTS_READ,
            Permission.AGENTS_READ,
            Permission.AGENTS_RUN,
            Permission.RAG_READ,
            Permission.PROMPTS_READ,
            Permission.EVALS_READ,
            Permission.MCP_SERVERS_READ,
            Permission.MCP_TOOLS_EXECUTE,
            Permission.MCP_HISTORY_READ,
            Permission.WORKFLOWS_READ,
            Permission.WORKFLOWS_EXECUTE,
            Permission.CONNECTORS_READ,
            Permission.WEBHOOKS_HISTORY_READ,
            Permission.MARKETPLACE_READ,
            Permission.WHATSAPP_READ,
            Permission.WHATSAPP_SEND,
            Permission.VOICE_READ,
            Permission.VOICE_USE,
            Permission.NOTIFICATIONS_READ,
            Permission.NOTIFICATIONS_WRITE,
            Permission.APPROVALS_READ,
            Permission.APPROVALS_CREATE,
            Permission.RELIABILITY_LAB_READ,
            Permission.RELIABILITY_READ,
            Permission.OBSERVABILITY_READ,
            Permission.DOCS_READ,
            Permission.TRAINING_READ,
            Permission.BYOK_READ,
            Permission.SUPPORT_READ,
            Permission.SUPPORT_WRITE,
        }
    ),
    RoleName.AUDITOR: frozenset(
        {
            Permission.ORG_READ,
            Permission.USERS_READ,
            Permission.RBAC_READ,
            Permission.WORKSPACES_READ,
            Permission.VAULT_READ_META,
            Permission.AUDIT_READ,
            Permission.AUDIT_VERIFY,
            Permission.SYSTEM_READ,
            Permission.CAPABILITIES_READ,
            Permission.CRM_READ,
            Permission.OPS_READ,
            Permission.DASHBOARD_READ,
            Permission.REPORTS_READ,
            Permission.AGENTS_READ,
            Permission.RAG_READ,
            Permission.PROMPTS_READ,
            Permission.EVALS_READ,
            Permission.MCP_SERVERS_READ,
            Permission.MCP_HISTORY_READ,
            Permission.WORKFLOWS_READ,
            Permission.CONNECTORS_READ,
            Permission.WEBHOOKS_HISTORY_READ,
            Permission.MARKETPLACE_READ,
            Permission.WHATSAPP_READ,
            Permission.VOICE_READ,
            Permission.NOTIFICATIONS_READ,
            Permission.NOTIFICATIONS_WRITE,
            Permission.APPROVALS_READ,
            Permission.SECURITY_READ,
            Permission.RELIABILITY_LAB_READ,
            Permission.RELIABILITY_READ,
            Permission.OBSERVABILITY_READ,
            Permission.DOCS_READ,
            Permission.TRAINING_READ,
            Permission.BYOK_READ,
            Permission.SUPPORT_READ,
        }
    ),
    RoleName.VIEWER: frozenset(
        {
            Permission.ORG_READ,
            Permission.WORKSPACES_READ,
            Permission.CAPABILITIES_READ,
            Permission.CRM_READ,
            Permission.OPS_READ,
            Permission.DASHBOARD_READ,
            Permission.REPORTS_READ,
            Permission.AGENTS_READ,
            Permission.RAG_READ,
            Permission.PROMPTS_READ,
            Permission.EVALS_READ,
            Permission.WORKFLOWS_READ,
            Permission.MARKETPLACE_READ,
            Permission.WHATSAPP_READ,
            Permission.VOICE_READ,
            Permission.NOTIFICATIONS_READ,
            Permission.NOTIFICATIONS_WRITE,
            Permission.APPROVALS_READ,
            Permission.RELIABILITY_LAB_READ,
            Permission.OBSERVABILITY_READ,
            Permission.DOCS_READ,
            Permission.TRAINING_READ,
            Permission.SUPPORT_READ,
            Permission.SUPPORT_WRITE,
        }
    ),
}


def get_permissions_for_role(role: RoleName | str) -> frozenset[Permission]:
    """Resolve permissions for a role centrally."""
    role_enum = role if isinstance(role, RoleName) else RoleName(role)
    return ROLE_PERMISSIONS[role_enum]


@dataclass(frozen=True)
class AuthContext:
    """Verified caller identity, active organization, role, and permissions."""

    user_id: str
    email: str
    full_name: str
    organization_id: str
    organization_name: str
    role: RoleName
    permissions: frozenset[Permission]
    request_id: str
    is_super_admin: bool = False
    account_tier: str = "STANDARD"
    is_platform_owner: bool = False

    @property
    def is_beta_user(self) -> bool:
        return not self.is_platform_owner and self.account_tier == "BETA"

    def has(self, permission: Permission) -> bool:
        if self.is_platform_owner:
            return True
        return permission in self.permissions


_bearer_scheme = HTTPBearer(auto_error=False)


async def get_db(request: Request):
    """FastAPI dependency yielding an async DB session from app.state."""
    db_manager: DatabaseManager = request.app.state.db_manager
    async for session in get_db_session(db_manager):
        yield session


async def get_current_context(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_organization_id: Annotated[str | None, Header(alias="X-Organization-ID")] = None,
) -> AuthContext:
    """Authenticate Bearer JWT and resolve verified active organization context."""
    from app.modules.auth.models import (
        MembershipStatus,
        Organization,
        OrganizationMembership,
        OrganizationStatus,
        User,
        UserStatus,
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing Bearer authentication token.")

    settings = request.app.state.settings
    payload = decode_access_token(
        credentials.credentials,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    user_id = str(payload["sub"])
    token_org_id = str(payload["org_id"])
    target_org_id = x_organization_id.strip() if x_organization_id else token_org_id

    user = await db.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE.value:
        raise UnauthorizedError("User account is inactive or no longer exists.")

    stmt = (
        select(OrganizationMembership, Organization)
        .join(Organization, Organization.id == OrganizationMembership.organization_id)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.organization_id == target_org_id,
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise ForbiddenError("Active organization membership was not found for this user.")

    membership, organization = row
    if membership.status != MembershipStatus.ACTIVE.value:
        raise ForbiddenError("Organization membership is disabled.")
    if organization.status != OrganizationStatus.ACTIVE.value:
        raise ForbiddenError("Organization is suspended.")

    role = RoleName(membership.role)
    account_tier = getattr(user, "account_tier", "STANDARD") or "STANDARD"
    is_explicit_owner = (
        bool(user.is_super_admin)
        or role == RoleName.SUPER_ADMIN
        or account_tier == "OWNER"
        or (user.email.strip().lower() in settings.owner_emails_set)
    )
    # Preserve existing local developer owner experience on existing local SQLite DB
    # without weakening test, staging, or production authorization boundaries.
    is_local_dev_owner = (
        settings.app_env == "development"
        and not settings.beta_mode_enabled
        and account_tier != "BETA"
        and role == RoleName.TENANT_ADMIN
    )
    is_platform_owner = is_explicit_owner or is_local_dev_owner
    permissions = frozenset(Permission) if is_platform_owner else get_permissions_for_role(role)
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    request.state.organization_id = organization.id
    request.state.user_id = user.id

    return AuthContext(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=organization.id,
        organization_name=organization.name,
        role=role,
        permissions=permissions,
        request_id=req_id,
        is_super_admin=user.is_super_admin,
        account_tier="OWNER" if is_platform_owner else account_tier,
        is_platform_owner=is_platform_owner,
    )


def require_permission(permission: Permission):
    """FastAPI dependency enforcing a specific centralized RBAC permission."""

    async def _guard(
        ctx: Annotated[AuthContext, Depends(get_current_context)],
    ) -> AuthContext:
        if not ctx.has(permission):
            raise ForbiddenError(
                f"Role '{ctx.role.value}' does not hold required permission '{permission.value}'."
            )
        return ctx

    return _guard


def require_platform_owner():
    """FastAPI dependency enforcing strict server-side Platform Owner authorization."""

    async def _guard(
        ctx: Annotated[AuthContext, Depends(get_current_context)],
    ) -> AuthContext:
        if not ctx.is_platform_owner:
            raise ForbiddenError(
                "Platform Owner authorization is required for this administrative resource."
            )
        return ctx

    return _guard
