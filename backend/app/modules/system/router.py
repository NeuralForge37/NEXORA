"""System health, environment summary, and business-facing Capability Catalog endpoints."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.vault.models import VaultSecret
from app.modules.workspaces.models import Workspace, WorkspaceStatus

system_router = APIRouter(tags=["System & Capabilities"])


@system_router.get("/health/live")
async def health_live(request: Request):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    return build_envelope(
        {"status": "alive", "service": settings.app_name, "version": settings.app_version},
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@system_router.get("/health/ready")
async def health_ready(request: Request):
    req_id = getattr(request.state, "request_id", request_id_ctx.get())
    settings = request.app.state.settings
    db_ok = await request.app.state.db_manager.check_connectivity()
    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "type": "https://nexora.local/errors/service-unavailable",
                "title": "Service Unavailable",
                "status": 503,
                "detail": "Database connectivity check failed.",
                "instance": str(request.url.path),
                "correlation_id": req_id,
            },
            media_type="application/problem+json",
            headers={"X-Request-ID": req_id},
        )
    return build_envelope(
        {
            "status": "ready",
            "database_backend": settings.database_backend,
            "execution_mode": settings.default_execution_mode,
        },
        request_id=req_id,
        execution_mode=settings.default_execution_mode,
    )


@system_router.get("/system/environment")
async def get_environment_status(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.SYSTEM_READ))],
):
    settings = request.app.state.settings
    return build_envelope(
        {
            "app_name": settings.app_name,
            "app_version": settings.app_version,
            "app_env": settings.app_env,
            "execution_mode": settings.default_execution_mode,
            "database_backend": settings.database_backend,
            "vault_algorithm": "AES-256-GCM",
            "vault_key_version": settings.vault_key_version,
            "rate_limiter_mode": (
                "in_memory_single_process" if settings.rate_limit_enabled else "disabled"
            ),
            "cors_origins_count": len(settings.cors_origins),
        },
        request_id=ctx.request_id,
        execution_mode=settings.default_execution_mode,
    )


@system_router.get("/capabilities")
async def list_capability_catalog(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.CAPABILITIES_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Return business-friendly capabilities hiding technical plumbing unless requested."""
    active_ws_count = int(
        (
            await db.execute(
                select(func.count(Workspace.id)).where(
                    Workspace.organization_id == ctx.organization_id,
                    Workspace.status == WorkspaceStatus.ACTIVE.value,
                )
            )
        ).scalar_one()
    )
    providers_in_vault = set(
        (
            await db.execute(
                select(VaultSecret.provider).where(
                    VaultSecret.organization_id == ctx.organization_id
                )
            )
        )
        .scalars()
        .all()
    )

    has_workspace = active_ws_count > 0
    catalog: list[dict[str, Any]] = [
        {
            "key": "ai-customer-support",
            "title": "AI Customer Support Assistant",
            "category": "Customer Experience",
            "business_problem": "Answer recurring customer inquiries consistently with human approval before sensitive replies.",
            "stage_target": "Stage 4 & Stage 7",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["workspaces:read", "capabilities:read"],
            "required_integrations": ["AI Provider (Gemini or Simulator)"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "AI provider key stored in Vault (optional in SIMULATION)", "met": "gemini" in providers_in_vault},
            ],
            "technical_details": {
                "modules": ["Module 5: AI Agent Engine", "Module 16: Human Approval Center"],
                "adapters": ["SimulationLLMProvider", "google-genai GeminiLLMProvider"],
            },
        },
        {
            "key": "document-intelligence",
            "title": "Company Document Intelligence",
            "category": "Knowledge & Research",
            "business_problem": "Turn PDFs, policies, and SOPs into cited answers so teams stop searching folders manually.",
            "stage_target": "Stage 4",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["workspaces:read", "capabilities:read"],
            "required_integrations": ["Built-in Document Indexer"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
            ],
            "technical_details": {
                "modules": ["Module 6: RAG Knowledge System"],
                "storage": ["pgvector (Production/CI)", "SQLite cosine fallback (Local 8 GB RAM)"],
            },
        },
        {
            "key": "crm-sales-automation",
            "title": "CRM & Lead Follow-Up Automation",
            "category": "Revenue Operations",
            "business_problem": "Track leads and deals cleanly, qualify incoming requests, and draft follow-ups automatically.",
            "stage_target": "Stage 3 & Stage 6",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["workspaces:read", "vault:read_meta"],
            "required_integrations": ["Built-in CRM", "Google Workspace (Optional)"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "Google Workspace credential in Vault (for live Gmail/Sheets)", "met": "google_workspace" in providers_in_vault},
            ],
            "technical_details": {
                "modules": ["Module 2: CRM Management", "Module 10: Workflow Automation Center"],
                "engines": ["Transactional Outbox", "n8n / Make / Zapier adapters"],
            },
        },
        {
            "key": "whatsapp-business-assistant",
            "title": "WhatsApp Business AI Channel",
            "category": "Messaging",
            "business_problem": "Receive customer WhatsApp inquiries, qualify intent, and send human-approved responses.",
            "stage_target": "Stage 7",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["workspaces:read", "vault:read_meta"],
            "required_integrations": ["WhatsApp Business Cloud API"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "WhatsApp token stored in Vault (required for SANDBOX/LIVE)", "met": "whatsapp" in providers_in_vault},
            ],
            "technical_details": {
                "modules": ["Module 11: WhatsApp Business Hub", "Module 18: Audit Trail"],
                "security": ["X-Hub-Signature-256 HMAC verification", "Prompt injection guardrails"],
            },
        },
        {
            "key": "operations-workflow-automation",
            "title": "Cross-App Operations Automation",
            "category": "Operations",
            "business_problem": "Connect business events to multi-step approvals and back-office updates without manual copy-paste.",
            "stage_target": "Stage 5 & Stage 6",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["workspaces:read", "vault:read_meta"],
            "required_integrations": ["Workflow Runner (n8n / Make / Zapier)", "MCP Tools"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "Automation webhook credential in Vault (for SANDBOX/LIVE)", "met": bool({"n8n", "make", "zapier"} & providers_in_vault)},
            ],
            "technical_details": {
                "modules": ["Module 9: MCP Gateway", "Module 10: Workflow Automation Center"],
                "protocols": ["MCP Python SDK v2.x", "HMAC Webhooks + SSRF Guard"],
            },
        },
        {
            "key": "executive-reporting-insights",
            "title": "Executive Reporting & Governance",
            "category": "Analytics & Compliance",
            "business_problem": "Monitor team operations, AI reliability, and tamper-evident audit history in one executive view.",
            "stage_target": "Stage 2 (Audit Active) & Stage 9",
            "status": "ACTIVE_FOUNDATION",
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": request.app.state.settings.default_execution_mode,
            "required_permissions": ["audit:read"],
            "required_integrations": ["Built-in Audit & Telemetry"],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "Tamper-evident Audit Trail initialized", "met": True},
            ],
            "technical_details": {
                "modules": ["Module 1: Executive Dashboard", "Module 18: Audit Trail", "Module 25: Analytics"],
                "controls": ["SHA-256 hash chain", "Secret/PII log redaction"],
            },
        },
    ]

    return build_envelope(
        catalog,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
