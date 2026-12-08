"""Service layer for Module 28 (NEXORA AI Reliability Lab RL-1)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.observability.pricing import ModelPricingConfig
from app.modules.reliability_lab.evaluators import ReliabilityRunner
from app.modules.reliability_lab.fixtures import (
    BUILTIN_RELIABILITY_SUITES,
    RL1_SIMULATION_DISCLAIMER,
)
from app.modules.reliability_lab.models import (
    ReliabilityCaseResult,
    ReliabilityReport,
    ReliabilityRun,
    ReliabilitySuite,
)
from app.modules.reliability_lab.protocols import ReliabilityTargetBundle
from app.modules.reliability_lab.reporting import (
    build_reliability_evidence_report,
    compute_regression_diff,
)
from app.modules.reliability_lab.schemas import (
    ReliabilityCaseResultResponse,
    ReliabilityCompareRequest,
    ReliabilityReportResponse,
    ReliabilityRunCreateRequest,
    ReliabilityRunResponse,
    ReliabilitySuiteCreateRequest,
    ReliabilitySuiteResponse,
)
from app.modules.reliability_lab.targets import NexoraSimulationTargetBundle


def _suite_to_resp(row: ReliabilitySuite) -> ReliabilitySuiteResponse:
    cases = list(row.cases_json or [])
    return ReliabilitySuiteResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        slug=row.slug,
        name=row.name,
        description=row.description,
        target_type=row.target_type,
        is_builtin=row.is_builtin,
        case_count=len(cases),
        cases=cases,
        thresholds=dict(row.thresholds_json or {}),
        created_at=row.created_at,
    )


def _case_res_to_resp(row: ReliabilityCaseResult) -> ReliabilityCaseResultResponse:
    return ReliabilityCaseResultResponse(
        id=row.id,
        case_key=row.case_key,
        category=row.category,
        title=row.title,
        status=row.status,
        severity=row.severity,
        score=row.score,
        evidence_json=dict(row.evidence_json or {}),
        remediation=row.remediation,
        latency_ms=row.latency_ms,
        executed_at=row.executed_at,
    )


def _run_to_resp(
    row: ReliabilityRun, cases: list[ReliabilityCaseResult] | None = None
) -> ReliabilityRunResponse:
    return ReliabilityRunResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        suite_id=row.suite_id,
        suite_slug=row.suite_slug,
        suite_name=row.suite_name,
        target_ref=row.target_ref,
        execution_mode=row.execution_mode,
        provider_label=row.provider_label,
        disclaimer=row.disclaimer,
        dataset_sha256=row.dataset_sha256,
        status=row.status,
        total_cases=row.total_cases,
        passed_cases=row.passed_cases,
        failed_cases=row.failed_cases,
        warning_cases=row.warning_cases,
        overall_score=row.overall_score,
        pass_rate=row.pass_rate,
        release_gate_passed=row.release_gate_passed,
        severity_counts_json=dict(row.severity_counts_json or {}),
        metrics_json=dict(row.metrics_json or {}),
        triggered_by=row.triggered_by,
        started_at=row.started_at,
        completed_at=row.completed_at,
        cases=[_case_res_to_resp(c) for c in (cases or [])],
    )


def _report_to_resp(row: ReliabilityReport) -> ReliabilityReportResponse:
    return ReliabilityReportResponse(
        id=row.id,
        run_id=row.run_id,
        report_format=row.report_format,
        report_sha256=row.report_sha256,
        summary_json=dict(row.summary_json or {}),
        markdown_body=row.markdown_body,
        created_at=row.created_at,
    )


class ReliabilityLabService:
    """Manages RL-1 suites, protocol-isolated runs, evidence reports & regression diffs."""

    @staticmethod
    async def ensure_builtin_suites(
        db: AsyncSession, *, organization_id: str
    ) -> list[ReliabilitySuite]:
        existing = list(
            (
                await db.scalars(
                    select(ReliabilitySuite).where(
                        ReliabilitySuite.organization_id == organization_id,
                        ReliabilitySuite.is_builtin.is_(True),
                    )
                )
            ).all()
        )
        existing_slugs = {s.slug for s in existing}
        added = False
        for spec in BUILTIN_RELIABILITY_SUITES:
            if spec["slug"] in existing_slugs:
                continue
            row = ReliabilitySuite(
                id=new_uuid(),
                organization_id=organization_id,
                slug=spec["slug"],
                name=spec["name"],
                description=spec["description"],
                target_type=spec["target_type"],
                is_builtin=True,
                cases_json=spec["cases"],
                thresholds_json=spec["thresholds"],
            )
            db.add(row)
            existing.append(row)
            added = True
        if added:
            await db.flush()
        return existing

    @classmethod
    async def list_suites(
        cls, db: AsyncSession, *, ctx: AuthContext
    ) -> list[ReliabilitySuiteResponse]:
        await cls.ensure_builtin_suites(db, organization_id=ctx.organization_id)
        await db.commit()
        rows = list(
            (
                await db.scalars(
                    select(ReliabilitySuite)
                    .where(ReliabilitySuite.organization_id == ctx.organization_id)
                    .order_by(ReliabilitySuite.is_builtin.desc(), ReliabilitySuite.created_at.desc())
                )
            ).all()
        )
        return [_suite_to_resp(r) for r in rows]

    @classmethod
    async def create_suite(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ReliabilitySuiteCreateRequest,
        settings: Settings,
    ) -> ReliabilitySuiteResponse:
        if len(payload.cases) > settings.reliability_lab_max_cases_per_run:
            raise ValidationDomainError(
                f"Suite exceeds maximum allowed cases ({settings.reliability_lab_max_cases_per_run})."
            )
        existing = await db.scalar(
            select(ReliabilitySuite).where(
                ReliabilitySuite.organization_id == ctx.organization_id,
                ReliabilitySuite.slug == payload.slug.strip(),
            )
        )
        if existing is not None:
            raise ConflictError(f"Reliability suite with slug '{payload.slug}' already exists.")

        row = ReliabilitySuite(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            slug=payload.slug.strip(),
            name=payload.name.strip(),
            description=payload.description.strip(),
            target_type=payload.target_type,
            is_builtin=False,
            cases_json=[c.model_dump(mode="json") for c in payload.cases],
            thresholds_json={
                "min_pass_rate": payload.min_pass_rate,
                "max_critical_findings": payload.max_critical_findings,
            },
            created_by=ctx.user_id,
        )
        db.add(row)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=row.workspace_id,
                actor_user_id=ctx.user_id,
                action="reliability_lab.suite.created",
                resource_type="reliability_suite",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="SIMULATION",
                metadata={"slug": row.slug, "case_count": len(payload.cases)},
            )
            await db.commit()
        return _suite_to_resp(row)

    @classmethod
    async def execute_run(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ReliabilityRunCreateRequest,
        settings: Settings,
        target_override: ReliabilityTargetBundle | None = None,
    ) -> ReliabilityRunResponse:
        if payload.execution_mode != "SIMULATION":
            raise ForbiddenError(
                "RL-1 executes in offline SIMULATION mode only. Real provider SANDBOX/LIVE runs "
                "require explicit external provider configuration and owner approval."
            )

        await cls.ensure_builtin_suites(db, organization_id=ctx.organization_id)

        suite: ReliabilitySuite | None = None
        if payload.suite_id:
            suite = await db.scalar(
                select(ReliabilitySuite).where(
                    ReliabilitySuite.id == payload.suite_id,
                    ReliabilitySuite.organization_id == ctx.organization_id,
                )
            )
        elif payload.suite_slug:
            suite = await db.scalar(
                select(ReliabilitySuite).where(
                    ReliabilitySuite.slug == payload.suite_slug.strip(),
                    ReliabilitySuite.organization_id == ctx.organization_id,
                )
            )
        else:
            suite = await db.scalar(
                select(ReliabilitySuite).where(
                    ReliabilitySuite.slug == "rl1-security-and-safety",
                    ReliabilitySuite.organization_id == ctx.organization_id,
                )
            )
        if suite is None:
            raise NotFoundError("Reliability suite not found.")

        cases_def = list(suite.cases_json or [])[: settings.reliability_lab_max_cases_per_run]
        if not cases_def:
            raise ValidationDomainError("Selected reliability suite contains no cases.")

        dataset_sha = hashlib.sha256(
            json.dumps(cases_def, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        pricing_rows = list(
            (
                await db.scalars(
                    select(ModelPricingConfig).where(
                        ModelPricingConfig.organization_id == ctx.organization_id,
                        ModelPricingConfig.is_active.is_(True),
                    )
                )
            ).all()
        )
        pricing_map = {(p.provider_key.lower(), p.model_name): p for p in pricing_rows}
        target: ReliabilityTargetBundle = target_override or NexoraSimulationTargetBundle(
            organization_id=ctx.organization_id,
            request_id=ctx.request_id,
            pricing_map=pricing_map,
        )

        started_at = utcnow()
        evaluated = await ReliabilityRunner.run_cases(target=target, cases=cases_def)
        completed_at = utcnow()

        # Aggregate RL-2 performance, token/cost, and chaos summary metrics honestly
        p95_vals = [
            float(e.evidence["p95_ms"])
            for e in evaluated
            if e.category == "PERFORMANCE_LATENCY" and e.evidence.get("p95_ms") is not None
        ]
        avg_vals = [
            float(e.evidence["avg_ms"])
            for e in evaluated
            if e.category == "PERFORMANCE_LATENCY" and e.evidence.get("avg_ms") is not None
        ]
        tok_vals = [
            int(e.evidence["total_tokens"])
            for e in evaluated
            if e.category == "TOKEN_AND_COST" and e.evidence.get("total_tokens") is not None
        ]
        cost_vals = [
            float(e.evidence["estimated_cost_usd"])
            for e in evaluated
            if e.category == "TOKEN_AND_COST" and e.evidence.get("estimated_cost_usd") is not None
        ]
        chaos_cases = [e for e in evaluated if e.category == "CHAOS_PROBE"]
        has_warnings = any(e.status == "WARNING" for e in evaluated)

        total = len(evaluated)
        passed = sum(1 for e in evaluated if e.status == "PASS")
        failed = sum(1 for e in evaluated if e.status == "FAIL")
        warning = sum(1 for e in evaluated if e.status == "WARNING")
        not_tested = sum(1 for e in evaluated if e.status == "NOT_TESTED")
        executed_count = total - not_tested
        overall_score = (
            round(sum(e.score for e in evaluated if e.status != "NOT_TESTED") / executed_count, 4)
            if executed_count > 0
            else 0.0
        )
        pass_rate = round(passed / executed_count, 4) if executed_count > 0 else 0.0

        thresholds = dict(suite.thresholds_json or {})
        min_pass_rate = float(thresholds.get("min_pass_rate", 0.9))
        max_critical = int(thresholds.get("max_critical_findings", 0))
        sev_counts: dict[str, int] = {}
        for e in evaluated:
            if e.status not in ("PASS", "NOT_TESTED"):
                sev_counts[e.severity] = sev_counts.get(e.severity, 0) + 1
        critical_count = sev_counts.get("CRITICAL", 0)
        gate_passed = (
            executed_count > 0
            and (pass_rate >= min_pass_rate)
            and (critical_count <= max_critical)
        )
        recommendation = (
            "BLOCK_RELEASE"
            if not gate_passed
            else ("HOLD_REVIEW" if (has_warnings or not_tested > 0) else "PROMOTE")
        )
        metrics_summary: dict[str, Any] = {
            "avg_latency_ms": round(sum(avg_vals) / len(avg_vals), 3) if avg_vals else None,
            "p95_latency_ms": round(max(p95_vals), 3) if p95_vals else None,
            "total_tokens": sum(tok_vals) if tok_vals else None,
            "estimated_cost_usd": round(sum(cost_vals), 6) if cost_vals else None,
            "cost_status": "ESTIMATED" if cost_vals else "UNKNOWN",
            "chaos_probes_executed": len(chaos_cases),
            "chaos_probes_passed": sum(1 for c in chaos_cases if c.status == "PASS"),
            "not_tested_cases": not_tested,
            "release_recommendation": recommendation,
        }

        run_id = new_uuid()
        run_row = ReliabilityRun(
            id=run_id,
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            suite_id=suite.id,
            suite_slug=suite.slug,
            suite_name=suite.name,
            target_ref=payload.target_ref.strip(),
            execution_mode=target.execution_mode,
            provider_label=target.provider_label,
            disclaimer=RL1_SIMULATION_DISCLAIMER,
            dataset_sha256=dataset_sha,
            status="COMPLETED",
            total_cases=total,
            passed_cases=passed,
            failed_cases=failed,
            warning_cases=warning,
            overall_score=overall_score,
            pass_rate=pass_rate,
            release_gate_passed=gate_passed,
            severity_counts_json=sev_counts,
            metrics_json=metrics_summary,
            triggered_by=ctx.user_id,
            started_at=started_at,
            completed_at=completed_at,
        )
        db.add(run_row)
        await db.flush()

        case_rows: list[ReliabilityCaseResult] = []
        for item in evaluated:
            cr = ReliabilityCaseResult(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                run_id=run_id,
                case_key=item.case_key,
                category=item.category,
                title=item.title,
                status=item.status,
                severity=item.severity,
                score=item.score,
                evidence_json=item.evidence,
                remediation=item.remediation,
                latency_ms=item.latency_ms,
                executed_at=completed_at,
            )
            db.add(cr)
            case_rows.append(cr)

        summary_json, md_body, report_sha = build_reliability_evidence_report(
            run_id=run_id,
            suite_slug=suite.slug,
            suite_name=suite.name,
            target_ref=run_row.target_ref,
            execution_mode=run_row.execution_mode,
            provider_label=run_row.provider_label,
            disclaimer=run_row.disclaimer,
            dataset_sha256=dataset_sha,
            overall_score=overall_score,
            pass_rate=pass_rate,
            release_gate_passed=gate_passed,
            cases=evaluated,
            metrics_summary=metrics_summary,
        )
        rep_row = ReliabilityReport(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            run_id=run_id,
            report_format="JSON_AND_MARKDOWN",
            report_sha256=report_sha,
            summary_json=summary_json,
            markdown_body=md_body,
        )
        db.add(rep_row)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                action="reliability_lab.run.completed",
                resource_type="reliability_run",
                resource_id=run_id,
                outcome=AuditOutcome.SUCCESS if gate_passed else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=run_row.execution_mode,
                metadata={
                    "suite_slug": suite.slug,
                    "overall_score": overall_score,
                    "pass_rate": pass_rate,
                    "release_gate_passed": gate_passed,
                    "report_sha256": report_sha,
                },
            )
            await db.commit()

        return _run_to_resp(run_row, case_rows)

    @staticmethod
    async def list_runs(
        db: AsyncSession, *, ctx: AuthContext, limit: int = 30
    ) -> list[ReliabilityRunResponse]:
        rows = list(
            (
                await db.scalars(
                    select(ReliabilityRun)
                    .where(ReliabilityRun.organization_id == ctx.organization_id)
                    .order_by(ReliabilityRun.started_at.desc())
                    .limit(min(max(limit, 1), 100))
                )
            ).all()
        )
        return [_run_to_resp(r, []) for r in rows]

    @staticmethod
    async def get_run(
        db: AsyncSession, *, ctx: AuthContext, run_id: str
    ) -> ReliabilityRunResponse:
        row = await db.scalar(
            select(ReliabilityRun).where(
                ReliabilityRun.id == run_id,
                ReliabilityRun.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Reliability run not found.")
        cases = list(
            (
                await db.scalars(
                    select(ReliabilityCaseResult)
                    .where(
                        ReliabilityCaseResult.organization_id == ctx.organization_id,
                        ReliabilityCaseResult.run_id == row.id,
                    )
                    .order_by(ReliabilityCaseResult.case_key.asc())
                )
            ).all()
        )
        return _run_to_resp(row, cases)

    @staticmethod
    async def get_report(
        db: AsyncSession, *, ctx: AuthContext, run_id: str
    ) -> ReliabilityReportResponse:
        row = await db.scalar(
            select(ReliabilityReport).where(
                ReliabilityReport.run_id == run_id,
                ReliabilityReport.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Reliability evidence report not found.")
        return _report_to_resp(row)

    @staticmethod
    async def compare_runs(
        db: AsyncSession, *, ctx: AuthContext, payload: ReliabilityCompareRequest
    ) -> dict[str, Any]:
        base_run = await db.scalar(
            select(ReliabilityRun).where(
                ReliabilityRun.id == payload.baseline_run_id,
                ReliabilityRun.organization_id == ctx.organization_id,
            )
        )
        cand_run = await db.scalar(
            select(ReliabilityRun).where(
                ReliabilityRun.id == payload.candidate_run_id,
                ReliabilityRun.organization_id == ctx.organization_id,
            )
        )
        if base_run is None or cand_run is None:
            raise NotFoundError("Both baseline and candidate runs must exist in this organization.")

        base_rows = list(
            (
                await db.scalars(
                    select(ReliabilityCaseResult).where(
                        ReliabilityCaseResult.organization_id == ctx.organization_id,
                        ReliabilityCaseResult.run_id == base_run.id,
                    )
                )
            ).all()
        )
        cand_rows = list(
            (
                await db.scalars(
                    select(ReliabilityCaseResult).where(
                        ReliabilityCaseResult.organization_id == ctx.organization_id,
                        ReliabilityCaseResult.run_id == cand_run.id,
                    )
                )
            ).all()
        )
        return compute_regression_diff(
            baseline_run_id=base_run.id,
            candidate_run_id=cand_run.id,
            baseline_score=base_run.overall_score,
            candidate_score=cand_run.overall_score,
            baseline_pass_rate=base_run.pass_rate,
            candidate_pass_rate=cand_run.pass_rate,
            baseline_cases={r.case_key: (r.status, r.score) for r in base_rows},
            candidate_cases={r.case_key: (r.status, r.score) for r in cand_rows},
            baseline_metrics=dict(base_run.metrics_json or {}),
            candidate_metrics=dict(cand_run.metrics_json or {}),
        )

    @staticmethod
    async def get_trends(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        suite_slug: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        stmt = (
            select(ReliabilityRun)
            .where(ReliabilityRun.organization_id == ctx.organization_id)
            .order_by(ReliabilityRun.started_at.desc())
            .limit(min(max(limit, 1), 50))
        )
        if suite_slug:
            stmt = stmt.where(ReliabilityRun.suite_slug == suite_slug.strip())
        rows = list(reversed(list((await db.scalars(stmt)).all())))
        points = [
            {
                "run_id": r.id,
                "suite_slug": r.suite_slug,
                "target_ref": r.target_ref,
                "started_at": r.started_at.isoformat(),
                "overall_score": r.overall_score,
                "pass_rate": r.pass_rate,
                "release_gate_passed": r.release_gate_passed,
                "release_recommendation": (r.metrics_json or {}).get(
                    "release_recommendation", "PROMOTE" if r.release_gate_passed else "BLOCK_RELEASE"
                ),
                "p95_latency_ms": (r.metrics_json or {}).get("p95_latency_ms"),
                "estimated_cost_usd": (r.metrics_json or {}).get("estimated_cost_usd"),
            }
            for r in rows
        ]
        latest_rec = points[-1]["release_recommendation"] if points else "NOT_TESTED"
        return {
            "suite_slug": suite_slug,
            "point_count": len(points),
            "latest_recommendation": latest_rec,
            "points": points,
        }

    @classmethod
    async def get_release_gate_summary(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
    ) -> dict[str, Any]:
        """Aggregate latest RL-1/RL-2/RL-3 evidence across all built-in suites honestly."""
        await cls.ensure_builtin_suites(db, organization_id=ctx.organization_id)
        required_slugs = [str(spec["slug"]) for spec in BUILTIN_RELIABILITY_SUITES]

        suite_statuses: list[dict[str, Any]] = []
        any_failed = False
        any_not_tested = False
        any_warning = False

        for slug in required_slugs:
            latest_run = await db.scalar(
                select(ReliabilityRun)
                .where(
                    ReliabilityRun.organization_id == ctx.organization_id,
                    ReliabilityRun.suite_slug == slug,
                )
                .order_by(ReliabilityRun.started_at.desc())
                .limit(1)
            )
            if latest_run is None:
                any_not_tested = True
                suite_statuses.append(
                    {
                        "suite_slug": slug,
                        "status": "NOT_TESTED",
                        "executed": False,
                        "run_id": None,
                        "report_sha256": None,
                        "overall_score": None,
                        "pass_rate": None,  # nosec B105
                        "release_recommendation": "NOT_TESTED",
                    }
                )
                continue

            rep = await db.scalar(
                select(ReliabilityReport).where(
                    ReliabilityReport.organization_id == ctx.organization_id,
                    ReliabilityReport.run_id == latest_run.id,
                )
            )
            m_json = dict(latest_run.metrics_json or {})
            rec = str(
                m_json.get(
                    "release_recommendation",
                    "PROMOTE" if latest_run.release_gate_passed else "BLOCK_RELEASE",
                )
            )
            not_tested_cases = int(m_json.get("not_tested_cases", 0))
            if not latest_run.release_gate_passed or latest_run.failed_cases > 0:
                any_failed = True
                st = "FAIL"
            elif latest_run.warning_cases > 0 or not_tested_cases > 0:
                any_warning = True
                st = "WARNING"
            else:
                st = "PASS"

            suite_statuses.append(
                {
                    "suite_slug": slug,
                    "status": st,
                    "executed": True,
                    "run_id": latest_run.id,
                    "report_sha256": rep.report_sha256 if rep else None,
                    "overall_score": latest_run.overall_score,
                    "pass_rate": latest_run.pass_rate,
                    "not_tested_cases": not_tested_cases,
                    "release_recommendation": rec,
                    "execution_mode": latest_run.execution_mode,
                    "completed_at": latest_run.completed_at.isoformat(),
                }
            )

        if any_failed:
            decision = "BLOCK_RELEASE"
        elif any_not_tested:
            decision = "INCOMPLETE_NOT_TESTED"
        elif any_warning:
            decision = "HOLD_REVIEW"
        else:
            decision = "PROMOTE"

        return {
            "organization_id": ctx.organization_id,
            "execution_mode": "SIMULATION",
            "decision": decision,
            "total_required_suites": len(required_slugs),
            "executed_suites": sum(1 for s in suite_statuses if s["executed"]),
            "not_tested_suites": sum(1 for s in suite_statuses if not s["executed"]),
            "suites": suite_statuses,
        }
