"""Service layer for Module 21 (Monitoring & Observability)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError
from app.core.rbac import AuthContext
from app.modules.agents.models import AgentExecution
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.integrations.models import APIConnector, WebhookDelivery
from app.modules.marketplace.models import AutomationProviderConnection
from app.modules.mcp_gateway.models import MCPExecutionRecord
from app.modules.notifications.models import NotificationDelivery
from app.modules.observability.pricing import ModelPricingConfig, estimate_token_cost
from app.modules.observability.schemas import (
    ModelPricingCreateRequest,
    ModelPricingResponse,
)
from app.modules.observability.telemetry import (
    RequestTelemetryCollector,
    compute_latency_stats,
)
from app.modules.reliability.models import (
    CircuitBreakerState,
    DeadLetterJob,
    ReliabilityErrorEvent,
)
from app.modules.workflows.models import AutomationWorkflowRun


def _pricing_to_resp(row: ModelPricingConfig) -> ModelPricingResponse:
    return ModelPricingResponse(
        id=row.id,
        provider_key=row.provider_key,
        model_name=row.model_name,
        pricing_version=row.pricing_version,
        input_cost_per_1k_usd=float(row.input_cost_per_1k_usd),
        output_cost_per_1k_usd=float(row.output_cost_per_1k_usd),
        currency=row.currency,
        source_note=row.source_note,
        is_active=row.is_active,
        updated_at=row.updated_at,
    )


class ObservabilityService:
    """Computes tenant-scoped operational, AI, workflow, and integration telemetry honestly."""

    @staticmethod
    async def upsert_pricing(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ModelPricingCreateRequest,
        execution_mode: str = "SIMULATION",
    ) -> ModelPricingResponse:
        pkey = payload.provider_key.strip().lower()
        mname = payload.model_name.strip()
        pver = payload.pricing_version.strip()

        existing = await db.scalar(
            select(ModelPricingConfig).where(
                ModelPricingConfig.organization_id == ctx.organization_id,
                ModelPricingConfig.provider_key == pkey,
                ModelPricingConfig.model_name == mname,
                ModelPricingConfig.pricing_version == pver,
            )
        )
        if existing is not None:
            raise ConflictError(
                f"Pricing record '{pkey}/{mname}@{pver}' already exists; use a new pricing_version."
            )

        # Deactivate older versions for the same provider/model
        prev_rows = list(
            (
                await db.scalars(
                    select(ModelPricingConfig).where(
                        ModelPricingConfig.organization_id == ctx.organization_id,
                        ModelPricingConfig.provider_key == pkey,
                        ModelPricingConfig.model_name == mname,
                        ModelPricingConfig.is_active.is_(True),
                    )
                )
            ).all()
        )
        for pr in prev_rows:
            pr.is_active = False

        row = ModelPricingConfig(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            provider_key=pkey,
            model_name=mname,
            pricing_version=pver,
            input_cost_per_1k_usd=payload.input_cost_per_1k_usd,
            output_cost_per_1k_usd=payload.output_cost_per_1k_usd,
            currency=payload.currency.upper(),
            source_note=payload.source_note.strip(),
            is_active=True,
        )
        db.add(row)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="observability.pricing.created",
                resource_type="model_pricing_config",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "provider_key": pkey,
                    "model_name": mname,
                    "pricing_version": pver,
                },
            )
            await db.commit()
        return _pricing_to_resp(row)

    @staticmethod
    async def list_pricing(
        db: AsyncSession, *, organization_id: str
    ) -> list[ModelPricingResponse]:
        rows = list(
            (
                await db.scalars(
                    select(ModelPricingConfig)
                    .where(ModelPricingConfig.organization_id == organization_id)
                    .order_by(ModelPricingConfig.updated_at.desc())
                )
            ).all()
        )
        return [_pricing_to_resp(r) for r in rows]

    @staticmethod
    async def get_ai_usage(
        db: AsyncSession, *, organization_id: str, window_hours: int = 24
    ) -> dict[str, Any]:
        cutoff = utcnow() - timedelta(hours=max(1, window_hours))
        execs = list(
            (
                await db.scalars(
                    select(AgentExecution).where(
                        AgentExecution.organization_id == organization_id,
                        AgentExecution.created_at >= cutoff,
                    )
                )
            ).all()
        )
        pricing_rows = list(
            (
                await db.scalars(
                    select(ModelPricingConfig).where(
                        ModelPricingConfig.organization_id == organization_id,
                        ModelPricingConfig.is_active.is_(True),
                    )
                )
            ).all()
        )
        pricing_map = {(p.provider_key.lower(), p.model_name): p for p in pricing_rows}

        total_runs = len(execs)
        completed = sum(1 for e in execs if e.status == "COMPLETED")
        failed = sum(1 for e in execs if e.status in {"FAILED", "BLOCKED_APPROVAL_REQUIRED"})
        durations = [float(e.duration_ms) for e in execs]
        total_in = sum(int(e.input_tokens or 0) for e in execs)
        total_out = sum(int(e.output_tokens or 0) for e in execs)

        by_model: dict[tuple[str, str], dict[str, Any]] = {}
        for e in execs:
            key = (e.provider.lower(), e.model_name)
            bucket = by_model.setdefault(
                key,
                {
                    "provider": e.provider,
                    "model_name": e.model_name,
                    "runs": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "durations_ms": [],
                },
            )
            bucket["runs"] += 1
            bucket["input_tokens"] += int(e.input_tokens or 0)
            bucket["output_tokens"] += int(e.output_tokens or 0)
            bucket["durations_ms"].append(float(e.duration_ms))

        model_breakdown: list[dict[str, Any]] = []
        total_est_cost = Decimal(0)
        any_priced = False
        any_unpriced = False
        for key, b in by_model.items():
            pricing = pricing_map.get(key)
            cost_info = estimate_token_cost(
                input_tokens=b["input_tokens"],
                output_tokens=b["output_tokens"],
                pricing=pricing,
            )
            if cost_info["status"] == "ESTIMATED" and cost_info["estimated_cost_usd"] is not None:
                any_priced = True
                total_est_cost += Decimal(str(cost_info["estimated_cost_usd"]))
            else:
                any_unpriced = True
            model_breakdown.append(
                {
                    "provider": b["provider"],
                    "model_name": b["model_name"],
                    "runs": b["runs"],
                    "input_tokens": b["input_tokens"],
                    "output_tokens": b["output_tokens"],
                    "latency": compute_latency_stats(b["durations_ms"]),
                    "cost": cost_info,
                }
            )

        cost_status = "UNKNOWN"
        est_cost_val: float | None = None
        if total_runs > 0 and any_priced and not any_unpriced:
            cost_status = "ESTIMATED"
            est_cost_val = float(total_est_cost.quantize(Decimal("0.000001")))
        elif total_runs > 0 and any_priced and any_unpriced:
            cost_status = "PARTIAL_ESTIMATE"
            est_cost_val = float(total_est_cost.quantize(Decimal("0.000001")))

        success_rate = round((completed / total_runs) * 100.0, 2) if total_runs > 0 else None
        return {
            "window_hours": window_hours,
            "total_executions": total_runs,
            "completed_executions": completed,
            "failed_or_blocked_executions": failed,
            "success_rate_pct": success_rate,
            "success_rate_provenance": "CALCULATED" if success_rate is not None else "UNAVAILABLE",
            "latency": compute_latency_stats(durations),
            "tokens": {
                "input_tokens": total_in,
                "output_tokens": total_out,
                "total_tokens": total_in + total_out,
                "provenance": "MEASURED" if total_runs > 0 else "UNAVAILABLE",
            },
            "estimated_cost": {
                "status": cost_status,
                "provenance": "ESTIMATED" if est_cost_val is not None else "UNAVAILABLE",
                "estimated_cost_usd": est_cost_val,
                "note": (
                    "Computed strictly from registered organization pricing rules."
                    if est_cost_val is not None
                    else "No active model pricing configured; cost is honestly reported as UNKNOWN."
                ),
            },
            "by_model": model_breakdown,
        }

    @staticmethod
    def get_endpoint_metrics(
        *, collector: RequestTelemetryCollector | None, organization_id: str, window_hours: int = 24
    ) -> dict[str, Any]:
        samples = (
            collector.query_org_samples(organization_id=organization_id, window_hours=window_hours)
            if collector is not None
            else []
        )
        total = len(samples)
        errors = sum(1 for s in samples if s.is_error)
        error_rate = round((errors / total) * 100.0, 2) if total > 0 else None
        all_lat = [s.latency_ms for s in samples]

        grouped: dict[tuple[str, str], list[Any]] = {}
        for s in samples:
            grouped.setdefault((s.method, s.route_template), []).append(s)

        endpoints: list[dict[str, Any]] = []
        for (method, route), group in sorted(grouped.items()):
            g_total = len(group)
            g_err = sum(1 for item in group if item.is_error)
            g_rate = round((g_err / g_total) * 100.0, 2)
            health = "HEALTHY" if g_rate < 5.0 else ("DEGRADED" if g_rate < 25.0 else "UNHEALTHY")
            endpoints.append(
                {
                    "method": method,
                    "route": route,
                    "request_count": g_total,
                    "error_count": g_err,
                    "error_rate_pct": g_rate,
                    "health_status": health,
                    "latency": compute_latency_stats([x.latency_ms for x in group]),
                }
            )

        return {
            "window_hours": window_hours,
            "total_requests": total,
            "error_count": errors,
            "error_rate_pct": error_rate,
            "provenance": "MEASURED" if total > 0 else "UNAVAILABLE",
            "latency": compute_latency_stats(all_lat),
            "endpoints": endpoints,
        }

    @classmethod
    async def get_summary(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        collector: RequestTelemetryCollector | None,
        window_hours: int = 24,
    ) -> dict[str, Any]:
        cutoff = utcnow() - timedelta(hours=max(1, window_hours))

        api_metrics = cls.get_endpoint_metrics(
            collector=collector, organization_id=organization_id, window_hours=window_hours
        )
        ai_usage = await cls.get_ai_usage(
            db, organization_id=organization_id, window_hours=window_hours
        )

        # Workflow runs
        wf_rows = (
            await db.execute(
                select(AutomationWorkflowRun.status, func.count(AutomationWorkflowRun.id))
                .where(
                    AutomationWorkflowRun.organization_id == organization_id,
                    AutomationWorkflowRun.created_at >= cutoff,
                )
                .group_by(AutomationWorkflowRun.status)
            )
        ).all()
        wf_by_status = {str(k): int(v) for k, v in wf_rows}
        wf_total = sum(wf_by_status.values())
        wf_succeeded = wf_by_status.get("SUCCEEDED", 0)
        wf_failed = wf_by_status.get("FAILED", 0)
        wf_rate = round((wf_succeeded / wf_total) * 100.0, 2) if wf_total > 0 else None

        # MCP tool executions
        mcp_rows = (
            await db.execute(
                select(MCPExecutionRecord.status, func.count(MCPExecutionRecord.id))
                .where(
                    MCPExecutionRecord.organization_id == organization_id,
                    MCPExecutionRecord.created_at >= cutoff,
                )
                .group_by(MCPExecutionRecord.status)
            )
        ).all()
        mcp_by_status = {str(k): int(v) for k, v in mcp_rows}

        # Integrations & Webhooks
        conn_rows = (
            await db.execute(
                select(APIConnector.health_status, func.count(APIConnector.id))
                .where(APIConnector.organization_id == organization_id)
                .group_by(APIConnector.health_status)
            )
        ).all()
        wh_rows = (
            await db.execute(
                select(WebhookDelivery.status, func.count(WebhookDelivery.id))
                .where(
                    WebhookDelivery.organization_id == organization_id,
                    WebhookDelivery.created_at >= cutoff,
                )
                .group_by(WebhookDelivery.status)
            )
        ).all()
        prov_rows = (
            await db.execute(
                select(
                    AutomationProviderConnection.last_health_status,
                    func.count(AutomationProviderConnection.id),
                )
                .where(AutomationProviderConnection.organization_id == organization_id)
                .group_by(AutomationProviderConnection.last_health_status)
            )
        ).all()

        # Reliability (DLQ, Circuit Breakers, Error Events)
        dlq_rows = (
            await db.execute(
                select(DeadLetterJob.status, func.count(DeadLetterJob.id))
                .where(DeadLetterJob.organization_id == organization_id)
                .group_by(DeadLetterJob.status)
            )
        ).all()
        cb_rows = (
            await db.execute(
                select(CircuitBreakerState.state, func.count(CircuitBreakerState.id))
                .where(CircuitBreakerState.organization_id == organization_id)
                .group_by(CircuitBreakerState.state)
            )
        ).all()
        err_total = int(
            (
                await db.scalar(
                    select(func.count(ReliabilityErrorEvent.id)).where(
                        ReliabilityErrorEvent.organization_id == organization_id,
                        ReliabilityErrorEvent.created_at >= cutoff,
                    )
                )
            )
            or 0
        )

        # Notification deliveries
        notif_rows = (
            await db.execute(
                select(NotificationDelivery.status, func.count(NotificationDelivery.id))
                .where(
                    NotificationDelivery.organization_id == organization_id,
                    NotificationDelivery.created_at >= cutoff,
                )
                .group_by(NotificationDelivery.status)
            )
        ).all()

        return {
            "window_hours": window_hours,
            "api": api_metrics,
            "workflows": {
                "total_runs": wf_total,
                "succeeded": wf_succeeded,
                "failed": wf_failed,
                "by_status": wf_by_status,
                "success_rate_pct": wf_rate,
                "provenance": "CALCULATED" if wf_rate is not None else "UNAVAILABLE",
            },
            "ai_agents": ai_usage,
            "mcp_tools": {
                "total_executions": sum(mcp_by_status.values()),
                "by_status": mcp_by_status,
                "provenance": "MEASURED",
            },
            "integrations": {
                "connectors_by_health": {str(k): int(v) for k, v in conn_rows},
                "webhook_deliveries_by_status": {str(k): int(v) for k, v in wh_rows},
                "providers_by_health": {str(k): int(v) for k, v in prov_rows},
                "provenance": "MEASURED",
            },
            "reliability": {
                "dlq_by_status": {str(k): int(v) for k, v in dlq_rows},
                "circuit_breakers_by_state": {str(k): int(v) for k, v in cb_rows},
                "error_events_in_window": err_total,
                "provenance": "MEASURED",
            },
            "notifications": {
                "deliveries_by_status": {str(k): int(v) for k, v in notif_rows},
                "provenance": "MEASURED",
            },
            "metric_classification_legend": {
                "MEASURED": "Direct count or duration recorded during actual execution.",
                "CALCULATED": "Derived deterministically from measured counts/samples (e.g. rates, percentiles).",
                "ESTIMATED": "Computed from measured tokens multiplied by configured pricing table.",
                "UNAVAILABLE": "Insufficient samples or missing pricing/provider data; never fabricated.",
            },
        }
