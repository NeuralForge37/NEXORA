"""Tenant-isolated service layer for Module 27 (Marketplace & Automation Providers)."""

from __future__ import annotations

import secrets
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.integrations.models import APIConnector, WebhookEndpoint
from app.modules.marketplace.adapters import get_automation_adapter
from app.modules.marketplace.catalog import build_marketplace_catalog
from app.modules.marketplace.models import AutomationProviderConnection
from app.modules.marketplace.schemas import (
    ProviderConnectionCreateRequest,
    ProviderConnectionResponse,
    ProviderReauthorizeRequest,
    ProviderTriggerRequest,
)
from app.modules.mcp_gateway.models import MCPServerRegistration
from app.modules.mcp_gateway.security import DNSResolver
from app.modules.vault.models import VaultSecret
from app.modules.vault.schemas import SecretCreateRequest, SecretUpdateRequest
from app.modules.vault.service import VaultService
from app.modules.workspaces.models import Workspace

_PROVIDER_AUTH_META: dict[str, tuple[str, list[str]]] = {
    "n8n": ("API_KEY_OR_WEBHOOK_VAULT", ["workflows:trigger", "webhooks:send"]),
    "make": ("WEBHOOK_TOKEN_VAULT", ["scenarios:trigger", "webhooks:send"]),
    "zapier": ("CATCH_HOOK_VAULT", ["hooks:trigger"]),
}


def _conn_to_resp(c: AutomationProviderConnection) -> ProviderConnectionResponse:
    auth_type, req_perms = _PROVIDER_AUTH_META.get(
        c.provider_key, ("API_KEY_VAULT", ["integrations:execute"])
    )
    return ProviderConnectionResponse(
        id=c.id,
        organization_id=c.organization_id,
        workspace_id=c.workspace_id,
        provider_key=c.provider_key,
        name=c.name,
        slug=c.slug,
        environment_mode=c.environment_mode,
        approval_status=c.approval_status,
        status=c.status,
        config=dict(c.config_json or {}),
        vault_secret_id=c.vault_secret_id,
        last_health_status=c.last_health_status,
        last_error_summary=c.last_error_summary,
        auth_type=auth_type,
        required_permissions=req_perms,
        approved_by=c.approved_by,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


class MarketplaceService:
    """Manages the business Integration Marketplace and n8n/Make/Zapier provider connections."""

    @staticmethod
    async def get_catalog(
        db: AsyncSession,
        *,
        organization_id: str,
        category: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        connector_count = int(
            (
                await db.execute(
                    select(func.count(APIConnector.id)).where(
                        APIConnector.organization_id == organization_id
                    )
                )
            ).scalar_one()
        )
        webhook_count = int(
            (
                await db.execute(
                    select(func.count(WebhookEndpoint.id)).where(
                        WebhookEndpoint.organization_id == organization_id
                    )
                )
            ).scalar_one()
        )
        mcp_count = int(
            (
                await db.execute(
                    select(func.count(MCPServerRegistration.id)).where(
                        MCPServerRegistration.organization_id == organization_id
                    )
                )
            ).scalar_one()
        )
        provider_rows = (
            await db.scalars(
                select(AutomationProviderConnection).where(
                    AutomationProviderConnection.organization_id == organization_id
                )
            )
        ).all()
        status_map: dict[str, str] = {}
        for pr in provider_rows:
            status_map[pr.provider_key] = f"{pr.status} ({pr.environment_mode})"

        items = build_marketplace_catalog(
            connector_count=connector_count,
            webhook_count=webhook_count,
            mcp_server_count=mcp_count,
            provider_status_by_key=status_map,
        )
        if category:
            items = [i for i in items if i["category"].lower() == category.strip().lower()]
        if search:
            needle = search.strip().lower()
            items = [
                i
                for i in items
                if needle in i["name"].lower()
                or needle in i["business_problem"].lower()
                or needle in i["category"].lower()
            ]
        return items

    @staticmethod
    async def register_provider(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ProviderConnectionCreateRequest,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> ProviderConnectionResponse:
        if payload.workspace_id is not None:
            ws = await db.scalar(
                select(Workspace).where(
                    Workspace.id == payload.workspace_id,
                    Workspace.organization_id == ctx.organization_id,
                )
            )
            if ws is None:
                raise NotFoundError("Workspace not found in the active organization.")
        if payload.vault_secret_id is not None:
            sec = await db.scalar(
                select(VaultSecret).where(
                    VaultSecret.id == payload.vault_secret_id,
                    VaultSecret.organization_id == ctx.organization_id,
                )
            )
            if sec is None:
                raise NotFoundError("Vault secret not found in the active organization.")

        existing = await db.scalar(
            select(AutomationProviderConnection).where(
                AutomationProviderConnection.organization_id == ctx.organization_id,
                AutomationProviderConnection.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"Provider connection slug '{payload.slug}' already exists.")

        adapter = get_automation_adapter(payload.provider_key)
        validated_cfg = adapter.validate_config(
            environment_mode=payload.environment_mode,
            config=payload.config,
            has_vault_secret=bool(payload.vault_secret_id),
            settings=settings,
            dns_resolver=dns_resolver,
        )

        conn = AutomationProviderConnection(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            provider_key=payload.provider_key,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            environment_mode=payload.environment_mode,
            approval_status="PENDING",
            status="DRAFT",
            config_json=validated_cfg,
            vault_secret_id=payload.vault_secret_id,
            last_health_status="UNKNOWN",
            created_by=ctx.user_id,
        )
        db.add(conn)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                action="integration.provider.registered",
                resource_type="automation_provider_connection",
                resource_id=conn.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=conn.environment_mode,
                metadata={"provider_key": conn.provider_key, "slug": conn.slug},
            )
            await db.commit()
        await db.refresh(conn)
        return _conn_to_resp(conn)

    @staticmethod
    async def list_providers(
        db: AsyncSession, *, organization_id: str
    ) -> list[ProviderConnectionResponse]:
        rows = (
            await db.scalars(
                select(AutomationProviderConnection)
                .where(AutomationProviderConnection.organization_id == organization_id)
                .order_by(AutomationProviderConnection.created_at.desc())
            )
        ).all()
        return [_conn_to_resp(r) for r in rows]

    @staticmethod
    async def get_provider(
        db: AsyncSession, *, organization_id: str, provider_id: str
    ) -> AutomationProviderConnection:
        row = await db.scalar(
            select(AutomationProviderConnection).where(
                AutomationProviderConnection.id == provider_id,
                AutomationProviderConnection.organization_id == organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Automation provider connection not found in the active organization.")
        return row

    @staticmethod
    async def approve_provider(
        db: AsyncSession, *, ctx: AuthContext, provider_id: str
    ) -> ProviderConnectionResponse:
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        row.approval_status = "APPROVED"
        row.status = "APPROVED"
        row.approved_by = ctx.user_id
        row.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="integration.provider.approved",
                resource_type="automation_provider_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"provider_key": row.provider_key, "slug": row.slug},
            )
            await db.commit()
        await db.refresh(row)
        return _conn_to_resp(row)

    @staticmethod
    async def disable_provider(
        db: AsyncSession, *, ctx: AuthContext, provider_id: str
    ) -> ProviderConnectionResponse:
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        row.status = "DISABLED"
        row.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="integration.provider.disabled",
                resource_type="automation_provider_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"provider_key": row.provider_key, "slug": row.slug},
            )
            await db.commit()
        await db.refresh(row)
        return _conn_to_resp(row)

    @staticmethod
    async def reauthorize_provider(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_id: str,
        payload: ProviderReauthorizeRequest,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> ProviderConnectionResponse:
        """Rotate or re-bind tenant Vault credentials for an existing integration connection."""
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        if not payload.vault_secret_id and not payload.api_credential:
            raise ValidationDomainError(
                "Provide either an existing tenant vault_secret_id or a new api_credential to reauthorize."
            )

        if payload.vault_secret_id:
            secret = await db.scalar(
                select(VaultSecret).where(
                    VaultSecret.id == payload.vault_secret_id,
                    VaultSecret.organization_id == ctx.organization_id,
                )
            )
            if secret is None:
                raise NotFoundError("Referenced Vault secret not found in the active organization.")
            row.vault_secret_id = secret.id
        elif payload.api_credential:
            if row.vault_secret_id:
                await VaultService.update_secret(
                    db,
                    ctx=ctx,
                    cipher=vault_cipher,
                    secret_id=row.vault_secret_id,
                    payload=SecretUpdateRequest(secret_value=payload.api_credential.strip()),
                    execution_mode=row.environment_mode,
                )
            else:
                created = await VaultService.create_secret(
                    db,
                    ctx=ctx,
                    cipher=vault_cipher,
                    payload=SecretCreateRequest(
                        name=f"INT_{row.provider_key.upper()}_{secrets.token_hex(4).upper()}",
                        provider=row.provider_key,
                        description=f"Reauthorized credential for {row.name}",
                        secret_value=payload.api_credential.strip(),
                        workspace_id=row.workspace_id,
                    ),
                    execution_mode=row.environment_mode,
                )
                row.vault_secret_id = created.id

        if payload.reactivate and row.approval_status == "APPROVED":
            row.status = "APPROVED"
        row.last_health_status = "REAUTHORIZED_PENDING_CHECK"
        row.last_error_summary = None
        row.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="integration.provider.reauthorized",
                resource_type="automation_provider_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
                metadata={"provider_key": row.provider_key, "slug": row.slug},
            )
            await db.commit()
        await db.refresh(row)
        return _conn_to_resp(row)

    @staticmethod
    async def disconnect_provider(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_id: str,
        revoke_secret: bool = True,
    ) -> dict[str, Any]:
        """Disconnect provider connection and optionally destroy its tenant-scoped Vault secret."""
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        secret_id = row.vault_secret_id
        slug = row.slug
        provider_key = row.provider_key
        ws_id = row.workspace_id
        env_mode = row.environment_mode

        await db.delete(row)
        await db.flush()

        secret_revoked = False
        if revoke_secret and secret_id:
            try:
                await VaultService.delete_secret(
                    db,
                    ctx=ctx,
                    secret_id=secret_id,
                    execution_mode=env_mode,
                )
                secret_revoked = True
            except NotFoundError:
                secret_revoked = False

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="integration.provider.disconnected",
                resource_type="automation_provider_connection",
                resource_id=provider_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=env_mode,
                metadata={
                    "provider_key": provider_key,
                    "slug": slug,
                    "secret_revoked": secret_revoked,
                },
            )
            await db.commit()

        return {
            "disconnected": True,
            "provider_id": provider_id,
            "secret_revoked": secret_revoked,
        }

    @staticmethod
    async def check_provider_health(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        secret_val: str | None = None
        if row.vault_secret_id and vault_cipher is not None:
            secret_val = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=row.vault_secret_id,
                cipher=vault_cipher,
                actor_user_id=ctx.user_id,
                purpose=f"provider_health:{row.slug}",
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
            )
        adapter = get_automation_adapter(row.provider_key)
        res = await adapter.health_check(
            environment_mode=row.environment_mode,
            config=dict(row.config_json or {}),
            secret_value=secret_val,
            settings=settings,
            dns_resolver=dns_resolver,
            transport_override=transport_override,
        )
        row.last_health_status = res.adapter_status
        row.last_error_summary = None if res.healthy else res.detail[:300]
        await db.commit()
        return {
            "provider_id": row.id,
            "provider_key": res.provider_key,
            "adapter_status": res.adapter_status,
            "healthy": res.healthy,
            "detail": res.detail,
            "capabilities": {
                "supports_workflow_trigger": res.capabilities.supports_workflow_trigger,
                "supports_webhook_trigger": res.capabilities.supports_webhook_trigger,
                "supports_workflow_listing": res.capabilities.supports_workflow_listing,
                "supports_execution_status": res.capabilities.supports_execution_status,
                "license_and_plan_notes": res.capabilities.license_and_plan_notes,
                "known_limitations": res.capabilities.known_limitations,
            },
        }

    @staticmethod
    async def trigger_provider(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_id: str,
        payload: ProviderTriggerRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> dict[str, Any]:
        row = await MarketplaceService.get_provider(
            db, organization_id=ctx.organization_id, provider_id=provider_id
        )
        if row.approval_status != "APPROVED" or row.status == "DISABLED":
            raise ForbiddenError(
                f"Provider '{row.slug}' must be APPROVED and enabled before triggering."
            )
        secret_val: str | None = None
        if row.vault_secret_id and vault_cipher is not None:
            secret_val = await VaultService.decrypt_secret_internal(
                db,
                organization_id=ctx.organization_id,
                secret_id=row.vault_secret_id,
                cipher=vault_cipher,
                actor_user_id=ctx.user_id,
                purpose=f"provider_trigger:{row.slug}",
                request_id=ctx.request_id,
                execution_mode=row.environment_mode,
            )
        adapter = get_automation_adapter(row.provider_key)
        res = await adapter.trigger(
            environment_mode=row.environment_mode,
            config=dict(row.config_json or {}),
            secret_value=secret_val,
            workflow_ref=payload.workflow_ref,
            payload=payload.payload,
            settings=settings,
            dns_resolver=dns_resolver,
            transport_override=transport_override,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="integration.provider.triggered",
                resource_type="automation_provider_connection",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=res.adapter_status,
                metadata={
                    "provider_key": row.provider_key,
                    "workflow_ref": payload.workflow_ref,
                    "executed_externally": res.executed_externally,
                },
            )
            await db.commit()
        return {
            "provider_id": row.id,
            "provider_key": res.provider_key,
            "adapter_status": res.adapter_status,
            "executed_externally": res.executed_externally,
            "external_execution_id": res.external_execution_id,
            "status": res.status,
            "summary": res.summary,
            "limitations": res.limitations,
        }
