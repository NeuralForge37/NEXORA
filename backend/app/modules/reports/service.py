"""Reusable tenant-isolated business reporting and analytics service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import User
from app.modules.crm.models import (
    CRMCompany,
    CRMContact,
    CRMLead,
    CRMOpportunity,
    LeadStatus,
    OpportunityStage,
    OpportunityStatus,
    RecordStatus,
)
from app.modules.dashboard.service import DashboardService, validate_date_range
from app.modules.data_management.csv_security import render_safe_csv
from app.modules.operations.models import OpsTask, TaskStatus


class ReportKey(StrEnum):
    SALES_PIPELINE = "sales-pipeline"
    LEAD_CONVERSION = "lead-conversion"
    ACCOUNTS = "accounts"
    TASK_PERFORMANCE = "task-performance"
    OPERATIONAL_SUMMARY = "operational-summary"
    RELIABILITY_AND_AI = "reliability-and-ai"


class ReportingService:
    """Authoritative SQL reporting engine (deterministic metrics; no fabricated ML claims)."""

    @staticmethod
    async def sales_pipeline_report(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        start_dt, end_dt = validate_date_range(date_from, date_to)
        filters = [
            CRMOpportunity.organization_id == organization_id,
            CRMOpportunity.status != OpportunityStatus.ARCHIVED.value,
        ]
        if workspace_id:
            filters.append(CRMOpportunity.workspace_id == workspace_id)
        if start_dt:
            filters.append(CRMOpportunity.created_at >= start_dt)
        if end_dt:
            filters.append(CRMOpportunity.created_at <= end_dt)

        rows = (
            await db.execute(
                select(
                    CRMOpportunity.stage,
                    func.count(CRMOpportunity.id),
                    func.coalesce(func.sum(CRMOpportunity.amount), 0),
                    func.coalesce(
                        func.sum(CRMOpportunity.amount * CRMOpportunity.probability / 100), 0
                    ),
                    func.coalesce(func.avg(CRMOpportunity.probability), 0),
                )
                .where(*filters)
                .group_by(CRMOpportunity.stage)
            )
        ).all()
        by_stage = {r[0]: r for r in rows}

        stage_breakdown: list[dict[str, Any]] = []
        grand_total = Decimal("0.00")
        grand_weighted = Decimal("0.00")
        total_deals = 0
        for st in OpportunityStage:
            row = by_stage.get(st.value)
            count = int(row[1]) if row else 0
            total_val = Decimal(str(row[2])).quantize(Decimal("0.01")) if row else Decimal("0.00")
            weighted_val = Decimal(str(row[3])).quantize(Decimal("0.01")) if row else Decimal("0.00")
            avg_prob = round(float(row[4]), 1) if row else 0.0
            total_deals += count
            grand_total += total_val
            grand_weighted += weighted_val
            stage_breakdown.append(
                {
                    "stage": st.value,
                    "deal_count": count,
                    "total_value": f"{total_val:.2f}",
                    "weighted_value": f"{weighted_val:.2f}",
                    "avg_probability_pct": avg_prob,
                }
            )

        return {
            "report_key": ReportKey.SALES_PIPELINE.value,
            "filters": {
                "workspace_id": workspace_id,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            "summary": {
                "total_opportunities": total_deals,
                "total_value": f"{grand_total:.2f}",
                "weighted_pipeline_value": f"{grand_weighted:.2f}",
            },
            "rows": stage_breakdown,
            "metric_definitions": {
                "weighted_value": "Sum of (opportunity.amount * opportunity.probability / 100) per stage.",
            },
            "unavailable_metrics": [
                "Predictive revenue forecast (no ML forecasting model implemented in Stage 3)."
            ],
        }

    @staticmethod
    async def lead_conversion_report(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        start_dt, end_dt = validate_date_range(date_from, date_to)
        filters = [CRMLead.organization_id == organization_id]
        if workspace_id:
            filters.append(CRMLead.workspace_id == workspace_id)
        if start_dt:
            filters.append(CRMLead.created_at >= start_dt)
        if end_dt:
            filters.append(CRMLead.created_at <= end_dt)

        status_rows = (
            await db.execute(
                select(CRMLead.status, func.count(CRMLead.id))
                .where(*filters)
                .group_by(CRMLead.status)
            )
        ).all()
        by_status = {r[0]: int(r[1]) for r in status_rows}
        total = sum(by_status.values())
        converted = by_status.get(LeadStatus.CONVERTED.value, 0)
        conv_rate = round((converted / total) * 100.0, 2) if total > 0 else None

        source_rows = (
            await db.execute(
                select(
                    CRMLead.source,
                    func.count(CRMLead.id),
                    func.coalesce(
                        func.sum(case((CRMLead.status == LeadStatus.CONVERTED.value, 1), else_=0)),
                        0,
                    ),
                )
                .where(*filters)
                .group_by(CRMLead.source)
                .order_by(func.count(CRMLead.id).desc())
            )
        ).all()
        rows = [
            {
                "source": r[0],
                "total_leads": int(r[1]),
                "converted_leads": int(r[2]),
                "conversion_rate_pct": round((int(r[2]) / int(r[1])) * 100.0, 2)
                if int(r[1]) > 0
                else 0.0,
            }
            for r in source_rows
        ]
        return {
            "report_key": ReportKey.LEAD_CONVERSION.value,
            "filters": {
                "workspace_id": workspace_id,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            "summary": {
                "total_leads": total,
                "converted_leads": converted,
                "conversion_rate_pct": conv_rate,
                "by_status": by_status,
            },
            "rows": rows,
            "metric_definitions": {
                "conversion_rate_pct": "converted_leads / total_leads * 100; null when total_leads == 0.",
            },
            "unavailable_metrics": [
                "Multi-touch marketing attribution (not modeled in Stage 3)."
            ],
        }

    @staticmethod
    async def accounts_report(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        start_dt, end_dt = validate_date_range(date_from, date_to)
        comp_filters = [CRMCompany.organization_id == organization_id]
        if workspace_id:
            comp_filters.append(CRMCompany.workspace_id == workspace_id)
        if start_dt:
            comp_filters.append(CRMCompany.created_at >= start_dt)
        if end_dt:
            comp_filters.append(CRMCompany.created_at <= end_dt)

        companies = list(
            (
                await db.execute(
                    select(CRMCompany)
                    .where(*comp_filters)
                    .order_by(CRMCompany.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        company_ids = [c.id for c in companies]
        contact_counts: dict[str, int] = {}
        opp_totals: dict[str, Decimal] = {}
        if company_ids:
            ct_rows = (
                await db.execute(
                    select(CRMContact.company_id, func.count(CRMContact.id))
                    .where(
                        CRMContact.organization_id == organization_id,
                        CRMContact.company_id.in_(company_ids),
                    )
                    .group_by(CRMContact.company_id)
                )
            ).all()
            contact_counts = {str(r[0]): int(r[1]) for r in ct_rows}

            opp_rows = (
                await db.execute(
                    select(
                        CRMOpportunity.company_id,
                        func.coalesce(func.sum(CRMOpportunity.amount), 0),
                    )
                    .where(
                        CRMOpportunity.organization_id == organization_id,
                        CRMOpportunity.company_id.in_(company_ids),
                        CRMOpportunity.status != OpportunityStatus.ARCHIVED.value,
                    )
                    .group_by(CRMOpportunity.company_id)
                )
            ).all()
            opp_totals = {str(r[0]): Decimal(str(r[1])) for r in opp_rows}

        rows = [
            {
                "company_id": c.id,
                "name": c.name,
                "industry": c.industry or "Unspecified",
                "status": c.status,
                "contact_count": contact_counts.get(c.id, 0),
                "opportunity_value": f"{opp_totals.get(c.id, Decimal('0.00')):.2f}",
            }
            for c in companies
        ]
        active_count = sum(1 for c in companies if c.status == RecordStatus.ACTIVE.value)
        return {
            "report_key": ReportKey.ACCOUNTS.value,
            "filters": {
                "workspace_id": workspace_id,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            "summary": {
                "total_accounts": len(companies),
                "active_accounts": active_count,
                "archived_accounts": len(companies) - active_count,
            },
            "rows": rows,
            "metric_definitions": {
                "opportunity_value": "Total non-archived opportunity value associated with each account.",
            },
            "unavailable_metrics": [
                "Customer health / churn score (requires Stage 4 AI evaluation + billing signals)."
            ],
        }

    @staticmethod
    async def task_performance_report(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        start_dt, end_dt = validate_date_range(date_from, date_to)
        now = utcnow()
        filters = [OpsTask.organization_id == organization_id]
        if workspace_id:
            filters.append(OpsTask.workspace_id == workspace_id)
        if start_dt:
            filters.append(OpsTask.created_at >= start_dt)
        if end_dt:
            filters.append(OpsTask.created_at <= end_dt)

        open_statuses = [
            TaskStatus.TODO.value,
            TaskStatus.IN_PROGRESS.value,
            TaskStatus.IN_REVIEW.value,
            TaskStatus.BLOCKED.value,
        ]
        assignee_rows = (
            await db.execute(
                select(
                    OpsTask.assignee_user_id,
                    User.full_name,
                    func.count(OpsTask.id),
                    func.coalesce(
                        func.sum(case((OpsTask.status == TaskStatus.DONE.value, 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    (OpsTask.status.in_(open_statuses))
                                    & (OpsTask.due_at.is_not(None))
                                    & (OpsTask.due_at < now),
                                    1,
                                ),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                )
                .outerjoin(User, User.id == OpsTask.assignee_user_id)
                .where(*filters)
                .group_by(OpsTask.assignee_user_id, User.full_name)
                .order_by(func.count(OpsTask.id).desc())
            )
        ).all()

        total_tasks = 0
        total_done = 0
        total_overdue = 0
        rows: list[dict[str, Any]] = []
        for r in assignee_rows:
            cnt = int(r[2])
            done = int(r[3])
            overdue = int(r[4])
            total_tasks += cnt
            total_done += done
            total_overdue += overdue
            rows.append(
                {
                    "assignee_user_id": r[0] or "unassigned",
                    "assignee_name": r[1] or "Unassigned",
                    "total_tasks": cnt,
                    "completed_tasks": done,
                    "overdue_tasks": overdue,
                    "completion_rate_pct": round((done / cnt) * 100.0, 2) if cnt > 0 else 0.0,
                }
            )

        return {
            "report_key": ReportKey.TASK_PERFORMANCE.value,
            "filters": {
                "workspace_id": workspace_id,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            "summary": {
                "total_tasks": total_tasks,
                "completed_tasks": total_done,
                "overdue_tasks": total_overdue,
                "completion_rate_pct": round((total_done / total_tasks) * 100.0, 2)
                if total_tasks > 0
                else None,
            },
            "rows": rows,
            "metric_definitions": {
                "completion_rate_pct": "completed_tasks / total_tasks * 100; null when total_tasks == 0.",
                "overdue_tasks": "Open tasks whose due_at is strictly before current UTC timestamp.",
            },
            "unavailable_metrics": [
                "SLA breach forecast (requires SLA policy definitions in later operational stage)."
            ],
        }

    @classmethod
    async def operational_summary_report(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        dash = await DashboardService.get_summary(
            db,
            organization_id=organization_id,
            workspace_id=workspace_id,
            date_from=date_from,
            date_to=date_to,
        )
        rows = [
            {"domain": "CRM", "metric": "active_companies", "value": dash["crm"]["active_companies"]},
            {"domain": "CRM", "metric": "total_contacts", "value": dash["crm"]["total_contacts"]},
            {"domain": "CRM", "metric": "total_leads", "value": dash["crm"]["total_leads"]},
            {"domain": "CRM", "metric": "open_opportunities", "value": dash["crm"]["open_opportunities"]},
            {"domain": "CRM", "metric": "pipeline_value", "value": dash["crm"]["pipeline_value"]},
            {"domain": "CRM", "metric": "won_value", "value": dash["crm"]["won_value"]},
            {"domain": "Operations", "metric": "total_tasks", "value": dash["operations"]["total_tasks"]},
            {"domain": "Operations", "metric": "open_tasks", "value": dash["operations"]["open_tasks"]},
            {"domain": "Operations", "metric": "completed_tasks", "value": dash["operations"]["completed_tasks"]},
            {"domain": "Operations", "metric": "overdue_tasks", "value": dash["operations"]["overdue_tasks"]},
        ]
        return {
            "report_key": ReportKey.OPERATIONAL_SUMMARY.value,
            "filters": dash["scope"],
            "summary": {
                "crm": dash["crm"],
                "operations": {
                    k: v for k, v in dash["operations"].items() if k != "workload_by_assignee"
                },
            },
            "rows": rows,
            "metric_definitions": dash["metric_definitions"],
            "unavailable_metrics": [
                "AI-generated narrative insights (planned extension hook for Stage 4 AI Core)."
            ],
        }

    @staticmethod
    async def reliability_and_ai_report(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        validate_date_range(date_from, date_to)
        from app.modules.observability.service import ObservabilityService

        window_hours = 24
        if date_from and date_to:
            window_hours = max(24, min(720, ((date_to - date_from).days + 1) * 24))
        obs = await ObservabilityService.get_summary(
            db, organization_id=organization_id, collector=None, window_hours=window_hours
        )
        rows = [
            {
                "metric": "workflow_success_rate_pct",
                "value": obs["workflows"]["success_rate_pct"],
                "provenance": obs["workflows"]["provenance"],
                "detail": f"{obs['workflows']['succeeded']}/{obs['workflows']['total_runs']} workflows succeeded",
            },
            {
                "metric": "ai_execution_success_rate_pct",
                "value": obs["ai_agents"]["success_rate_pct"],
                "provenance": obs["ai_agents"]["success_rate_provenance"],
                "detail": f"{obs['ai_agents']['completed_executions']}/{obs['ai_agents']['total_executions']} AI runs completed",
            },
            {
                "metric": "ai_total_tokens",
                "value": obs["ai_agents"]["tokens"]["total_tokens"],
                "provenance": obs["ai_agents"]["tokens"]["provenance"],
                "detail": f"in={obs['ai_agents']['tokens']['input_tokens']}, out={obs['ai_agents']['tokens']['output_tokens']}",
            },
            {
                "metric": "estimated_ai_cost_usd",
                "value": obs["ai_agents"]["estimated_cost"]["estimated_cost_usd"],
                "provenance": obs["ai_agents"]["estimated_cost"]["provenance"],
                "detail": obs["ai_agents"]["estimated_cost"]["note"],
            },
            {
                "metric": "open_dlq_jobs",
                "value": obs["reliability"]["dlq_by_status"].get("OPEN", 0),
                "provenance": "MEASURED",
                "detail": f"Error events in window: {obs['reliability']['error_events_in_window']}",
            },
            {
                "metric": "open_circuit_breakers",
                "value": obs["reliability"]["circuit_breakers_by_state"].get("OPEN", 0),
                "provenance": "MEASURED",
                "detail": f"States: {obs['reliability']['circuit_breakers_by_state']}",
            },
        ]
        return {
            "report_key": ReportKey.RELIABILITY_AND_AI.value,
            "title": "Operational Reliability & AI Usage Report",
            "generated_at": utcnow().isoformat(),
            "scope": {
                "organization_id": organization_id,
                "workspace_id": workspace_id,
                "window_hours": window_hours,
            },
            "summary": obs,
            "rows": rows,
            "unavailable_metrics": [
                "Dollar ROI / time-saved financial value is intentionally NOT fabricated without verified customer wage/SLA inputs."
            ],
        }

    @classmethod
    async def generate_report(
        cls,
        db: AsyncSession,
        *,
        report_key: ReportKey,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, Any]:
        if report_key == ReportKey.SALES_PIPELINE:
            return await cls.sales_pipeline_report(
                db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
            )
        if report_key == ReportKey.LEAD_CONVERSION:
            return await cls.lead_conversion_report(
                db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
            )
        if report_key == ReportKey.ACCOUNTS:
            return await cls.accounts_report(
                db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
            )
        if report_key == ReportKey.TASK_PERFORMANCE:
            return await cls.task_performance_report(
                db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
            )
        if report_key == ReportKey.RELIABILITY_AND_AI:
            return await cls.reliability_and_ai_report(
                db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
            )
        return await cls.operational_summary_report(
            db, organization_id=organization_id, workspace_id=workspace_id, date_from=date_from, date_to=date_to
        )

    @classmethod
    async def export_report_csv(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        report_key: ReportKey,
        workspace_id: str | None,
        date_from: date | None,
        date_to: date | None,
        execution_mode: str,
    ) -> tuple[str, str]:
        report = await cls.generate_report(
            db,
            report_key=report_key,
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            date_from=date_from,
            date_to=date_to,
        )
        rows = report["rows"]
        headers = list(rows[0].keys()) if rows else ["status"]
        csv_rows = rows if rows else [{"status": "no_data_in_range"}]
        csv_text = render_safe_csv(headers, csv_rows)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="REPORT_EXPORTED",
                resource_type="business_report",
                resource_id=report_key.value,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"report_key": report_key.value, "row_count": len(rows)},
            )
            await db.commit()

        return f"nexora_report_{report_key.value}.csv", csv_text
