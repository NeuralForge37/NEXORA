"""Real-data SQL aggregation service for Module 1 (Executive Dashboard)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.core.exceptions import ValidationDomainError
from app.modules.auth.models import User
from app.modules.crm.models import (
    CRMActivity,
    CRMCompany,
    CRMContact,
    CRMLead,
    CRMOpportunity,
    LeadStatus,
    OpportunityStatus,
    RecordStatus,
)
from app.modules.operations.models import OpsTask, OpsTaskActivity, TaskStatus


def validate_date_range(
    date_from: date | None, date_to: date | None
) -> tuple[datetime | None, datetime | None]:
    if date_from and date_to:
        if date_from > date_to:
            raise ValidationDomainError("date_from must be on or before date_to.")
        if (date_to - date_from).days > 365:
            raise ValidationDomainError("Date range cannot exceed 365 days.")
    start_dt = (
        datetime.combine(date_from, time.min, tzinfo=UTC) if date_from else None
    )
    end_dt = (
        datetime.combine(date_to, time.max, tzinfo=UTC) if date_to else None
    )
    return start_dt, end_dt


class DashboardService:
    """Computes tenant- and workspace-scoped Executive Dashboard KPIs from live SQL."""

    @staticmethod
    async def get_summary(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        telemetry_collector: Any = None,
    ) -> dict[str, Any]:
        start_dt, end_dt = validate_date_range(date_from, date_to)
        now = utcnow()

        # 1. Companies aggregate
        comp_filters = [CRMCompany.organization_id == organization_id]
        if workspace_id:
            comp_filters.append(CRMCompany.workspace_id == workspace_id)
        if start_dt:
            comp_filters.append(CRMCompany.created_at >= start_dt)
        if end_dt:
            comp_filters.append(CRMCompany.created_at <= end_dt)
        comp_row = (
            await db.execute(
                select(
                    func.count(CRMCompany.id),
                    func.coalesce(
                        func.sum(case((CRMCompany.status == RecordStatus.ACTIVE.value, 1), else_=0)),
                        0,
                    ),
                ).where(*comp_filters)
            )
        ).one()
        total_companies = int(comp_row[0])
        active_companies = int(comp_row[1])

        # 2. Contacts aggregate
        contact_filters = [
            CRMContact.organization_id == organization_id,
            CRMContact.status == RecordStatus.ACTIVE.value,
        ]
        if workspace_id:
            contact_filters.append(CRMContact.workspace_id == workspace_id)
        if start_dt:
            contact_filters.append(CRMContact.created_at >= start_dt)
        if end_dt:
            contact_filters.append(CRMContact.created_at <= end_dt)
        total_contacts = int(
            (await db.execute(select(func.count(CRMContact.id)).where(*contact_filters))).scalar_one()
        )

        # 3. Leads aggregate
        lead_filters = [CRMLead.organization_id == organization_id]
        if workspace_id:
            lead_filters.append(CRMLead.workspace_id == workspace_id)
        if start_dt:
            lead_filters.append(CRMLead.created_at >= start_dt)
        if end_dt:
            lead_filters.append(CRMLead.created_at <= end_dt)
        lead_row = (
            await db.execute(
                select(
                    func.count(CRMLead.id),
                    func.coalesce(
                        func.sum(case((CRMLead.status == LeadStatus.NEW.value, 1), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(case((CRMLead.status == LeadStatus.QUALIFIED.value, 1), else_=0)),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((CRMLead.status == LeadStatus.CONVERTED.value, 1), else_=0)),
                        0,
                    ),
                ).where(*lead_filters)
            )
        ).one()
        total_leads, new_leads, qualified_leads, converted_leads = (
            int(lead_row[0]),
            int(lead_row[1]),
            int(lead_row[2]),
            int(lead_row[3]),
        )

        # 4. Opportunities aggregate (single SQL query)
        opp_filters = [
            CRMOpportunity.organization_id == organization_id,
            CRMOpportunity.status != OpportunityStatus.ARCHIVED.value,
        ]
        if workspace_id:
            opp_filters.append(CRMOpportunity.workspace_id == workspace_id)
        if start_dt:
            opp_filters.append(CRMOpportunity.created_at >= start_dt)
        if end_dt:
            opp_filters.append(CRMOpportunity.created_at <= end_dt)
        opp_row = (
            await db.execute(
                select(
                    func.coalesce(
                        func.sum(case((CRMOpportunity.status == OpportunityStatus.OPEN.value, 1), else_=0)),
                        0,
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (CRMOpportunity.status == OpportunityStatus.OPEN.value, CRMOpportunity.amount),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((CRMOpportunity.status == OpportunityStatus.WON.value, 1), else_=0)),
                        0,
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (CRMOpportunity.status == OpportunityStatus.WON.value, CRMOpportunity.amount),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                    func.coalesce(
                        func.sum(case((CRMOpportunity.status == OpportunityStatus.LOST.value, 1), else_=0)),
                        0,
                    ),
                    func.coalesce(
                        func.sum(
                            case(
                                (CRMOpportunity.status == OpportunityStatus.LOST.value, CRMOpportunity.amount),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                ).where(*opp_filters)
            )
        ).one()
        open_opps = int(opp_row[0])
        pipeline_val = Decimal(str(opp_row[1]))
        won_opps = int(opp_row[2])
        won_val = Decimal(str(opp_row[3]))
        lost_opps = int(opp_row[4])
        lost_val = Decimal(str(opp_row[5]))
        closed_total = won_opps + lost_opps
        win_rate_pct = round((won_opps / closed_total) * 100.0, 2) if closed_total > 0 else None

        # 5. Operations Tasks aggregate (single SQL query)
        task_filters = [OpsTask.organization_id == organization_id]
        if workspace_id:
            task_filters.append(OpsTask.workspace_id == workspace_id)
        if start_dt:
            task_filters.append(OpsTask.created_at >= start_dt)
        if end_dt:
            task_filters.append(OpsTask.created_at <= end_dt)

        open_statuses = [
            TaskStatus.TODO.value,
            TaskStatus.IN_PROGRESS.value,
            TaskStatus.IN_REVIEW.value,
            TaskStatus.BLOCKED.value,
        ]
        task_row = (
            await db.execute(
                select(
                    func.count(OpsTask.id),
                    func.coalesce(
                        func.sum(case((OpsTask.status.in_(open_statuses), 1), else_=0)), 0
                    ),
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
                    func.coalesce(
                        func.sum(
                            case(
                                (
                                    (OpsTask.status.in_(open_statuses))
                                    & (OpsTask.assignee_user_id.is_(None)),
                                    1,
                                ),
                                else_=0,
                            )
                        ),
                        0,
                    ),
                ).where(*task_filters)
            )
        ).one()
        total_tasks, open_tasks, completed_tasks, overdue_tasks, unassigned_tasks = (
            int(task_row[0]),
            int(task_row[1]),
            int(task_row[2]),
            int(task_row[3]),
            int(task_row[4]),
        )

        # 6. Operational workload grouped by assignee (single SQL JOIN, no N+1)
        workload_rows = (
            await db.execute(
                select(
                    OpsTask.assignee_user_id,
                    User.full_name,
                    func.count(OpsTask.id),
                )
                .outerjoin(User, User.id == OpsTask.assignee_user_id)
                .where(*task_filters, OpsTask.status.in_(open_statuses))
                .group_by(OpsTask.assignee_user_id, User.full_name)
                .order_by(func.count(OpsTask.id).desc())
                .limit(20)
            )
        ).all()
        workload = [
            {
                "assignee_user_id": r[0],
                "assignee_name": r[1] or "Unassigned",
                "open_tasks": int(r[2]),
            }
            for r in workload_rows
        ]

        # 7. Recent business activities (CRM + Operations merged, capped)
        crm_act_q = select(CRMActivity).where(CRMActivity.organization_id == organization_id)
        ops_act_q = select(OpsTaskActivity).where(OpsTaskActivity.organization_id == organization_id)
        if workspace_id:
            crm_act_q = crm_act_q.where(CRMActivity.workspace_id == workspace_id)
            ops_act_q = ops_act_q.where(OpsTaskActivity.workspace_id == workspace_id)

        crm_acts = list(
            (await db.execute(crm_act_q.order_by(CRMActivity.created_at.desc()).limit(10)))
            .scalars()
            .all()
        )
        ops_acts = list(
            (await db.execute(ops_act_q.order_by(OpsTaskActivity.created_at.desc()).limit(10)))
            .scalars()
            .all()
        )
        merged_activities = [
            {
                "source": "crm",
                "id": a.id,
                "action": a.activity_type,
                "summary": a.subject,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "created_at": a.created_at.isoformat(),
            }
            for a in crm_acts
        ] + [
            {
                "source": "operations",
                "id": a.id,
                "action": a.action,
                "summary": a.summary,
                "entity_type": "ops_task",
                "entity_id": a.task_id,
                "created_at": a.created_at.isoformat(),
            }
            for a in ops_acts
        ]
        merged_activities.sort(key=lambda item: item["created_at"], reverse=True)

        # 8. Honest period comparison (only when explicit range provided and prior records exist)
        period_comparison: dict[str, Any] = {
            "available": False,
            "reason": "Provide both date_from and date_to to compare against the prior equal period.",
        }
        if start_dt and end_dt and date_from and date_to:
            span_days = (date_to - date_from).days + 1
            prev_start = start_dt - timedelta(days=span_days)
            prev_end = start_dt - timedelta(microseconds=1)
            prev_lead_filters = [
                CRMLead.organization_id == organization_id,
                CRMLead.created_at >= prev_start,
                CRMLead.created_at <= prev_end,
            ]
            prev_task_filters = [
                OpsTask.organization_id == organization_id,
                OpsTask.created_at >= prev_start,
                OpsTask.created_at <= prev_end,
            ]
            if workspace_id:
                prev_lead_filters.append(CRMLead.workspace_id == workspace_id)
                prev_task_filters.append(OpsTask.workspace_id == workspace_id)
            prev_leads = int(
                (await db.execute(select(func.count(CRMLead.id)).where(*prev_lead_filters))).scalar_one()
            )
            prev_tasks = int(
                (await db.execute(select(func.count(OpsTask.id)).where(*prev_task_filters))).scalar_one()
            )
            if prev_leads > 0 or prev_tasks > 0:
                period_comparison = {
                    "available": True,
                    "prior_period_start": prev_start.date().isoformat(),
                    "prior_period_end": prev_end.date().isoformat(),
                    "leads_delta": total_leads - prev_leads,
                    "tasks_delta": total_tasks - prev_tasks,
                }
            else:
                period_comparison = {
                    "available": False,
                    "reason": "No historical records exist in the immediately preceding period for reliable comparison.",
                }

        from app.modules.observability.service import ObservabilityService

        obs_summary = await ObservabilityService.get_summary(
            db,
            organization_id=organization_id,
            collector=telemetry_collector,
            window_hours=24,
        )
        wf_sec = obs_summary["workflows"]
        ai_sec = obs_summary["ai_agents"]
        api_sec = obs_summary["api"]
        rel_sec = obs_summary["reliability"]
        dlq_open = int(rel_sec["dlq_by_status"].get("OPEN", 0))
        cb_open = int(rel_sec["circuit_breakers_by_state"].get("OPEN", 0))
        failed_automations = int(wf_sec["failed"]) + int(ai_sec["failed_or_blocked_executions"])

        reliability_and_ai = {
            "window_hours": 24,
            "workflow_total_runs": wf_sec["total_runs"],
            "workflow_success_rate_pct": wf_sec["success_rate_pct"],
            "ai_total_executions": ai_sec["total_executions"],
            "ai_success_rate_pct": ai_sec["success_rate_pct"],
            "ai_total_tokens": ai_sec["tokens"]["total_tokens"],
            "estimated_ai_cost_usd": ai_sec["estimated_cost"]["estimated_cost_usd"],
            "ai_cost_status": ai_sec["estimated_cost"]["status"],
            "api_request_count": api_sec["total_requests"],
            "api_error_rate_pct": api_sec["error_rate_pct"],
            "api_avg_latency_ms": api_sec["latency"]["avg_ms"],
            "api_p95_latency_ms": api_sec["latency"]["p95_ms"],
            "open_dlq_jobs": dlq_open,
            "open_circuit_breakers": cb_open,
            "error_events_24h": rel_sec["error_events_in_window"],
            "automation_failures_24h": failed_automations,
            "metric_provenance": {
                "workflow_success_rate_pct": wf_sec["provenance"],
                "ai_success_rate_pct": ai_sec["success_rate_provenance"],
                "ai_total_tokens": ai_sec["tokens"]["provenance"],
                "estimated_ai_cost_usd": ai_sec["estimated_cost"]["provenance"],
                "api_p95_latency_ms": api_sec["latency"]["provenance"],
                "open_dlq_jobs": "MEASURED",
                "open_circuit_breakers": "MEASURED",
                "automation_failures_24h": "MEASURED",
            },
        }

        return {
            "scope": {
                "organization_id": organization_id,
                "workspace_id": workspace_id,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
            "crm": {
                "total_companies": total_companies,
                "active_companies": active_companies,
                "total_contacts": total_contacts,
                "total_leads": total_leads,
                "new_leads": new_leads,
                "qualified_leads": qualified_leads,
                "converted_leads": converted_leads,
                "open_opportunities": open_opps,
                "pipeline_value": f"{pipeline_val:.2f}",
                "won_opportunities": won_opps,
                "won_value": f"{won_val:.2f}",
                "lost_opportunities": lost_opps,
                "lost_value": f"{lost_val:.2f}",
                "win_rate_pct": win_rate_pct,
            },
            "operations": {
                "total_tasks": total_tasks,
                "open_tasks": open_tasks,
                "completed_tasks": completed_tasks,
                "overdue_tasks": overdue_tasks,
                "unassigned_tasks": unassigned_tasks,
                "workload_by_assignee": workload,
            },
            "reliability_and_ai": reliability_and_ai,
            "recent_activities": merged_activities[:15],
            "period_comparison": period_comparison,
            "metric_definitions": {
                "pipeline_value": "Sum of amount for all non-archived OPEN opportunities in scope.",
                "win_rate_pct": "won_opportunities / (won_opportunities + lost_opportunities) * 100; null when 0 closed deals.",
                "overdue_tasks": "Count of non-DONE, non-CANCELLED tasks whose UTC due_at is strictly in the past.",
            },
        }
