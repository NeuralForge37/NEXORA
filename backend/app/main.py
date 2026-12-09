"""FastAPI application factory and lifespan management for NEXORA."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.core.config import Settings, get_settings
from app.core.database import DatabaseManager
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import build_rate_limiter
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.router import router as agents_router
from app.modules.approvals.router import router as approvals_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import auth_router, org_router, rbac_router
from app.modules.beta_controls.router import owner_limits_router, usage_router
from app.modules.byok.router import router as byok_router
from app.modules.channels.router import gmail_router, inbox_router, telegram_router
from app.modules.crm.router import router as crm_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.data_management.router import router as data_router
from app.modules.docs_onboarding.router import router as docs_onboarding_router
from app.modules.evaluations.router import router as evals_router
from app.modules.integrations.router import router as integrations_router
from app.modules.marketplace.router import router as marketplace_router
from app.modules.mcp_gateway.router import router as mcp_router
from app.modules.notifications.router import router as notifications_router
from app.modules.observability.router import router as observability_router
from app.modules.observability.telemetry import RequestTelemetryCollector
from app.modules.operations.router import router as ops_router
from app.modules.owner_admin.router import router as owner_analytics_router
from app.modules.prompts.router import router as prompts_router
from app.modules.rag.router import router as rag_router
from app.modules.reliability.router import router as reliability_router
from app.modules.reliability_lab.router import router as reliability_lab_router
from app.modules.reports.router import router as reports_router
from app.modules.security_testing.router import router as security_testing_router
from app.modules.support.router import owner_support_router, support_router
from app.modules.system.router import system_router
from app.modules.training.router import router as training_router
from app.modules.vault.router import router as vault_router
from app.modules.voice.router import router as voice_router
from app.modules.whatsapp.router import router as whatsapp_router
from app.modules.workflows.router import router as workflows_router
from app.modules.workflows.scheduler import WorkflowSchedulerWorker
from app.modules.workspaces.router import router as workspaces_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the NEXORA Modular Monolith FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(level=resolved_settings.log_level, log_format=resolved_settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db_manager = DatabaseManager(resolved_settings.database_url)
        vault_cipher = AES256GCMEnvelopeCipher.from_config(
            resolved_settings.vault_master_key,
            app_env=resolved_settings.app_env,
            key_version=resolved_settings.vault_key_version,
        )
        rate_limiter = build_rate_limiter(resolved_settings)
        app.state.settings = resolved_settings
        app.state.db_manager = db_manager
        app.state.vault_cipher = vault_cipher
        app.state.rate_limiter = rate_limiter
        app.state.telemetry_collector = RequestTelemetryCollector(
            max_samples=resolved_settings.observability_max_in_memory_samples
        )
        scheduler_worker = WorkflowSchedulerWorker(
            db_manager=db_manager,
            settings=resolved_settings,
            vault_cipher=vault_cipher,
        )
        app.state.workflow_scheduler = scheduler_worker
        if resolved_settings.workflow_scheduler_enabled:
            scheduler_worker.start()
        try:
            yield
        finally:
            await scheduler_worker.stop()
            await rate_limiter.close()
            await db_manager.dispose()

    app = FastAPI(
        title="NEXORA API",
        version=resolved_settings.app_version,
        description="AI Business Automation & Agent Operations Platform (Modular Monolith)",
        lifespan=lifespan,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.all_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept-Language",
            "X-Organization-ID",
            "X-Request-ID",
        ],
    )

    register_exception_handlers(app)

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(system_router)
    api_v1.include_router(auth_router)
    api_v1.include_router(org_router)
    api_v1.include_router(rbac_router)
    api_v1.include_router(workspaces_router)
    api_v1.include_router(vault_router)
    api_v1.include_router(audit_router)
    api_v1.include_router(crm_router)
    api_v1.include_router(ops_router)
    api_v1.include_router(data_router)
    api_v1.include_router(dashboard_router)
    api_v1.include_router(reports_router)
    api_v1.include_router(agents_router)
    api_v1.include_router(rag_router)
    api_v1.include_router(prompts_router)
    api_v1.include_router(evals_router)
    api_v1.include_router(mcp_router)
    api_v1.include_router(workflows_router)
    api_v1.include_router(integrations_router)
    api_v1.include_router(marketplace_router)
    api_v1.include_router(notifications_router)
    api_v1.include_router(whatsapp_router)
    api_v1.include_router(voice_router)
    api_v1.include_router(approvals_router)
    api_v1.include_router(security_testing_router)
    api_v1.include_router(reliability_lab_router)
    api_v1.include_router(reliability_router)
    api_v1.include_router(observability_router)
    api_v1.include_router(docs_onboarding_router)
    api_v1.include_router(training_router)
    api_v1.include_router(byok_router)
    api_v1.include_router(usage_router)
    api_v1.include_router(owner_limits_router)
    api_v1.include_router(owner_analytics_router)
    api_v1.include_router(support_router)
    api_v1.include_router(owner_support_router)
    api_v1.include_router(telegram_router)
    api_v1.include_router(gmail_router)
    api_v1.include_router(inbox_router)
    app.include_router(api_v1)

    @app.get("/auth/google/callback", include_in_schema=False)
    async def root_google_oauth_callback_bridge(request: Request) -> RedirectResponse:
        """Redirect browser Google OAuth callbacks arriving at backend root to frontend SPA."""
        frontend_base = request.app.state.settings.frontend_base_url.rstrip("/")
        query = urlencode(dict(request.query_params))
        target = f"{frontend_base}/auth/google/callback"
        if query:
            target = f"{target}?{query}"
        return RedirectResponse(url=target, status_code=302)

    return app


app = create_app()
