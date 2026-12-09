"""Aggregate-only Platform Owner Analytics & Host Health service (zero private data leakage)."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import time
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import utcnow
from app.core.rbac import AuthContext
from app.modules.agents.models import AgentExecution, ExecutionStatus
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import AccountTier, Organization, User
from app.modules.beta_controls.service import BetaControlsService
from app.modules.byok.models import AIProviderCredential, BYOKCredentialStatus
from app.modules.integrations.models import APIConnector
from app.modules.marketplace.models import AutomationProviderConnection
from app.modules.support.models import SupportReport, SupportReportStatus
from app.modules.workflows.models import AutomationWorkflowRun

_PROCESS_START_MONOTONIC = time.monotonic()

# Transparent reference pricing for LIVE BYOK token estimation only (SIMULATION = $0.00)
_GEMINI_ESTIMATE_USD_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-7-sonnet-latest": (3.00, 15.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
}


def _read_system_memory_mb() -> dict[str, float | None]:
    """Read host RAM stats using stdlib (Windows GlobalMemoryStatusEx or Linux /proc/meminfo)."""
    if os.name == "nt":
        try:

            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                total_mb = round(stat.ullTotalPhys / (1024 * 1024), 1)
                avail_mb = round(stat.ullAvailPhys / (1024 * 1024), 1)
                return {
                    "ram_total_mb": total_mb,
                    "ram_available_mb": avail_mb,
                    "ram_used_percent": float(stat.dwMemoryLoad),
                }
        except (OSError, AttributeError, ValueError):
            return {"ram_total_mb": None, "ram_available_mb": None, "ram_used_percent": None}
    else:
        try:
            meminfo: dict[str, int] = {}
            with open("/proc/meminfo", encoding="utf-8") as fh:
                for line in fh:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        parts = v.strip().split()
                        if parts and parts[0].isdigit():
                            meminfo[k] = int(parts[0])
            total_kb = meminfo.get("MemTotal", 0)
            avail_kb = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
            if total_kb > 0:
                used_pct = round(((total_kb - avail_kb) / total_kb) * 100.0, 1)
                return {
                    "ram_total_mb": round(total_kb / 1024.0, 1),
                    "ram_available_mb": round(avail_kb / 1024.0, 1),
                    "ram_used_percent": used_pct,
                }
        except (OSError, ValueError):
            return {"ram_total_mb": None, "ram_available_mb": None, "ram_used_percent": None}
    return {"ram_total_mb": None, "ram_available_mb": None, "ram_used_percent": None}


def _collect_host_health(
    *, db_ok: bool, rate_limiter_ok: bool, settings: Settings
) -> dict[str, Any]:
    disk = shutil.disk_usage(os.getcwd())
    disk_total_gb = round(disk.total / (1024**3), 2)
    disk_free_gb = round(disk.free / (1024**3), 2)
    disk_used_pct = round(((disk.total - disk.free) / disk.total) * 100.0, 1) if disk.total else 0.0
    mem = _read_system_memory_mb()
    load_avg: list[float] | None = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = [round(x, 2) for x in os.getloadavg()]
        except OSError:
            load_avg = None

    return {
        "os": platform.system(),
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "cpu_load_avg": load_avg,
        "ram_total_mb": mem["ram_total_mb"],
        "ram_available_mb": mem["ram_available_mb"],
        "ram_used_percent": mem["ram_used_percent"],
        "disk_total_gb": disk_total_gb,
        "disk_free_gb": disk_free_gb,
        "disk_used_percent": disk_used_pct,
        "worker_pid": os.getpid(),
        "worker_uptime_seconds": round(time.monotonic() - _PROCESS_START_MONOTONIC, 1),
        "database_backend": settings.database_backend,
        "database_healthy": db_ok,
        "rate_limiter_backend": settings.rate_limiter_backend,
        "rate_limiter_healthy": rate_limiter_ok,
    }


class OwnerAnalyticsService:
    """Computes strictly aggregate platform metrics for Platform Owners (no private tenant content)."""

    @staticmethod
    async def get_analytics(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        db_ok: bool,
        rate_limiter_ok: bool,
        lang: str = "en",
    ) -> dict[str, Any]:
        now = utcnow()
        day_ago = now - timedelta(hours=24)
        month_ago = now - timedelta(days=30)
        fourteen_days_ago = now - timedelta(days=14)

        total_users = int((await db.execute(select(func.count(User.id)))).scalar_one())
        beta_users = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(User.account_tier == AccountTier.BETA.value)
                )
            ).scalar_one()
        )
        owner_users = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(
                        (User.account_tier == AccountTier.OWNER.value) | (User.is_super_admin.is_(True))
                    )
                )
            ).scalar_one()
        )
        total_orgs = int((await db.execute(select(func.count(Organization.id)))).scalar_one())

        dau = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(
                        (User.last_active_at >= day_ago) | (User.created_at >= day_ago)
                    )
                )
            ).scalar_one()
        )
        mau = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(
                        (User.last_active_at >= month_ago) | (User.created_at >= month_ago)
                    )
                )
            ).scalar_one()
        )

        # Daily registration trend over last 14 days (real User.created_at rows)
        recent_user_dates = list(
            (
                await db.execute(
                    select(User.created_at).where(User.created_at >= fourteen_days_ago)
                )
            )
            .scalars()
            .all()
        )
        reg_buckets: dict[str, int] = {}
        for day_offset in range(13, -1, -1):
            d_label = (now - timedelta(days=day_offset)).strftime("%Y-%m-%d")
            reg_buckets[d_label] = 0
        for dt in recent_user_dates:
            if dt is not None:
                key = dt.strftime("%Y-%m-%d")
                if key in reg_buckets:
                    reg_buckets[key] += 1
        registrations_over_time = [{"date": k, "count": v} for k, v in reg_buckets.items()]

        # Agent executions & tokens & estimated LIVE cost
        agent_rows = list(
            (
                await db.execute(
                    select(
                        AgentExecution.status,
                        AgentExecution.execution_mode,
                        AgentExecution.model_name,
                        AgentExecution.input_tokens,
                        AgentExecution.output_tokens,
                    )
                )
            ).all()
        )
        agent_total = len(agent_rows)
        agent_success = sum(1 for r in agent_rows if r[0] == ExecutionStatus.COMPLETED.value)
        agent_failed = sum(1 for r in agent_rows if r[0] == ExecutionStatus.FAILED.value)
        total_input_tokens = sum(int(r[3] or 0) for r in agent_rows)
        total_output_tokens = sum(int(r[4] or 0) for r in agent_rows)
        estimated_live_cost_usd = 0.0
        for _, mode, model_name, in_tok, out_tok in agent_rows:
            if mode == "LIVE" and (in_tok or out_tok):
                rates = _GEMINI_ESTIMATE_USD_PER_1M.get(str(model_name or ""), (0.15, 0.60))
                estimated_live_cost_usd += (int(in_tok or 0) / 1_000_000.0) * rates[0]
                estimated_live_cost_usd += (int(out_tok or 0) / 1_000_000.0) * rates[1]

        # Workflow executions
        wf_statuses = list(
            (await db.execute(select(AutomationWorkflowRun.status))).scalars().all()
        )
        wf_total = len(wf_statuses)
        wf_success = sum(1 for s in wf_statuses if s in ("SUCCEEDED", "COMPLETED"))
        wf_failed = sum(1 for s in wf_statuses if s == "FAILED")

        combined_total = agent_total + wf_total
        combined_failed = agent_failed + wf_failed
        overall_error_rate_pct = (
            round((combined_failed / combined_total) * 100.0, 2) if combined_total > 0 else 0.0
        )

        # Integration counts by provider (marketplace + BYOK + API connectors)
        mp_counts = list(
            (
                await db.execute(
                    select(
                        AutomationProviderConnection.provider_key,
                        func.count(AutomationProviderConnection.id),
                    ).group_by(AutomationProviderConnection.provider_key)
                )
            ).all()
        )
        byok_counts = list(
            (
                await db.execute(
                    select(
                        AIProviderCredential.provider,
                        func.count(AIProviderCredential.id),
                    )
                    .where(AIProviderCredential.status == BYOKCredentialStatus.ACTIVE.value)
                    .group_by(AIProviderCredential.provider)
                )
            ).all()
        )
        connector_total = int(
            (await db.execute(select(func.count(APIConnector.id)))).scalar_one()
        )
        integrations_by_provider: dict[str, int] = {str(k): int(v) for k, v in mp_counts}
        for prov, cnt in byok_counts:
            integrations_by_provider[f"byok:{prov}"] = int(cnt)
        if connector_total:
            integrations_by_provider["rest_api_connectors"] = connector_total

        from app.modules.channels.models import (
            ChannelConnectionStatus,
            GmailConnection,
            TelegramBotConnection,
        )
        from app.modules.whatsapp.models import WhatsAppAccount

        tg_total = int(
            (
                await db.execute(
                    select(func.count(TelegramBotConnection.id)).where(
                        TelegramBotConnection.connection_status
                        != ChannelConnectionStatus.REVOKED.value
                    )
                )
            ).scalar_one()
        )
        gmail_total = int(
            (
                await db.execute(
                    select(func.count(GmailConnection.id)).where(
                        GmailConnection.connection_status != ChannelConnectionStatus.REVOKED.value
                    )
                )
            ).scalar_one()
        )
        wa_total = int((await db.execute(select(func.count(WhatsAppAccount.id)))).scalar_one())
        if tg_total:
            integrations_by_provider["telegram_bot"] = tg_total
        if gmail_total:
            integrations_by_provider["gmail_workspace"] = gmail_total
        if wa_total:
            integrations_by_provider["whatsapp_business"] = wa_total

        open_support_reports = int(
            (
                await db.execute(
                    select(func.count(SupportReport.id)).where(
                        SupportReport.status.in_(
                            [SupportReportStatus.OPEN.value, SupportReportStatus.INVESTIGATING.value]
                        )
                    )
                )
            ).scalar_one()
        )

        beta_limits = await BetaControlsService.get_limits_response(db)
        beta_capacity_utilization_pct = (
            round((beta_users / beta_limits.max_beta_users) * 100.0, 1)
            if beta_limits.max_beta_users > 0
            else 0.0
        )

        host_health = _collect_host_health(
            db_ok=db_ok, rate_limiter_ok=rate_limiter_ok, settings=settings
        )

        await AuditService.record_and_commit(
            db,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            actor_email=ctx.email,
            action="OWNER_ANALYTICS_VIEWED",
            resource_type="platform_analytics",
            resource_id="global",
            outcome=AuditOutcome.SUCCESS,
            request_id=ctx.request_id,
            execution_mode=settings.default_execution_mode,
            metadata={"total_users": total_users, "total_orgs": total_orgs},
        )

        is_tr = lang == "tr"
        return {
            "generated_at": now.isoformat(),
            "privacy_guarantee": (
                "Yalnızca toplu platform sayımları gösterilir. Özel istemler, belgeler, mesajlar "
                "ve API anahtarları kesinlikle hariç tutulur."
                if is_tr
                else (
                    "Aggregate platform counts only. Private prompts, documents, messages, "
                    "and API keys are strictly excluded."
                )
            ),
            "users_and_orgs": {
                "total_users": total_users,
                "total_organizations": total_orgs,
                "beta_users": beta_users,
                "owner_users": owner_users,
                "daily_active_users": dau,
                "monthly_active_users": mau,
                "registrations_over_time": registrations_over_time,
            },
            "executions": {
                "agent_total": agent_total,
                "agent_succeeded": agent_success,
                "agent_failed": agent_failed,
                "workflow_total": wf_total,
                "workflow_succeeded": wf_success,
                "workflow_failed": wf_failed,
                "overall_error_rate_pct": overall_error_rate_pct,
            },
            "ai_usage": {
                "total_input_tokens": total_input_tokens,
                "total_output_tokens": total_output_tokens,
                "total_tokens": total_input_tokens + total_output_tokens,
                "estimated_live_api_cost_usd": round(estimated_live_cost_usd, 6),
                "cost_basis": (
                    "Bildirilen token sayımlarına sahip LIVE sağlayıcı çalıştırmalarından tahmin edilir; SİMÜLASYON = $0.00."
                    if is_tr
                    else "Estimated on LIVE provider executions with reported token counts; SIMULATION = $0.00."
                ),
            },
            "integrations_by_provider": integrations_by_provider,
            "support_summary": {
                "open_reports": open_support_reports,
            },
            "beta_capacity": {
                "beta_signups_enabled": beta_limits.beta_signups_enabled,
                "beta_users_current": beta_users,
                "max_beta_users": beta_limits.max_beta_users,
                "utilization_pct": beta_capacity_utilization_pct,
                "limits": beta_limits.model_dump(mode="json"),
            },
            "system_health": host_health,
        }
