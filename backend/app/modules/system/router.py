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
from app.modules.agents.models import AIAgent
from app.modules.crm.models import CRMCompany, CRMOpportunity
from app.modules.evaluations.models import EvalDataset
from app.modules.integrations.models import APIConnector, WebhookEndpoint
from app.modules.marketplace.models import AutomationProviderConnection
from app.modules.mcp_gateway.models import MCPExposurePolicy, MCPServerRegistration
from app.modules.operations.models import OpsTask
from app.modules.prompts.models import PromptTemplate
from app.modules.rag.models import DocumentStatus, RAGDocument
from app.modules.vault.models import VaultSecret
from app.modules.workflows.models import AutomationWorkflow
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
            "llm_provider": settings.llm_provider,
            "gemini_configured": bool(
                settings.gemini_api_key.strip()
                and not settings.gemini_api_key.strip().startswith("CHANGE_ME")
            ),
            "vector_store_backend": (
                "pgvector_store"
                if settings.database_backend == "postgresql_pgvector"
                else "sqlite_vector_store"
            ),
            "mcp_stdio_enabled": settings.mcp_stdio_enabled,
            "mcp_remote_allowed_hosts_count": len(settings.mcp_remote_allowed_hosts),
            "mcp_server_exposure_mode": settings.mcp_server_exposure_mode,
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
    ai_agent_count = int(
        (
            await db.execute(
                select(func.count(AIAgent.id)).where(
                    AIAgent.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    rag_doc_count = int(
        (
            await db.execute(
                select(func.count(RAGDocument.id)).where(
                    RAGDocument.organization_id == ctx.organization_id,
                    RAGDocument.status == DocumentStatus.INDEXED.value,
                )
            )
        ).scalar_one()
    )
    prompt_tpl_count = int(
        (
            await db.execute(
                select(func.count(PromptTemplate.id)).where(
                    PromptTemplate.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    eval_ds_count = int(
        (
            await db.execute(
                select(func.count(EvalDataset.id)).where(
                    EvalDataset.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    mcp_server_count = int(
        (
            await db.execute(
                select(func.count(MCPServerRegistration.id)).where(
                    MCPServerRegistration.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    mcp_exposure_enabled_count = int(
        (
            await db.execute(
                select(func.count(MCPExposurePolicy.id)).where(
                    MCPExposurePolicy.organization_id == ctx.organization_id,
                    MCPExposurePolicy.is_enabled.is_(True),
                )
            )
        ).scalar_one()
    )
    workflow_count = int(
        (
            await db.execute(
                select(func.count(AutomationWorkflow.id)).where(
                    AutomationWorkflow.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    connector_count = int(
        (
            await db.execute(
                select(func.count(APIConnector.id)).where(
                    APIConnector.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    webhook_count = int(
        (
            await db.execute(
                select(func.count(WebhookEndpoint.id)).where(
                    WebhookEndpoint.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )
    provider_conn_count = int(
        (
            await db.execute(
                select(func.count(AutomationProviderConnection.id)).where(
                    AutomationProviderConnection.organization_id == ctx.organization_id
                )
            )
        ).scalar_one()
    )

    has_workspace = active_ws_count > 0
    settings = request.app.state.settings
    default_mode = settings.default_execution_mode
    gemini_configured = bool(
        settings.gemini_api_key.strip()
        and not settings.gemini_api_key.strip().startswith("CHANGE_ME")
    )
    ai_active_mode = (
        "LIVE" if (settings.llm_provider == "gemini" and gemini_configured) else "SIMULATION"
    )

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
        # ---- STAGE 4 AI CORE & KNOWLEDGE INTELLIGENCE (SIMULATION BY DEFAULT; OPTIONAL GEMINI) ----
        {
            "key": "ai-agent-engine",
            "title": "AI Agent Engine & Controlled Tool Calling",
            "category": "AI Operations",
            "business_problem": "Teams need bounded AI assistants that inspect authorized CRM, operations, and knowledge data without risking uncontrolled external actions.",
            "expected_outcome": "Permission-aware AI agents with validated structured output, step-by-step audit traces, strict round/tool limits, and human approval gates.",
            "stage_target": "Stage 4 (Operational in SIMULATION)",
            "status": "ACTIVE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/agents",
            "required_permissions": ["agents:read", "agents:manage", "agents:run"],
            "required_integrations": ["SimulationLLMProvider (Offline Default)", "Optional Google Gemini API (google-genai)"],
            "configuration_requirements": [
                "Works offline in SIMULATION mode without external API keys",
                "Optional live Gemini requires explicit GEMINI_API_KEY configuration",
            ],
            "limitations": [
                "Default SimulationLLMProvider is deterministic offline mode and is NOT a real external LLM.",
                "Sensitive write tools are blocked for Human-in-the-Loop approval; arbitrary shell/HTTP tools are prohibited.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one AI agent configured", "met": ai_agent_count > 0},
                {"label": "Optional Gemini API key configured (only for LIVE mode)", "met": gemini_configured or ("gemini" in providers_in_vault)},
            ],
            "technical_details": {
                "modules": ["Module 5: AI Agent Engine", "Module 18: Audit Trail"],
                "adapters": ["SimulationLLMProvider", "google-genai GeminiLLMProvider"],
                "endpoints": ["/api/v1/agents", "/api/v1/agents/{id}/run", "/api/v1/agents/tools/catalog"],
            },
        },
        {
            "key": "multi-agent-operations",
            "title": "Multi-Agent Coordinator & Specialist Ops",
            "category": "AI Operations",
            "business_problem": "Complex operations require combining CRM, task, and knowledge checks without letting autonomous agents loop endlessly or modify production.",
            "expected_outcome": "Controlled Coordinator -> bounded Specialist delegation with strict max delegation limits, structured evidence synthesis, and automatic sensitive-action blocking.",
            "stage_target": "Stage 4 (Operational in SIMULATION)",
            "status": "ACTIVE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/agents",
            "required_permissions": ["agents:read", "agents:run"],
            "required_integrations": ["Built-in Multi-Agent Coordinator"],
            "configuration_requirements": ["At least 1 COORDINATOR agent and 1+ SPECIALIST agents"],
            "limitations": [
                "Delegation depth is strictly bounded (max 3 specialists per run).",
                "Destructive, production, financial, or external customer messaging intents are blocked for human approval.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "Coordinator and specialist agents configured", "met": ai_agent_count >= 2},
            ],
            "technical_details": {
                "modules": ["Workflow 5: Multi-Agent Operations", "Module 5: AI Agent Engine"],
                "endpoints": ["/api/v1/agents/multi-run", "/api/v1/agents/multi-runs"],
            },
        },
        {
            "key": "document-intelligence",
            "title": "Company Document Intelligence (RAG)",
            "category": "Knowledge & Research",
            "business_problem": "Turn company policies, SOPs, and operational notes into cited answers without leaking data across organizations or workspaces.",
            "expected_outcome": "Tenant- and workspace-isolated document chunking, vector search, prompt-injection boundaries, and honest grounded answers with citations.",
            "stage_target": "Stage 4 (Operational in SIMULATION)",
            "status": "ACTIVE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/knowledge",
            "required_permissions": ["rag:read", "rag:write", "rag:delete"],
            "required_integrations": ["Built-in Document Indexer & Vector Store"],
            "configuration_requirements": [
                "Offline default uses SQLiteVectorStore + DeterministicHashEmbeddingProvider",
                "Production/CI supports PostgreSQL + pgvector and optional Gemini embeddings",
            ],
            "limitations": [
                "Local offline mode uses a deterministic test hash embedder (not a semantic neural model).",
                "PostgreSQL pgvector adapter is prepared for CI/production and not runtime-tested on local SQLite.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one knowledge document indexed", "met": rag_doc_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 6: RAG Knowledge System", "Workflow 3: Document Intelligence"],
                "storage": ["SQLiteVectorStore (Local 8 GB RAM)", "PgVectorStore (Production/CI)"],
                "endpoints": ["/api/v1/rag/documents", "/api/v1/rag/query", "/api/v1/rag/answer"],
            },
        },
        {
            "key": "prompt-engineering-studio",
            "title": "Prompt Engineering Studio",
            "category": "AI Operations",
            "business_problem": "Ad-hoc prompt edits break agent outputs with no version history, diff audit, variable validation, or rollback safety.",
            "expected_outcome": "Versioned prompt templates with immutable published releases, safe data-only {{variable}} rendering, unified diffs, and controlled test runs.",
            "stage_target": "Stage 4 (Operational in SIMULATION)",
            "status": "ACTIVE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/prompts",
            "required_permissions": ["prompts:read", "prompts:manage", "prompts:publish"],
            "required_integrations": ["Built-in Prompt Registry"],
            "configuration_requirements": ["Active organization; secrets are strictly rejected inside prompt bodies"],
            "limitations": [
                "Prompt test runs use SimulationLLMProvider by default unless Gemini is explicitly configured.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one prompt template created", "met": prompt_tpl_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 7: Prompt Engineering Studio"],
                "endpoints": ["/api/v1/prompts", "/api/v1/prompts/{id}/versions", "/api/v1/prompts/{id}/compare", "/api/v1/prompts/{id}/test"],
            },
        },
        {
            "key": "ai-evaluation-testing",
            "title": "AI Evaluation & Regression Testing",
            "category": "AI Operations",
            "business_problem": "Teams deploy prompt or agent updates blindly without checking structured output, tool routing, citations, or prompt-injection safety.",
            "expected_outcome": "Reproducible evaluation datasets, pass/fail checks, version regression comparison, and honest SIMULATION_BASED vs REAL_PROVIDER labeling.",
            "stage_target": "Stage 4 (Operational in SIMULATION)",
            "status": "ACTIVE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/evaluations",
            "required_permissions": ["evals:read", "evals:run"],
            "required_integrations": ["Built-in Deterministic Evaluator"],
            "configuration_requirements": ["Evaluation dataset with at least one test case"],
            "limitations": [
                "SIMULATION_BASED runs verify pipeline, schema, tool-routing, and safety contracts offline; they do NOT prove real LLM factual accuracy.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one evaluation dataset created", "met": eval_ds_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 8: AI Evaluation & Testing"],
                "endpoints": ["/api/v1/evals/datasets", "/api/v1/evals/runs", "/api/v1/evals/compare"],
            },
        },
        # ---- STAGE 5 MCP GATEWAY & TOOL GOVERNANCE (LOCAL PROTOCOL VERIFIED; REMOTE REQUIRES ALLOWLIST & APPROVAL) ----
        {
            "key": "mcp-gateway-client",
            "title": "MCP Gateway & External Tool Governance",
            "category": "Integrations & Protocol",
            "business_problem": "Connect NEXORA and AI agents to existing business systems over MCP without surrendering RBAC, tenant isolation, SSRF defense, or human approval control.",
            "expected_outcome": "Controlled MCP server registration, approval lifecycle, namespaced tool discovery, schema-drift revalidation, 6-tier risk policy engine, and single-use bound approvals.",
            "stage_target": "Stage 5 (Local Protocol Verified / Remote Allowlist Required)",
            "status": "ACTIVE",
            "availability_state": "SIMULATION",
            "supported_modes": ["SIMULATION", "LOCAL", "SANDBOX", "LIVE"],
            "active_mode": "LOCAL",
            "works_offline": True,
            "route_path": "/mcp",
            "required_permissions": [
                "mcp:servers:read",
                "mcp:servers:register",
                "mcp:servers:approve",
                "mcp:tools:discover",
                "mcp:tools:execute",
                "mcp:policies:manage",
            ],
            "required_integrations": [
                "Official Python MCP SDK (mcp==2.3.0)",
                "Streamable HTTP (HTTPS + host allowlist) or explicitly allowlisted stdio",
            ],
            "configuration_requirements": [
                "Local protocol verification runs offline via LOCAL_IN_MEMORY_TEST (not a remote LIVE proof)",
                "Remote Streamable HTTP requires HTTPS and explicit MCP_REMOTE_ALLOWED_HOSTS allowlist",
                "Local stdio transport is disabled by default (MCP_STDIO_ENABLED=false)",
            ],
            "limitations": [
                "Remote LIVE MCP servers are NOT marked LIVE based on local test servers; real external connectivity requires owner-approved HTTPS server registration.",
                "FINANCIAL_OR_HIGH_IMPACT tools are blocked by policy in Stage 5; DESTRUCTIVE tools default to denied.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one MCP server registered", "met": mcp_server_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 9: MCP Gateway", "Module 15: Secrets Vault", "Module 18: Audit Trail"],
                "transports": ["STREAMABLE_HTTP (HTTPS + SSRF guard)", "STDIO (disabled by default)", "LOCAL_IN_MEMORY_TEST (local test evidence)"],
                "security": ["Explicit host/executable allowlists", "Schema fingerprint drift detection", "Single-use argument-bound approvals"],
            },
        },
        {
            "key": "mcp-outbound-server",
            "title": "NEXORA Outbound MCP Server (Allowlisted Read-Only)",
            "category": "Integrations & Protocol",
            "business_problem": "Allow authorized local AI clients to query selected NEXORA CRM, task, dashboard, report, and RAG capabilities without exposing Secrets Vault or raw database access.",
            "expected_outcome": "Separate explicit read-only MCP exposure allowlist enforcing caller RBAC, organization/workspace scope, and hash-chained audit logging.",
            "stage_target": "Stage 5 (LOCAL_ONLY Mode)",
            "status": "ACTIVE",
            "availability_state": "SIMULATION",
            "supported_modes": ["LOCAL"],
            "active_mode": "LOCAL",
            "works_offline": True,
            "route_path": "/mcp",
            "required_permissions": ["mcp:servers:read", "mcp:exposure:manage"],
            "required_integrations": ["Built-in NEXORA MCPServer (mcp==2.3.0)"],
            "configuration_requirements": [
                "Restricted to LOCAL_ONLY until remote OAuth/mTLS MCP caller authentication is implemented",
                "Each read-only capability must be explicitly enabled per organization",
            ],
            "limitations": [
                "Unauthenticated remote MCP exposure is intentionally prohibited.",
                "Secrets Vault values, raw database queries, unrestricted audit logs, shell/filesystem, and unapproved writes can never be exposed.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one read-only capability enabled for MCP exposure", "met": mcp_exposure_enabled_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 9: NEXORA Outbound MCP Server"],
                "endpoints": ["/api/v1/mcp/exposures", "/api/v1/mcp/exposures/{capability_key}"],
            },
        },
        # ---- STAGE 6 WORKFLOW AUTOMATION, API/WEBHOOK HUB & INTEGRATION MARKETPLACE ----
        {
            "key": "workflow-automation-center",
            "title": "Workflow Automation Center",
            "category": "Workflow Automation",
            "business_problem": "Automate multi-step CRM, operations, RAG, AI agent, MCP, and API processes with strict version control, conditional branches, and human approvals.",
            "expected_outcome": "Immutable published workflows, cycle-checked deterministic execution, bound approvals, and step-level audit traces without unrestricted code execution.",
            "stage_target": "Stage 6 (Operational in SIMULATION / LOCAL)",
            "status": "ACTIVE",
            "availability_state": "SIMULATION",
            "supported_modes": ["SIMULATION", "LOCAL", "SANDBOX", "LIVE"],
            "active_mode": "SIMULATION",
            "works_offline": True,
            "route_path": "/workflows",
            "required_permissions": ["workflows:read", "workflows:write", "workflows:publish", "workflows:execute"],
            "required_integrations": ["Built-in Deterministic Workflow Engine"],
            "configuration_requirements": [
                "Manual, inbound webhook, and internal event triggers work locally",
                "Scheduled cron triggers are stored as contracts only (PENDING_SCHEDULER without external worker)",
            ],
            "limitations": [
                "Scheduled triggers do not auto-fire in local SQLite dev mode without an external production scheduler.",
                "Arbitrary Python, shell, SQL, or eval expressions are strictly prohibited.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one workflow created", "met": workflow_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 10: Workflow Automation Center", "Module 18: Audit Trail"],
                "endpoints": ["/api/v1/workflows", "/api/v1/workflows/{id}/execute", "/api/v1/workflows/actions/catalog"],
            },
        },
        {
            "key": "api-webhook-hub",
            "title": "API & Signed Webhook Integration Hub",
            "category": "Integrations & Protocol",
            "business_problem": "Connect NEXORA to existing company REST APIs and webhooks safely with SSRF protection, HMAC-SHA256 verification, and idempotent delivery.",
            "expected_outcome": "Vault-backed REST connectors, replay-protected signed inbound/outbound webhooks, and duplicate-safe idempotency ledgers.",
            "stage_target": "Stage 6 (Generic REST & Signed Webhooks Operational)",
            "status": "ACTIVE",
            "availability_state": "SIMULATION",
            "supported_modes": ["SIMULATION", "LOCAL", "SANDBOX", "LIVE"],
            "active_mode": "LOCAL",
            "works_offline": True,
            "route_path": "/integrations",
            "required_permissions": ["connectors:read", "connectors:write", "webhooks:manage", "webhooks:history:read"],
            "required_integrations": ["Generic REST API Connector", "HMAC-SHA256 Webhook Engine"],
            "configuration_requirements": [
                "External hosts require HTTPS and explicit CONNECTOR_ALLOWED_HOSTS allowlisting",
                "Webhook HMAC secrets must be stored in AES-256-GCM Secrets Vault",
            ],
            "limitations": [
                "Generic REST connector is NOT a completed vendor-specific Salesforce/HubSpot/OAuth integration.",
                "Durable background webhook retry queues are scheduled for Stage 9.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "API connector or webhook registered", "met": (connector_count + webhook_count) > 0},
            ],
            "technical_details": {
                "modules": ["Module 13: API & Webhook Hub", "Module 15: Secrets Vault"],
                "security": ["Constant-time HMAC-SHA256", "Replay timestamp window", "Idempotency ledger", "SSRF/DNS-rebinding defense"],
            },
        },
        {
            "key": "integration-marketplace-adapters",
            "title": "Integration Marketplace & n8n / Make / Zapier Adapters",
            "category": "Integrations & Protocol",
            "business_problem": "Discover business integrations honestly and orchestrate existing n8n, Make, or Zapier automations without vendor lock-in.",
            "expected_outcome": "Transparent business integration catalog plus provider-independent adapters respecting n8n SUL, Make quotas, and Zapier webhook boundaries.",
            "stage_target": "Stage 6 (Simulation Adapters Verified; External Providers Disabled by Default)",
            "status": "ACTIVE",
            "availability_state": "SIMULATION",
            "supported_modes": ["SIMULATION", "LOCAL", "SANDBOX", "LIVE"],
            "active_mode": "SIMULATION",
            "works_offline": True,
            "route_path": "/marketplace",
            "required_permissions": ["marketplace:read", "integrations:register", "integrations:approve", "providers:manage"],
            "required_integrations": ["n8n Adapter (External SUL)", "Make Webhook Adapter", "Zapier Catch Hook Adapter"],
            "configuration_requirements": [
                "External provider calls are disabled by default (EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false)",
                "Non-simulation provider traffic requires explicit owner approval, Vault credentials, and host allowlist",
            ],
            "limitations": [
                "Simulation adapters verify contracts offline and NEVER claim real external execution.",
                "Zapier supports Catch Hook webhook triggering only (no public arbitrary Zap listing API).",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "At least one automation provider connection configured", "met": provider_conn_count > 0},
            ],
            "technical_details": {
                "modules": ["Module 27: Integration Marketplace"],
                "adapters": ["N8nAdapter", "MakeAdapter", "ZapierAdapter"],
            },
        },
        # ---- STAGE 5-7 PLANNED CAPABILITIES (HONESTLY LABELED) ----
        {
            "key": "ai-customer-support",
            "title": "AI Customer Support Assistant",
            "category": "Customer Experience",
            "business_problem": "Answer recurring customer inquiries consistently with human approval before sensitive replies.",
            "expected_outcome": "AI-assisted response drafting backed by RAG citations and Stage 7 channel approval queues.",
            "stage_target": "Stage 4 AI Ready / Stage 7 Live Channels",
            "status": "ACTIVE" if has_workspace else "NEEDS_WORKSPACE",
            "availability_state": ai_active_mode,
            "supported_modes": ["SIMULATION", "SANDBOX", "LIVE"],
            "active_mode": ai_active_mode,
            "works_offline": True,
            "route_path": "/agents",
            "required_permissions": ["agents:read", "agents:run", "rag:read"],
            "required_integrations": ["AI Provider (Simulation Default or Gemini)"],
            "configuration_requirements": [
                "Stage 4 AI Core operational in SIMULATION mode",
                "External support channels & full Human Approval Center scheduled for Stages 6-7",
            ],
            "limitations": [
                "Drafting and knowledge lookup run in SIMULATION by default; external customer messaging is disabled until Stage 7.",
            ],
            "prerequisites": [
                {"label": "Active workspace created", "met": has_workspace},
                {"label": "AI provider key stored in Vault (optional in SIMULATION)", "met": "gemini" in providers_in_vault},
            ],
            "technical_details": {
                "modules": ["Module 5: AI Agent Engine", "Module 6: RAG Knowledge System"],
                "adapters": ["SimulationLLMProvider", "google-genai GeminiLLMProvider"],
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
            "works_offline": False,
            "route_path": None,
            "required_permissions": ["workspaces:read", "vault:read_meta"],
            "required_integrations": ["WhatsApp Business Cloud API"],
            "configuration_requirements": ["Meta WhatsApp Sandbox/Live credentials in Vault"],
            "limitations": ["Not yet operational in Stage 4; scheduled for Stage 7."],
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
