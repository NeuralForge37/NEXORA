"""Tenant-isolated service layer for Module 9 (MCP Gateway, Approvals & Exposure Policies)."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext, Permission
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.mcp_gateway.models import (
    ApprovalRequestStatus,
    MCPApprovalRequest,
    MCPApprovalStatus,
    MCPDiscoveredTool,
    MCPExecutionRecord,
    MCPExecutionStatus,
    MCPExposurePolicy,
    MCPHealthStatus,
    MCPServerRegistration,
    MCPServerStatus,
    MCPTrustClassification,
    PolicyDecision,
)
from app.modules.mcp_gateway.nexora_server import (
    EXPOSABLE_NEXORA_CAPABILITIES,
    build_nexora_mcp_server,
    call_nexora_mcp_server_in_memory,
)
from app.modules.mcp_gateway.policy import (
    MCPPolicyEngine,
    classify_discovered_tool_risk,
    default_requires_approval_for_risk,
)
from app.modules.mcp_gateway.schemas import (
    MCPApprovalDecisionRequest,
    MCPApprovalRequestResponse,
    MCPDiscoveredToolResponse,
    MCPDiscoveryResponse,
    MCPExecutionResponse,
    MCPExposurePolicyResponse,
    MCPExposureUpdateRequest,
    MCPServerApprovalDecisionRequest,
    MCPServerCreateRequest,
    MCPServerResponse,
    MCPServerUpdateRequest,
    MCPToolExecuteRequest,
    MCPToolPolicyUpdateRequest,
)
from app.modules.mcp_gateway.security import (
    DNSResolver,
    compute_arguments_hash,
    compute_schema_fingerprint,
    inspect_untrusted_tool_text,
    redact_mcp_payload,
    validate_arguments_against_schema,
    validate_server_connection_config,
    validate_tool_input_schema,
)
from app.modules.mcp_gateway.transport import MCPProtocolError, MCPTransportClient
from app.modules.vault.models import VaultSecret
from app.modules.vault.service import VaultService
from app.modules.workspaces.models import Workspace


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _server_to_resp(srv: MCPServerRegistration) -> MCPServerResponse:
    return MCPServerResponse(
        id=srv.id,
        organization_id=srv.organization_id,
        workspace_id=srv.workspace_id,
        name=srv.name,
        slug=srv.slug,
        description=srv.description,
        transport_type=srv.transport_type,
        environment_mode=srv.environment_mode,
        connection_config=dict(srv.connection_config_json or {}),
        vault_secret_id=srv.vault_secret_id,
        status=srv.status,
        approval_status=srv.approval_status,
        trust_classification=srv.trust_classification,
        health_status=srv.health_status,
        timeout_seconds=srv.timeout_seconds,
        discovered_resources=list(srv.discovered_resources_json or []),
        discovered_prompts=list(srv.discovered_prompts_json or []),
        last_connected_at=srv.last_connected_at,
        last_error_summary=srv.last_error_summary,
        approved_by=srv.approved_by,
        approved_at=srv.approved_at,
        created_by=srv.created_by,
        created_at=srv.created_at,
        updated_at=srv.updated_at,
    )


def _tool_to_resp(tool: MCPDiscoveredTool) -> MCPDiscoveredToolResponse:
    return MCPDiscoveredToolResponse(
        id=tool.id,
        organization_id=tool.organization_id,
        workspace_id=tool.workspace_id,
        server_id=tool.server_id,
        namespaced_name=tool.namespaced_name,
        raw_tool_name=tool.raw_tool_name,
        description=tool.description,
        description_has_injection_signal=tool.description_has_injection_signal,
        input_schema=dict(tool.input_schema_json or {}),
        output_metadata=dict(tool.output_metadata_json or {}),
        schema_fingerprint=tool.schema_fingerprint,
        approved_schema_fingerprint=tool.approved_schema_fingerprint,
        revalidation_required=tool.revalidation_required,
        risk_class=tool.risk_class,
        required_permission=tool.required_permission,
        requires_approval=tool.requires_approval,
        is_enabled=tool.is_enabled,
        last_discovered_at=tool.last_discovered_at,
        created_at=tool.created_at,
        updated_at=tool.updated_at,
    )


def _approval_to_resp(appr: MCPApprovalRequest) -> MCPApprovalRequestResponse:
    return MCPApprovalRequestResponse(
        id=appr.id,
        organization_id=appr.organization_id,
        workspace_id=appr.workspace_id,
        server_id=appr.server_id,
        tool_id=appr.tool_id,
        requested_by=appr.requested_by,
        action_summary=appr.action_summary,
        arguments_sha256=appr.arguments_sha256,
        schema_fingerprint=appr.schema_fingerprint,
        arguments_preview=dict(appr.arguments_preview_json or {}),
        status=appr.status,
        decided_by=appr.decided_by,
        decision_reason=appr.decision_reason,
        decided_at=appr.decided_at,
        expires_at=appr.expires_at,
        consumed_at=appr.consumed_at,
        created_at=appr.created_at,
    )


def _exec_to_resp(rec: MCPExecutionRecord) -> MCPExecutionResponse:
    return MCPExecutionResponse(
        id=rec.id,
        organization_id=rec.organization_id,
        workspace_id=rec.workspace_id,
        server_id=rec.server_id,
        tool_id=rec.tool_id,
        namespaced_tool_name=rec.namespaced_tool_name,
        caller_user_id=rec.caller_user_id,
        agent_id=rec.agent_id,
        approval_request_id=rec.approval_request_id,
        request_id=rec.request_id,
        environment_mode=rec.environment_mode,
        policy_decision=rec.policy_decision,
        status=rec.status,
        duration_ms=rec.duration_ms,
        arguments_summary=dict(rec.arguments_summary_json or {}),
        result_summary=dict(rec.result_summary_json or {}),
        error_message=rec.error_message,
        created_at=rec.created_at,
        completed_at=rec.completed_at,
    )


async def _ensure_workspace(
    db: AsyncSession, *, organization_id: str, workspace_id: str | None
) -> str | None:
    if workspace_id is None:
        return None
    ws = await db.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.organization_id == organization_id,
        )
    )
    if ws is None:
        raise NotFoundError("Workspace not found in the active organization.")
    return ws.id


async def _ensure_vault_secret(
    db: AsyncSession, *, organization_id: str, vault_secret_id: str | None
) -> str | None:
    if vault_secret_id is None:
        return None
    sec = await db.scalar(
        select(VaultSecret).where(
            VaultSecret.id == vault_secret_id,
            VaultSecret.organization_id == organization_id,
        )
    )
    if sec is None:
        raise NotFoundError("Referenced Vault secret not found in the active organization.")
    return sec.id


async def _resolve_vault_bearer(
    db: AsyncSession,
    *,
    ctx: AuthContext,
    server: MCPServerRegistration,
    vault_cipher: AES256GCMEnvelopeCipher | None,
) -> str | None:
    if not server.vault_secret_id or vault_cipher is None:
        return None
    plaintext = await VaultService.decrypt_secret_internal(
        db,
        organization_id=ctx.organization_id,
        secret_id=server.vault_secret_id,
        cipher=vault_cipher,
        actor_user_id=ctx.user_id,
        purpose=f"mcp_server:{server.slug}",
        request_id=ctx.request_id,
        execution_mode=server.environment_mode,
    )
    cleaned = plaintext.strip()
    if cleaned.lower().startswith("bearer "):
        return cleaned
    return f"Bearer {cleaned}"


class MCPGatewayService:
    """Orchestrates MCP server lifecycle, discovery, policy enforcement, approvals, and exposure."""

    @staticmethod
    async def register_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: MCPServerCreateRequest,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> MCPServerResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        secret_id = await _ensure_vault_secret(
            db, organization_id=ctx.organization_id, vault_secret_id=payload.vault_secret_id
        )
        existing = await db.scalar(
            select(MCPServerRegistration).where(
                MCPServerRegistration.organization_id == ctx.organization_id,
                MCPServerRegistration.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"MCP server slug '{payload.slug}' already exists in this organization.")

        validated_cfg = validate_server_connection_config(
            transport_type=payload.transport_type.value,
            environment_mode=payload.environment_mode.value,
            connection_config=payload.connection_config,
            settings=settings,
            dns_resolver=dns_resolver,
        )

        # Newly registered server is NEVER auto-approved or auto-trusted
        srv = MCPServerRegistration(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            description=payload.description.strip(),
            transport_type=payload.transport_type.value,
            environment_mode=payload.environment_mode.value,
            connection_config_json=validated_cfg,
            vault_secret_id=secret_id,
            status=MCPServerStatus.DRAFT.value,
            approval_status=MCPApprovalStatus.PENDING.value,
            trust_classification=MCPTrustClassification.UNTRUSTED.value,
            health_status=MCPHealthStatus.UNKNOWN.value,
            timeout_seconds=payload.timeout_seconds,
            created_by=ctx.user_id,
        )
        db.add(srv)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.registered",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=payload.environment_mode.value,
                metadata={
                    "slug": srv.slug,
                    "transport_type": srv.transport_type,
                    "environment_mode": srv.environment_mode,
                    "approval_status": srv.approval_status,
                },
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def list_servers(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
    ) -> list[MCPServerResponse]:
        stmt = (
            select(MCPServerRegistration)
            .where(MCPServerRegistration.organization_id == organization_id)
            .order_by(MCPServerRegistration.created_at.desc())
        )
        if workspace_id is not None:
            stmt = stmt.where(MCPServerRegistration.workspace_id == workspace_id)
        rows = (await db.scalars(stmt)).all()
        return [_server_to_resp(r) for r in rows]

    @staticmethod
    async def get_server(
        db: AsyncSession, *, organization_id: str, server_id: str
    ) -> MCPServerRegistration:
        srv = await db.scalar(
            select(MCPServerRegistration).where(
                MCPServerRegistration.id == server_id,
                MCPServerRegistration.organization_id == organization_id,
            )
        )
        if srv is None:
            raise NotFoundError("MCP server registration not found in the active organization.")
        return srv

    @staticmethod
    async def update_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        server_id: str,
        payload: MCPServerUpdateRequest,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> MCPServerResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        config_changed = False
        if payload.name is not None:
            srv.name = payload.name.strip()
        if payload.description is not None:
            srv.description = payload.description.strip()
        if payload.timeout_seconds is not None:
            srv.timeout_seconds = payload.timeout_seconds
        if payload.vault_secret_id is not None:
            srv.vault_secret_id = await _ensure_vault_secret(
                db, organization_id=ctx.organization_id, vault_secret_id=payload.vault_secret_id
            )
            config_changed = True
        if payload.connection_config is not None:
            srv.connection_config_json = validate_server_connection_config(
                transport_type=srv.transport_type,
                environment_mode=srv.environment_mode,
                connection_config=payload.connection_config,
                settings=settings,
                dns_resolver=dns_resolver,
            )
            config_changed = True

        # Modifying connection configuration on an approved server requires re-approval
        if config_changed and srv.approval_status == MCPApprovalStatus.APPROVED.value:
            srv.approval_status = MCPApprovalStatus.PENDING.value
            srv.status = MCPServerStatus.PENDING_REVIEW.value
            srv.trust_classification = MCPTrustClassification.UNTRUSTED.value
        srv.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.updated",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={"config_changed": config_changed, "status": srv.status},
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def submit_for_review(
        db: AsyncSession, *, ctx: AuthContext, server_id: str
    ) -> MCPServerResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        srv.status = MCPServerStatus.PENDING_REVIEW.value
        srv.approval_status = MCPApprovalStatus.PENDING.value
        srv.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.submitted_review",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={"slug": srv.slug},
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def approve_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        server_id: str,
        payload: MCPServerApprovalDecisionRequest,
    ) -> MCPServerResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        srv.approval_status = MCPApprovalStatus.APPROVED.value
        srv.status = MCPServerStatus.APPROVED.value
        srv.trust_classification = payload.trust_classification.value
        srv.approved_by = ctx.user_id
        srv.approved_at = utcnow()
        srv.last_error_summary = None
        srv.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.approved",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={
                    "slug": srv.slug,
                    "trust_classification": srv.trust_classification,
                    "reason": payload.reason,
                },
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def reject_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        server_id: str,
        reason: str,
    ) -> MCPServerResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        srv.approval_status = MCPApprovalStatus.REJECTED.value
        srv.status = MCPServerStatus.DISABLED.value
        srv.trust_classification = MCPTrustClassification.UNTRUSTED.value
        srv.last_error_summary = f"Rejected: {reason}" if reason else "Rejected by reviewer."
        srv.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.rejected",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.DENIED,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={"slug": srv.slug, "reason": reason},
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def disable_server(
        db: AsyncSession, *, ctx: AuthContext, server_id: str
    ) -> MCPServerResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        srv.status = MCPServerStatus.DISABLED.value
        srv.health_status = MCPHealthStatus.UNKNOWN.value
        srv.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.disabled",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={"slug": srv.slug},
            )
            await db.commit()

        await db.refresh(srv)
        return _server_to_resp(srv)

    @staticmethod
    async def discover_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        server_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        dns_resolver: DNSResolver | None = None,
    ) -> MCPDiscoveryResponse:
        srv = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=server_id
        )
        if srv.approval_status != MCPApprovalStatus.APPROVED.value:
            raise ForbiddenError(
                f"Cannot connect to unapproved MCP server '{srv.slug}' (approval_status={srv.approval_status})."
            )
        if srv.status == MCPServerStatus.DISABLED.value:
            raise ForbiddenError(f"MCP server '{srv.slug}' is disabled.")

        vault_header = await _resolve_vault_bearer(
            db, ctx=ctx, server=srv, vault_cipher=vault_cipher
        )

        try:
            snapshot = await MCPTransportClient.discover(
                transport_type=srv.transport_type,
                environment_mode=srv.environment_mode,
                connection_config=dict(srv.connection_config_json or {}),
                settings=settings,
                vault_auth_header=vault_header,
                timeout_seconds=srv.timeout_seconds,
                dns_resolver=dns_resolver,
            )
        except (TimeoutError, MCPProtocolError, AppError, OSError, RuntimeError) as exc:
            err_msg = str(getattr(exc, "detail", exc))
            srv.status = MCPServerStatus.FAILED.value
            srv.health_status = MCPHealthStatus.UNHEALTHY.value
            srv.last_error_summary = err_msg[:500]
            srv.updated_at = utcnow()
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=srv.workspace_id,
                    actor_user_id=ctx.user_id,
                    action="mcp.server.discovery_failed",
                    resource_type="mcp_server",
                    resource_id=srv.id,
                    outcome=AuditOutcome.FAILURE,
                    request_id=ctx.request_id,
                    execution_mode=srv.environment_mode,
                    metadata={"slug": srv.slug, "error": err_msg[:300]},
                )
                await db.commit()
            if isinstance(exc, AppError):
                raise
            raise MCPProtocolError(f"MCP discovery failed for '{srv.slug}': {err_msg}") from exc

        now = utcnow()
        srv.status = MCPServerStatus.CONNECTED.value
        srv.health_status = MCPHealthStatus.HEALTHY.value
        srv.last_connected_at = now
        srv.last_error_summary = None
        srv.discovered_resources_json = snapshot.resources
        srv.discovered_prompts_json = snapshot.prompts
        srv.updated_at = now

        existing_tools = list(
            (
                await db.scalars(
                    select(MCPDiscoveredTool).where(
                        MCPDiscoveredTool.organization_id == ctx.organization_id,
                        MCPDiscoveredTool.server_id == srv.id,
                    )
                )
            ).all()
        )
        existing_by_raw = {t.raw_tool_name: t for t in existing_tools}

        revalidation_flagged = 0
        persisted_tools: list[MCPDiscoveredTool] = []

        for meta in snapshot.tools:
            # Validate untrusted remote schema safely; reject malformed schemas
            normalized_schema = validate_tool_input_schema(meta.input_schema)
            fingerprint = compute_schema_fingerprint(normalized_schema)
            safe_desc, has_inj = inspect_untrusted_tool_text(meta.description)
            namespaced = f"{srv.slug}::{meta.name}"

            existing_tool = existing_by_raw.get(meta.name)
            if existing_tool is None:
                risk = classify_discovered_tool_risk(meta.name, safe_desc)
                new_tool = MCPDiscoveredTool(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=srv.workspace_id,
                    server_id=srv.id,
                    namespaced_name=namespaced,
                    raw_tool_name=meta.name,
                    description=safe_desc,
                    description_has_injection_signal=has_inj,
                    input_schema_json=normalized_schema,
                    output_metadata_json=meta.output_metadata,
                    schema_fingerprint=fingerprint,
                    approved_schema_fingerprint=None,
                    revalidation_required=True,
                    risk_class=risk.value,
                    required_permission=Permission.MCP_TOOLS_EXECUTE.value,
                    requires_approval=default_requires_approval_for_risk(risk),
                    # NEVER auto-enable newly discovered tools!
                    is_enabled=False,
                    last_discovered_at=now,
                )
                db.add(new_tool)
                persisted_tools.append(new_tool)
            else:
                schema_changed = existing_tool.schema_fingerprint != fingerprint
                existing_tool.description = safe_desc
                existing_tool.description_has_injection_signal = has_inj
                existing_tool.input_schema_json = normalized_schema
                existing_tool.output_metadata_json = meta.output_metadata
                existing_tool.schema_fingerprint = fingerprint
                existing_tool.last_discovered_at = now
                existing_tool.updated_at = now
                if schema_changed:
                    # Schema drift forces revalidation & disables tool immediately
                    existing_tool.revalidation_required = True
                    existing_tool.is_enabled = False
                    revalidation_flagged += 1
                persisted_tools.append(existing_tool)

        await db.flush()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=srv.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.server.discovered",
                resource_type="mcp_server",
                resource_id=srv.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=srv.environment_mode,
                metadata={
                    "slug": srv.slug,
                    "protocol_version": snapshot.protocol_version,
                    "tools_count": len(persisted_tools),
                    "revalidation_flagged": revalidation_flagged,
                    "resources_count": len(snapshot.resources),
                    "prompts_count": len(snapshot.prompts),
                },
            )
            await db.commit()

        await db.refresh(srv)
        return MCPDiscoveryResponse(
            server=_server_to_resp(srv),
            protocol_version=snapshot.protocol_version,
            server_info_name=snapshot.server_info_name,
            discovered_tools_count=len(persisted_tools),
            revalidation_flagged_count=revalidation_flagged,
            discovered_resources_count=len(snapshot.resources),
            discovered_prompts_count=len(snapshot.prompts),
            tools=[_tool_to_resp(t) for t in persisted_tools],
        )

    @staticmethod
    async def list_tools(
        db: AsyncSession,
        *,
        organization_id: str,
        server_id: str | None = None,
        workspace_id: str | None = None,
    ) -> list[MCPDiscoveredToolResponse]:
        stmt = (
            select(MCPDiscoveredTool)
            .where(MCPDiscoveredTool.organization_id == organization_id)
            .order_by(MCPDiscoveredTool.namespaced_name.asc())
        )
        if server_id is not None:
            stmt = stmt.where(MCPDiscoveredTool.server_id == server_id)
        if workspace_id is not None:
            stmt = stmt.where(MCPDiscoveredTool.workspace_id == workspace_id)
        rows = (await db.scalars(stmt)).all()
        return [_tool_to_resp(t) for t in rows]

    @staticmethod
    async def get_tool(
        db: AsyncSession, *, organization_id: str, tool_id: str
    ) -> MCPDiscoveredTool:
        tool = await db.scalar(
            select(MCPDiscoveredTool).where(
                MCPDiscoveredTool.id == tool_id,
                MCPDiscoveredTool.organization_id == organization_id,
            )
        )
        if tool is None:
            raise NotFoundError("MCP discovered tool not found in the active organization.")
        return tool

    @staticmethod
    async def update_tool_policy(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        tool_id: str,
        payload: MCPToolPolicyUpdateRequest,
    ) -> MCPDiscoveredToolResponse:
        tool = await MCPGatewayService.get_tool(
            db, organization_id=ctx.organization_id, tool_id=tool_id
        )
        if payload.risk_class is not None:
            tool.risk_class = payload.risk_class.value
        if payload.required_permission is not None:
            try:
                Permission(payload.required_permission)
            except ValueError as exc:
                raise ValidationDomainError(
                    f"Unknown permission '{payload.required_permission}'."
                ) from exc
            tool.required_permission = payload.required_permission
        if payload.requires_approval is not None:
            tool.requires_approval = payload.requires_approval
        if payload.approve_current_schema:
            tool.approved_schema_fingerprint = tool.schema_fingerprint
            tool.revalidation_required = False
        if payload.is_enabled is not None:
            if payload.is_enabled and tool.revalidation_required:
                raise ValidationDomainError(
                    "Cannot enable tool while schema revalidation is required. "
                    "Pass approve_current_schema=true after reviewing the tool schema."
                )
            tool.is_enabled = payload.is_enabled

        tool.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=tool.workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.tool.policy_updated",
                resource_type="mcp_tool",
                resource_id=tool.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="LOCAL",
                metadata={
                    "namespaced_name": tool.namespaced_name,
                    "risk_class": tool.risk_class,
                    "is_enabled": tool.is_enabled,
                    "requires_approval": tool.requires_approval,
                    "revalidation_required": tool.revalidation_required,
                },
            )
            await db.commit()

        await db.refresh(tool)
        return _tool_to_resp(tool)

    @staticmethod
    async def list_approvals(
        db: AsyncSession, *, organization_id: str, status: str | None = None
    ) -> list[MCPApprovalRequestResponse]:
        stmt = (
            select(MCPApprovalRequest)
            .where(MCPApprovalRequest.organization_id == organization_id)
            .order_by(MCPApprovalRequest.created_at.desc())
            .limit(50)
        )
        if status is not None:
            stmt = stmt.where(MCPApprovalRequest.status == status)
        rows = (await db.scalars(stmt)).all()
        return [_approval_to_resp(r) for r in rows]

    @staticmethod
    async def decide_approval(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: MCPApprovalDecisionRequest,
    ) -> MCPApprovalRequestResponse:
        appr = await db.scalar(
            select(MCPApprovalRequest).where(
                MCPApprovalRequest.id == approval_id,
                MCPApprovalRequest.organization_id == ctx.organization_id,
            )
        )
        if appr is None:
            raise NotFoundError("Approval request not found in the active organization.")
        if appr.status != ApprovalRequestStatus.PENDING.value:
            raise ConflictError(f"Approval request is already '{appr.status}' and cannot be re-decided.")
        if _ensure_utc(appr.expires_at) <= utcnow():
            appr.status = ApprovalRequestStatus.EXPIRED.value
            await db.commit()
            raise ConflictError("Approval request has expired.")

        appr.status = (
            ApprovalRequestStatus.APPROVED.value
            if payload.decision == "APPROVE"
            else ApprovalRequestStatus.REJECTED.value
        )
        appr.decided_by = ctx.user_id
        appr.decision_reason = payload.reason.strip()
        appr.decided_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=appr.workspace_id,
                actor_user_id=ctx.user_id,
                action=f"mcp.approval.{payload.decision.lower()}d",
                resource_type="mcp_approval_request",
                resource_id=appr.id,
                outcome=(
                    AuditOutcome.SUCCESS
                    if payload.decision == "APPROVE"
                    else AuditOutcome.DENIED
                ),
                request_id=ctx.request_id,
                execution_mode="LOCAL",
                metadata={
                    "tool_id": appr.tool_id,
                    "decision": payload.decision,
                    "reason": appr.decision_reason,
                },
            )
            await db.commit()

        await db.refresh(appr)
        return _approval_to_resp(appr)

    @staticmethod
    async def execute_tool(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        tool_id: str,
        payload: MCPToolExecuteRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        dns_resolver: DNSResolver | None = None,
    ) -> MCPExecutionResponse:
        started = time.perf_counter()
        tool = await MCPGatewayService.get_tool(
            db, organization_id=ctx.organization_id, tool_id=tool_id
        )
        server = await MCPGatewayService.get_server(
            db, organization_id=ctx.organization_id, server_id=tool.server_id
        )
        effective_ws = await _ensure_workspace(
            db,
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id if payload.workspace_id is not None else server.workspace_id,
        )

        # Validate arguments against stored schema before policy/execution
        validated_args = validate_arguments_against_schema(
            payload.arguments, dict(tool.input_schema_json or {})
        )
        redacted_args = redact_mcp_payload(validated_args)
        args_sha = compute_arguments_hash(validated_args)

        # Centralized policy evaluation (revalidated on EVERY execution, including approved ones!)
        policy_res = MCPPolicyEngine.evaluate(
            ctx=ctx,
            server=server,
            tool=tool,
            workspace_id=effective_ws,
        )

        if policy_res.decision == PolicyDecision.DENY:
            rec = MCPExecutionRecord(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=effective_ws,
                server_id=server.id,
                tool_id=tool.id,
                namespaced_tool_name=tool.namespaced_name,
                caller_user_id=ctx.user_id,
                agent_id=payload.agent_id,
                approval_request_id=payload.approval_request_id,
                request_id=ctx.request_id,
                environment_mode=server.environment_mode,
                policy_decision=PolicyDecision.DENY.value,
                status=MCPExecutionStatus.DENIED.value,
                duration_ms=int((time.perf_counter() - started) * 1000),
                arguments_summary_json=redacted_args,
                result_summary_json={},
                error_message=policy_res.reason,
                completed_at=utcnow(),
            )
            db.add(rec)
            await db.flush()
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=effective_ws,
                    actor_user_id=ctx.user_id,
                    action="mcp.tool.denied",
                    resource_type="mcp_execution",
                    resource_id=rec.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=server.environment_mode,
                    metadata={
                        "tool": tool.namespaced_name,
                        "risk_class": tool.risk_class,
                        "reason": policy_res.reason,
                    },
                )
                await db.commit()
            raise ForbiddenError(policy_res.reason)

        consumed_approval_id: str | None = None
        if policy_res.decision == PolicyDecision.REQUIRE_APPROVAL:
            if not payload.approval_request_id:
                # Create bound, single-use human approval request
                appr = MCPApprovalRequest(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=effective_ws,
                    server_id=server.id,
                    tool_id=tool.id,
                    requested_by=ctx.user_id,
                    action_summary=(
                        f"Execute MCP tool '{tool.namespaced_name}' ({tool.risk_class}) "
                        f"on server '{server.slug}'."
                    ),
                    arguments_sha256=args_sha,
                    schema_fingerprint=tool.schema_fingerprint,
                    arguments_preview_json=redacted_args,
                    status=ApprovalRequestStatus.PENDING.value,
                    expires_at=utcnow() + timedelta(minutes=settings.mcp_approval_ttl_minutes),
                )
                db.add(appr)
                await db.flush()
                from app.modules.approvals.models import (
                    ApprovalRiskLevel,
                    ApprovalSourceModule,
                )
                from app.modules.approvals.schemas import UnifiedApprovalCreateRequest
                from app.modules.approvals.service import UnifiedApprovalService

                await UnifiedApprovalService.register_request(
                    db,
                    ctx=ctx,
                    payload=UnifiedApprovalCreateRequest(
                        workspace_id=effective_ws,
                        source_module=ApprovalSourceModule.MCP_GATEWAY,
                        source_entity_type="mcp_approval_request",
                        source_entity_id=appr.id,
                        action_type=tool.namespaced_name,
                        title=f"MCP tool execution: {tool.namespaced_name}",
                        description=appr.action_summary,
                        risk_level=(
                            ApprovalRiskLevel.CRITICAL
                            if tool.risk_class in {"DESTRUCTIVE", "FINANCIAL_OR_HIGH_IMPACT"}
                            else ApprovalRiskLevel.HIGH
                        ),
                        payload=redacted_args,
                        prevent_self_approval=True,
                        idempotency_key=f"mcp:{appr.id}",
                    ),
                    settings=settings,
                    payload_sha256_override=args_sha,
                    expires_at_override=appr.expires_at,
                    commit=False,
                    emit_notification=False,
                )

                rec = MCPExecutionRecord(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=effective_ws,
                    server_id=server.id,
                    tool_id=tool.id,
                    namespaced_tool_name=tool.namespaced_name,
                    caller_user_id=ctx.user_id,
                    agent_id=payload.agent_id,
                    approval_request_id=appr.id,
                    request_id=ctx.request_id,
                    environment_mode=server.environment_mode,
                    policy_decision=PolicyDecision.REQUIRE_APPROVAL.value,
                    status=MCPExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value,
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    arguments_summary_json=redacted_args,
                    result_summary_json={"approval_request_id": appr.id},
                    error_message=policy_res.reason,
                    completed_at=utcnow(),
                )
                db.add(rec)
                await db.flush()
                async with AuditService.org_chain_guard(ctx.organization_id):
                    await AuditService.append_event(
                        db,
                        organization_id=ctx.organization_id,
                        workspace_id=effective_ws,
                        actor_user_id=ctx.user_id,
                        action="mcp.tool.approval_required",
                        resource_type="mcp_approval_request",
                        resource_id=appr.id,
                        outcome=AuditOutcome.DENIED,
                        request_id=ctx.request_id,
                        execution_mode=server.environment_mode,
                        metadata={
                            "tool": tool.namespaced_name,
                            "risk_class": tool.risk_class,
                            "approval_request_id": appr.id,
                        },
                    )
                    await db.commit()
                return _exec_to_resp(rec)

            # Validate bound, single-use approval token before execution
            appr_row = await db.scalar(
                select(MCPApprovalRequest).where(
                    MCPApprovalRequest.id == payload.approval_request_id,
                    MCPApprovalRequest.organization_id == ctx.organization_id,
                )
            )
            if appr_row is None:
                raise NotFoundError("Approval request not found in the active organization.")
            if appr_row.status == ApprovalRequestStatus.CONSUMED.value:
                raise ForbiddenError("Approval replay rejected: approval request was already consumed.")
            if appr_row.status != ApprovalRequestStatus.APPROVED.value:
                raise ForbiddenError(
                    f"Approval request is not approved (current status: {appr_row.status})."
                )
            if _ensure_utc(appr_row.expires_at) <= utcnow():
                appr_row.status = ApprovalRequestStatus.EXPIRED.value
                await db.commit()
                raise ForbiddenError("Approval request has expired and cannot be executed.")
            if appr_row.server_id != server.id or appr_row.tool_id != tool.id:
                raise ForbiddenError("Approval binding mismatch: approval is bound to a different server or tool.")
            if appr_row.workspace_id != effective_ws:
                raise ForbiddenError("Approval binding mismatch: workspace does not match approved scope.")
            if appr_row.arguments_sha256 != args_sha:
                raise ForbiddenError(
                    "Approval argument tampering detected: execution arguments differ from approved arguments."
                )
            if appr_row.schema_fingerprint != tool.schema_fingerprint:
                raise ForbiddenError(
                    "Tool schema changed since approval was granted; renewed approval is required."
                )

            # Consume approval atomically so it can NEVER be replayed
            appr_row.status = ApprovalRequestStatus.CONSUMED.value
            appr_row.consumed_at = utcnow()
            consumed_approval_id = appr_row.id

        # Execute over official MCP protocol transport (NO automatic retries for non-idempotent writes)
        vault_header = await _resolve_vault_bearer(
            db, ctx=ctx, server=server, vault_cipher=vault_cipher
        )
        exec_status = MCPExecutionStatus.COMPLETED.value
        result_summary: dict[str, Any] = {}
        error_message: str | None = None

        try:
            outcome = await MCPTransportClient.call_tool(
                transport_type=server.transport_type,
                environment_mode=server.environment_mode,
                connection_config=dict(server.connection_config_json or {}),
                tool_name=tool.raw_tool_name,
                arguments=validated_args,
                settings=settings,
                vault_auth_header=vault_header,
                timeout_seconds=server.timeout_seconds,
                dns_resolver=dns_resolver,
            )
            if outcome.is_error:
                # Never report an action as successful if MCP server returned is_error=True
                exec_status = MCPExecutionStatus.FAILED.value
                error_message = f"MCP server returned tool error: {outcome.content_text[:400]}"
                result_summary = {
                    "is_error": True,
                    "content": redact_mcp_payload(outcome.content_text, max_str_len=1200),
                }
            else:
                result_summary = {
                    "is_error": False,
                    "content": redact_mcp_payload(outcome.content_text, max_str_len=2000),
                    "structured_content": redact_mcp_payload(outcome.structured_content),
                    "raw_bytes": outcome.raw_bytes,
                }
        except TimeoutError:
            exec_status = MCPExecutionStatus.TIMED_OUT.value
            error_message = (
                f"MCP tool execution timed out after {server.timeout_seconds} second(s)."
            )
        except asyncio.CancelledError:
            exec_status = MCPExecutionStatus.CANCELLED.value
            error_message = "MCP tool execution was cancelled."
        except (MCPProtocolError, AppError, OSError, RuntimeError) as exc:
            exec_status = MCPExecutionStatus.FAILED.value
            error_message = str(getattr(exc, "detail", exc))[:500]

        rec = MCPExecutionRecord(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=effective_ws,
            server_id=server.id,
            tool_id=tool.id,
            namespaced_tool_name=tool.namespaced_name,
            caller_user_id=ctx.user_id,
            agent_id=payload.agent_id,
            approval_request_id=consumed_approval_id,
            request_id=ctx.request_id,
            environment_mode=server.environment_mode,
            policy_decision=policy_res.decision.value,
            status=exec_status,
            duration_ms=int((time.perf_counter() - started) * 1000),
            arguments_summary_json=redacted_args,
            result_summary_json=result_summary,
            error_message=error_message,
            completed_at=utcnow(),
        )
        db.add(rec)
        await db.flush()

        audit_outcome = (
            AuditOutcome.SUCCESS
            if exec_status == MCPExecutionStatus.COMPLETED.value
            else AuditOutcome.FAILURE
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=effective_ws,
                actor_user_id=ctx.user_id,
                action="mcp.tool.executed",
                resource_type="mcp_execution",
                resource_id=rec.id,
                outcome=audit_outcome,
                request_id=ctx.request_id,
                execution_mode=server.environment_mode,
                metadata={
                    "tool": tool.namespaced_name,
                    "risk_class": tool.risk_class,
                    "status": exec_status,
                    "approval_request_id": consumed_approval_id,
                    "duration_ms": rec.duration_ms,
                },
            )
            await db.commit()

        return _exec_to_resp(rec)

    @staticmethod
    async def list_executions(
        db: AsyncSession,
        *,
        organization_id: str,
        server_id: str | None = None,
        limit: int = 30,
    ) -> list[MCPExecutionResponse]:
        stmt = (
            select(MCPExecutionRecord)
            .where(MCPExecutionRecord.organization_id == organization_id)
            .order_by(MCPExecutionRecord.created_at.desc())
            .limit(limit)
        )
        if server_id is not None:
            stmt = stmt.where(MCPExecutionRecord.server_id == server_id)
        rows = (await db.scalars(stmt)).all()
        return [_exec_to_resp(r) for r in rows]

    @staticmethod
    async def list_exposures(
        db: AsyncSession, *, organization_id: str, settings: Settings
    ) -> list[MCPExposurePolicyResponse]:
        stored_rows = list(
            (
                await db.scalars(
                    select(MCPExposurePolicy).where(
                        MCPExposurePolicy.organization_id == organization_id
                    )
                )
            ).all()
        )
        stored_map = {r.capability_key: r for r in stored_rows}
        out: list[MCPExposurePolicyResponse] = []
        for cap_key, spec in EXPOSABLE_NEXORA_CAPABILITIES.items():
            row = stored_map.get(cap_key)
            out.append(
                MCPExposurePolicyResponse(
                    capability_key=cap_key,
                    exposed_tool_name=spec.exposed_tool_name,
                    description=spec.description,
                    risk_class=spec.risk_class.value,
                    required_permission=spec.required_permission.value,
                    is_enabled=bool(row.is_enabled) if row else False,
                    exposure_mode=settings.mcp_server_exposure_mode,
                    workspace_id=row.workspace_id if row else None,
                    availability_note=(
                        "LOCAL_ONLY: Exposed only to authorized local MCP callers; unauthenticated remote MCP exposure is disabled."
                    ),
                )
            )
        return out

    @staticmethod
    async def update_exposure(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        capability_key: str,
        payload: MCPExposureUpdateRequest,
        settings: Settings,
    ) -> MCPExposurePolicyResponse:
        spec = EXPOSABLE_NEXORA_CAPABILITIES.get(capability_key)
        if spec is None:
            raise ValidationDomainError(
                f"Capability '{capability_key}' is NOT in NEXORA's safe MCP exposure allowlist. "
                "Vault secrets, raw database access, audit internals, and unapproved writes cannot be exposed."
            )
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        row = await db.scalar(
            select(MCPExposurePolicy).where(
                MCPExposurePolicy.organization_id == ctx.organization_id,
                MCPExposurePolicy.capability_key == capability_key,
            )
        )
        if row is None:
            row = MCPExposurePolicy(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                capability_key=cap_key if (cap_key := capability_key) else capability_key,
                exposed_tool_name=spec.exposed_tool_name,
                description=spec.description,
                risk_class=spec.risk_class.value,
                required_permission=spec.required_permission.value,
                is_enabled=payload.is_enabled,
                exposure_mode=settings.mcp_server_exposure_mode,
                updated_by=ctx.user_id,
            )
            db.add(row)
        else:
            row.is_enabled = payload.is_enabled
            row.workspace_id = ws_id
            row.exposure_mode = settings.mcp_server_exposure_mode
            row.updated_by = ctx.user_id
            row.updated_at = utcnow()

        await db.flush()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                action="mcp.exposure.updated",
                resource_type="mcp_exposure_policy",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="LOCAL",
                metadata={
                    "capability_key": capability_key,
                    "exposed_tool_name": spec.exposed_tool_name,
                    "is_enabled": payload.is_enabled,
                    "exposure_mode": settings.mcp_server_exposure_mode,
                },
            )
            await db.commit()

        return MCPExposurePolicyResponse(
            capability_key=spec.capability_key,
            exposed_tool_name=spec.exposed_tool_name,
            description=spec.description,
            risk_class=spec.risk_class.value,
            required_permission=spec.required_permission.value,
            is_enabled=row.is_enabled,
            exposure_mode=row.exposure_mode,
            workspace_id=row.workspace_id,
            availability_note=(
                "LOCAL_ONLY: Exposed only to authorized local MCP callers; unauthenticated remote MCP exposure is disabled."
            ),
        )

    @staticmethod
    async def probe_outbound_nexora_mcp_server(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        workspace_id: str | None = None,
        tool_name: str | None = None,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a protocol-level check against NEXORA's authorized outbound MCP Server."""
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )
        enabled_policies = list(
            (
                await db.scalars(
                    select(MCPExposurePolicy).where(
                        MCPExposurePolicy.organization_id == ctx.organization_id,
                        MCPExposurePolicy.is_enabled.is_(True),
                    )
                )
            ).all()
        )
        srv = build_nexora_mcp_server(
            db,
            ctx=ctx,
            workspace_id=ws_id,
            settings=settings,
            enabled_policies=enabled_policies,
        )
        return await call_nexora_mcp_server_in_memory(
            srv, tool_name=tool_name, arguments=arguments
        )
