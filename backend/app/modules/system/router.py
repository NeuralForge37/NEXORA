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
from app.modules.crm.models import CRMCompany, CRMOpportunity
from app.modules.operations.models import OpsTask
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
    crm_company_count = int(
        (
            await db.execute(
                select(func.count(CRMCompany.id)).where(
                    CRMCompany.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    crm_opp_count = int(
        (
            await db.execute(
                select(func.count(CRMOpportunity.id)).where(
                    CRMOpportunity.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    ops_task_count = int(
        (
            await db.execute(
                select(func.count(OpsTask.id)).where(
                    OpsTask.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )

    has_workspace = active_ws_count > 0
    default_mode = request.app.state.settings.default_execution_mode

    catalog: list[dict[str, Any]] = [
        # ---- STAGE 3 LIVE BUSINESS CAPABILITIES ----
        {
            "key": "crm-management",
            "title": "CRM Management",
            "category": "Revenue Operations",
            "business_problem": "Customer accounts, contacts, and leads are scattered across spreadsheets with no shared activity timeline.",
            "expected_outcome": "Centralized tenant-isolated directory for companies, contacts, leads, notes, and follow-up activities with duplicate protection.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/crm",
            "required_permissions": ["crm:read", "crm:write"],
            "required_integrations": ["Built-in NEXORA Database"],
            "configuration_requirements": ["Active organization and workspace"],
            "limitations": [
                "External email/WhatsApp sync is scheduled for Stages 6-7.",
                "Local development runs on SQLite fallback; production uses PostgreSQL 16.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one company account recorded", "met": crm_company_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 2: CRM Management", "Module 18: Audit Trail"],
                "endpoints": ["/api/v1/crm/companies", "/api/v1/crm/contacts", "/api/v1/crm/leads"],
            },
        },
        {
            "key": "sales-pipeline",
            "title": "Sales Pipeline & Lead Conversion",
            "category": "Revenue Operations",
            "business_problem": "Teams lose track of deal stages, expected revenue, and lead-to-opportunity handoffs.",
            "expected_outcome": "Controlled pipeline stages with Decimal revenue tracking, probability weighting, and atomic lead conversion.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/crm",
            "required_permissions": ["crm:read", "crm:write"],
            "required_integrations": ["Built-in CRM Engine"],
            "configuration_requirements": ["Active workspace and CRM permissions"],
            "limitations": [
                "Multi-currency FX conversion is not enabled; amounts are stored with explicit currency codes.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one sales opportunity tracked", "met": crm_opp_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 2: CRM Management"],
                "endpoints": ["/api/v1/crm/opportunities", "/api/v1/crm/pipeline", "/api/v1/crm/leads/{id}/convert"],
            },
        },
        {
            "key": "business-operations",
            "title": "Business Operations & Workflows",
            "category": "Operations",
            "business_problem": "Operational requests move ad hoc without controlled workflow rules, projects, or audit visibility.",
            "expected_outcome": "Structured operational projects and customizable status transition workflows enforced at the API layer.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/operations",
            "required_permissions": ["ops:read", "ops:write", "ops:manage"],
            "required_integrations": ["Built-in Operations Engine"],
            "configuration_requirements": ["Active workspace"],
            "limitations": [
                "External notification delivery (email/Slack) is simulated internally until Stage 7 communication providers are configured.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
            ],
            "technical_details": {
                "modules": ["Module 3: Business Operations Management"],
                "endpoints": ["/api/v1/ops/workflows", "/api/v1/ops/projects"],
            },
        },
        {
            "key": "task-management",
            "title": "Task, Subtask & Workload Management",
            "category": "Operations",
            "business_problem": "Managers cannot see who owns open work, which deliverables are overdue, or task history.",
            "expected_outcome": "Tenant-isolated tasks, subtasks, due-date overdue detection, member assignment, and comment threads.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/operations",
            "required_permissions": ["ops:read", "ops:write", "ops:assign"],
            "required_integrations": ["Built-in Operations Engine"],
            "configuration_requirements": ["Active organization members for task assignment"],
            "limitations": [
                "Recurring scheduled tasks and external calendar sync are not part of Stage 3.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one operational task created", "met": ops_task_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 3: Business Operations Management"],
                "endpoints": ["/api/v1/ops/tasks", "/api/v1/ops/tasks/{id}/transition", "/api/v1/ops/tasks/{id}/assign"],
            },
        },
        {
            "key": "data-import-export",
            "title": "Safe CSV Data Import & Export",
            "category": "Data Governance",
            "business_problem": "Manual bulk entry is slow while unsafe spreadsheets risk corrupted data and formula-injection attacks.",
            "expected_outcome": "Validated CSV preview, column mapping, transactional rollback on errors, duplicate control, and formula-safe CSV exports.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/data",
            "required_permissions": ["data:import", "data:export"],
            "required_integrations": ["Built-in CSV Security Validator"],
            "configuration_requirements": ["UTF-8 .csv files up to 2 MB and 2,000 rows per batch"],
            "limitations": [
                "Supports CSV only (no Excel .xlsx macros). Never silently overwrites existing business records.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
            ],
            "technical_details": {
                "modules": ["Module 19: Data Management"],
                "security": ["Path traversal check", "Magic-byte & UTF-8 validation", "Formula injection neutralization"],
            },
        },
        {
            "key": "executive-dashboard",
            "title": "Executive Dashboard",
            "category": "Analytics & Compliance",
            "business_problem": "Leadership lacks a real-time view of customer growth, open pipeline value, overdue tasks, and team workload.",
            "expected_outcome": "Single authorized executive view computed directly from live database records with honest empty states.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/dashboard",
            "required_permissions": ["dashboard:read"],
            "required_integrations": ["Built-in SQL Aggregation Engine"],
            "configuration_requirements": ["Active workspace; optional date range filter (max 365 days)"],
            "limitations": [
                "Period comparisons appear only when an explicit date range and prior historical records exist.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "Tamper-evident Audit Trail initialized", "met": True},
            ],
            "technical_details": {
                "modules": ["Module 1: Executive Dashboard", "Module 18: Audit Trail"],
                "endpoints": ["/api/v1/dashboard/summary"],
            },
        },
        {
            "key": "business-reporting",
            "title": "Business Reporting & Analytics",
            "category": "Analytics & Compliance",
            "business_problem": "Teams waste hours manually compiling pipeline, conversion, account, and task performance spreadsheets.",
            "expected_outcome": "Five standardized business reports with date-range filtering, transparent metric formulas, and audited CSV exports.",
            "stage_target": "Stage 3 (Operational)",
            "status": "ACTIVE",
            "availability_state": "LIVE",
            "supported_modes": ["LIVE"],
            "active_mode": "LIVE",
            "route_path": "/reports",
            "required_permissions": ["reports:read", "reports:export"],
            "required_integrations": ["Built-in Reporting Engine"],
            "configuration_requirements": ["Date range <= 365 days"],
            "limitations": [
                "Deterministic historical reporting only; no predictive ML forecasting or AI narrative insights yet (planned for Stage 4+).",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
            ],
            "technical_details": {
                "modules": ["Module 25: Business Reporting & Analytics"],
                "endpoints": [
                    "/api/v1/reports/sales-pipeline",
                    "/api/v1/reports/lead-conversion",
                    "/api/v1/reports/accounts",
                    "/api/v1/reports/task-performance",
                    "/api/v1/reports/operational-summary",
                ],
            },
        },
        # ---- STAGE 4-7 PLANNED / SIMULATION CAPABILITIES (HONESTLY LABELED) ----
        {
            "key": "ai-customer-support",
            "title": "AI Customer Support Assistant",
            "category": "Customer Experience",
            "business_problem": "Answer recurring customer inquiries consistently with human approval before sensitive replies.",
            "expected_outcome": "AI-assisted response drafting backed by RAG citations and human approval gates.",
            "stage_target": "Stage 4 & Stage 7 (Planned)",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "availability_state": default_mode,
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": default_mode,
            "route_path": None,
            "required_permissions": ["workspaces:read", "capabilities:read"],
            "required_integrations": ["AI Provider (Gemini or Simulator)"],
            "configuration_requirements": ["Stage 4 AI Agent Engine implementation"],
            "limitations": ["Not yet operational in Stage 3; scheduled for Stage 4."],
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
            "expected_outcome": "Cited knowledge answers grounded in organization documents.",
            "stage_target": "Stage 4 (Planned)",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "availability_state": default_mode,
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": default_mode,
            "route_path": None,
            "required_permissions": ["workspaces:read", "capabilities:read"],
            "required_integrations": ["Built-in Document Indexer"],
            "configuration_requirements": ["Stage 4 RAG Knowledge System"],
            "limitations": ["Not yet operational in Stage 3; scheduled for Stage 4."],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
            ],
            "technical_details": {
                "modules": ["Module 6: RAG Knowledge System"],
                "storage": ["pgvector (Production/CI)", "SQLite cosine fallback (Local 8 GB RAM)"],
            },
        },
        {
            "key": "whatsapp-business-assistant",
            "title": "WhatsApp Business AI Channel",
            "category": "Messaging",
            "business_problem": "Receive customer WhatsApp inquiries, qualify intent, and send human-approved responses.",
            "expected_outcome": "Controlled WhatsApp support linked to CRM and Audit Trail.",
            "stage_target": "Stage 7 (Planned)",
            "status": "PLANNED_FOUNDATION_READY" if has_workspace else "NEEDS_WORKSPACE",
            "availability_state": default_mode,
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": default_mode,
            "route_path": None,
            "required_permissions": ["workspaces:read", "vault:read_meta"],
            "required_integrations": ["WhatsApp Business Cloud API"],
            "configuration_requirements": ["Meta WhatsApp Sandbox/Live credentials in Vault"],
            "limitations": ["Not yet operational in Stage 3; scheduled for Stage 7."],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "WhatsApp token stored in Vault (required for SANDBOX/LIVE)", "met": "whatsapp" in providers_in_vault},
            ],
            "technical_details": {
                "modules": ["Module 11: WhatsApp Business Hub", "Module 18: Audit Trail"],
                "security": ["X-Hub-Signature-256 HMAC verification", "Prompt injection guardrails"],
            },
        },
    ]

    return build_envelope(
        catalog,
        request_id=ctx.request_id,
        execution_mode=default_mode,
    )
