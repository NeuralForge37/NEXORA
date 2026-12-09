"""Support & Diagnostics service with strict secret redaction and tenant isolation."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.support.models import SupportReport, SupportReportStatus
from app.modules.support.schemas import (
    SupportReportAdminUpdateRequest,
    SupportReportCreateRequest,
    SupportReportResponse,
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z_-]{12,}"),
    re.compile(r"sk-[0-9A-Za-z_-]{12,}"),
    re.compile(r"ghp_[0-9A-Za-z]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
    re.compile(r"(api[_-]?key|password|secret|token)\s*[:=]\s*\S+", re.IGNORECASE),
)


def sanitize_diagnostic_text(text: str) -> str:
    cleaned = text
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED_SECRET]", cleaned)
    return cleaned


def _to_response(row: SupportReport) -> SupportReportResponse:
    return SupportReportResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        reporter_user_id=row.reporter_user_id,
        reporter_email=row.reporter_email,
        category=row.category,
        severity=row.severity,
        title=row.title,
        description=row.description,
        execution_reference_id=row.execution_reference_id,
        safe_diagnostics=dict(row.safe_diagnostics_json or {}),
        status=row.status,
        admin_notes=row.admin_notes,
        resolved_by=row.resolved_by,
        resolved_at=row.resolved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class SupportService:
    """Handles user-submitted support tickets, sanitized diagnostic bundles, and owner triage."""

    @staticmethod
    async def create_report(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        payload: SupportReportCreateRequest,
    ) -> SupportReportResponse:
        safe_title = sanitize_diagnostic_text(payload.title.strip())
        safe_description = sanitize_diagnostic_text(payload.description.strip())
        safe_diagnostics: dict[str, Any] = {
            "app_version": settings.app_version,
            "app_env": settings.app_env,
            "execution_mode": settings.default_execution_mode,
            "database_backend": settings.database_backend,
            "rate_limiter_backend": settings.rate_limiter_backend,
            "account_tier": ctx.account_tier,
            "correlation_id": ctx.request_id,
            "route_path": (payload.route_path or "")[:160] or None,
            "execution_reference_id": payload.execution_reference_id,
            "redaction_applied": (safe_description != payload.description.strip())
            or (safe_title != payload.title.strip()),
        }

        row = SupportReport(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            reporter_user_id=ctx.user_id,
            reporter_email=ctx.email,
            category=payload.category,
            severity=payload.severity,
            title=safe_title,
            description=safe_description,
            execution_reference_id=payload.execution_reference_id,
            safe_diagnostics_json=safe_diagnostics,
            status=SupportReportStatus.OPEN.value,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(row)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="SUPPORT_REPORT_CREATED",
                resource_type="support_report",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "category": row.category,
                    "severity": row.severity,
                    "execution_reference_id": row.execution_reference_id,
                },
            )
            await db.commit()
            await db.refresh(row)
        return _to_response(row)

    @staticmethod
    async def list_org_reports(
        db: AsyncSession, *, organization_id: str, limit: int = 50
    ) -> list[SupportReportResponse]:
        rows = list(
            (
                await db.execute(
                    select(SupportReport)
                    .where(SupportReport.organization_id == organization_id)
                    .order_by(SupportReport.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [_to_response(r) for r in rows]

    @staticmethod
    async def list_all_reports_owner(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        status_filter: str | None = None,
        limit: int = 100,
    ) -> list[SupportReportResponse]:
        stmt = select(SupportReport).order_by(SupportReport.created_at.desc()).limit(limit)
        if status_filter:
            stmt = stmt.where(SupportReport.status == status_filter.strip().upper())
        rows = list((await db.execute(stmt)).scalars().all())
        await AuditService.record_and_commit(
            db,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            actor_email=ctx.email,
            action="OWNER_SUPPORT_REPORTS_VIEWED",
            resource_type="support_report",
            resource_id="all",
            outcome=AuditOutcome.SUCCESS,
            request_id=ctx.request_id,
            execution_mode=settings.default_execution_mode,
            metadata={"count": len(rows), "status_filter": status_filter},
        )
        return [_to_response(r) for r in rows]

    @staticmethod
    async def update_report_owner(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        report_id: str,
        payload: SupportReportAdminUpdateRequest,
    ) -> SupportReportResponse:
        row = await db.get(SupportReport, report_id)
        if row is None:
            raise NotFoundError("Support report not found.")

        row.status = payload.status
        if payload.admin_notes is not None:
            row.admin_notes = sanitize_diagnostic_text(payload.admin_notes.strip())
        if payload.status in (SupportReportStatus.RESOLVED.value, SupportReportStatus.CLOSED.value):
            row.resolved_by = ctx.user_id
            row.resolved_at = utcnow()
        row.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OWNER_SUPPORT_REPORT_UPDATED",
                resource_type="support_report",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"status": row.status, "target_org_id": row.organization_id},
            )
            await db.commit()
            await db.refresh(row)
        return _to_response(row)

    @staticmethod
    def build_user_status_and_troubleshooting(
        *,
        settings: Settings,
        db_ok: bool,
        rate_limiter_ok: bool,
        lang: str = "en",
    ) -> dict[str, Any]:
        is_tr = lang == "tr"
        return {
            "overall_status": (
                ("ÇALIŞIYOR" if (db_ok and rate_limiter_ok) else "KISMEN BOZUK")
                if is_tr
                else ("OPERATIONAL" if (db_ok and rate_limiter_ok) else "DEGRADED")
            ),
            "components": [
                {
                    "name": "API ve Modüler Monolit Çekirdeği" if is_tr else "API & Modular Monolith Core",
                    "status": "ÇALIŞIYOR" if is_tr else "OPERATIONAL",
                    "version": settings.app_version,
                },
                {
                    "name": f"{'Veritabanı' if is_tr else 'Database'} ({settings.database_backend})",
                    "status": (
                        ("ÇALIŞIYOR" if db_ok else "KISMEN BOZUK")
                        if is_tr
                        else ("OPERATIONAL" if db_ok else "DEGRADED")
                    ),
                },
                {
                    "name": f"{'Hız Sınırlayıcı' if is_tr else 'Rate Limiter'} ({settings.rate_limiter_backend})",
                    "status": (
                        ("ÇALIŞIYOR" if rate_limiter_ok else "KISMEN BOZUK")
                        if is_tr
                        else ("OPERATIONAL" if rate_limiter_ok else "DEGRADED")
                    ),
                },
                {
                    "name": "Google OAuth 2.0 + PKCE",
                    "status": (
                        ("YAPILANDIRILDI" if settings.google_oauth_configured else "YAPILANDIRILMADI")
                        if is_tr
                        else ("CONFIGURED" if settings.google_oauth_configured else "NOT_CONFIGURED")
                    ),
                },
            ],
            "troubleshooting": (
                [
                    {
                        "code": "BYOK_KEY_REQUIRED",
                        "title": "Gerçek AI çalıştırma kendi API anahtarınızı gerektirir",
                        "guidance": (
                            "Ayarlar -> AI Sağlayıcı Anahtarları (BYOK) bölümünden Gemini, OpenAI, Anthropic "
                            "veya NVIDIA NIM anahtarınızı ekleyin; ya da çevrimdışı test için 'simulation' seçin."
                        ),
                    },
                    {
                        "code": "QUOTA_EXCEEDED_429",
                        "title": "Ücretsiz Beta günlük veya eşzamanlı çalıştırma sınırına ulaşıldı",
                        "guidance": (
                            "Güncel kullanımınızı Ayarlar -> Kullanım ve Beta Kotaları bölümünden kontrol edin. "
                            "Devam eden işlemlerin bitmesini bekleyin veya günlük UTC sıfırlamasından sonra tekrar deneyin."
                        ),
                    },
                    {
                        "code": "INTEGRATION_SIMULATION_MODE",
                        "title": "Harici bağlayıcı SİMÜLASYON modunda çalışıyor",
                        "guidance": (
                            "WhatsApp, Telegram, Gmail, Sesli AI, n8n/Make/Zapier ve uzak MCP sunucuları, "
                            "açık kimlik bilgileri ve sağlayıcı bayrakları etkinleştirilmedikçe deterministik SİMÜLASYON modunda çalışır."
                        ),
                    },
                ]
                if is_tr
                else [
                    {
                        "code": "BYOK_KEY_REQUIRED",
                        "title": "Real AI execution requires your own API key",
                        "guidance": (
                            "Open Settings -> AI Provider Keys (BYOK) and add your Gemini, OpenAI, Anthropic, "
                            "or NVIDIA NIM key, or switch the agent provider to 'simulation' for offline testing."
                        ),
                    },
                    {
                        "code": "QUOTA_EXCEEDED_429",
                        "title": "Free Beta daily or concurrency limit reached",
                        "guidance": (
                            "Check your current usage under Settings -> Beta Usage & Quotas. "
                            "Wait for in-flight runs to finish or retry after the daily UTC reset."
                        ),
                    },
                    {
                        "code": "INTEGRATION_SIMULATION_MODE",
                        "title": "External connector running in SIMULATION mode",
                        "guidance": (
                            "WhatsApp, Telegram, Gmail, Voice AI, n8n/Make/Zapier, and remote MCP run in deterministic "
                            "SIMULATION mode unless explicit credentials and provider flags are enabled."
                        ),
                    },
                ]
            ),
        }
