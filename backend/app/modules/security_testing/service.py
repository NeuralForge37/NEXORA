"""Service layer for Module 22 (Security Testing Center)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError
from app.core.logging import redact_sensitive_data
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.security_testing.engine import execute_internal_security_suite
from app.modules.security_testing.models import (
    SecurityCheckStatus,
    SecuritySeverity,
    SecurityTestCategory,
    SecurityTestResult,
    SecurityTestRun,
)
from app.modules.security_testing.schemas import (
    SecurityTestResultResponse,
    SecurityTestRunRequest,
    SecurityTestRunResponse,
)

_SEVERITY_ORDER = {
    SecuritySeverity.INFO.value: 0,
    SecuritySeverity.LOW.value: 1,
    SecuritySeverity.MEDIUM.value: 2,
    SecuritySeverity.HIGH.value: 3,
    SecuritySeverity.CRITICAL.value: 4,
}


def _result_to_resp(row: SecurityTestResult) -> SecurityTestResultResponse:
    return SecurityTestResultResponse(
        id=row.id,
        category=row.category,
        check_key=row.check_key,
        title=row.title,
        status=row.status,
        severity=row.severity,
        executed=row.executed,
        evidence_json=dict(row.evidence_json or {}),
        remediation=row.remediation,
        duration_ms=row.duration_ms,
        executed_at=row.executed_at,
    )


def _run_to_resp(
    row: SecurityTestRun, results: list[SecurityTestResult] | None = None
) -> SecurityTestRunResponse:
    return SecurityTestRunResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        suite_name=row.suite_name,
        execution_mode=row.execution_mode,
        triggered_by=row.triggered_by,
        status=row.status,
        total_checks=row.total_checks,
        passed_count=row.passed_count,
        failed_count=row.failed_count,
        warning_count=row.warning_count,
        not_tested_count=row.not_tested_count,
        overall_risk_level=row.overall_risk_level,
        summary_json=dict(row.summary_json or {}),
        started_at=row.started_at,
        completed_at=row.completed_at,
        results=[_result_to_resp(r) for r in (results or [])],
    )


class SecurityTestingService:
    """Orchestrates controlled internal security runs, persistence, and audit logging."""

    @staticmethod
    def list_categories() -> list[dict[str, str]]:
        return [
            {
                "category": cat.value,
                "label": cat.value.replace("_", " ").title(),
                "scope": "INTERNAL_CONTROLLED_ONLY",
            }
            for cat in SecurityTestCategory
        ]

    @classmethod
    async def run_suite(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: SecurityTestRunRequest,
        settings: Settings,
    ) -> SecurityTestRunResponse:
        started_at = utcnow()
        executed_checks = await execute_internal_security_suite(
            db,
            ctx=ctx,
            settings=settings,
            selected_categories=payload.categories,
        )
        completed_at = utcnow()

        passed = sum(1 for c in executed_checks if c.status == SecurityCheckStatus.PASS and c.executed)
        failed = sum(1 for c in executed_checks if c.status == SecurityCheckStatus.FAIL)
        warning = sum(1 for c in executed_checks if c.status == SecurityCheckStatus.WARNING)
        not_tested = sum(
            1 for c in executed_checks if c.status == SecurityCheckStatus.NOT_TESTED or not c.executed
        )

        highest_sev = SecuritySeverity.LOW.value
        for c in executed_checks:
            if c.status in {
                SecurityCheckStatus.FAIL,
                SecurityCheckStatus.WARNING,
            } and _SEVERITY_ORDER.get(c.severity.value, 0) > _SEVERITY_ORDER.get(highest_sev, 0):
                highest_sev = c.severity.value

        run_row = SecurityTestRun(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            suite_name=payload.suite_name.strip(),
            execution_mode="SIMULATION",
            triggered_by=ctx.user_id,
            status="COMPLETED",
            total_checks=len(executed_checks),
            passed_count=passed,
            failed_count=failed,
            warning_count=warning,
            not_tested_count=not_tested,
            overall_risk_level=highest_sev,
            summary_json={
                "scope": "INTERNAL_CONTROLLED_SIMULATION",
                "external_targets_contacted": False,
                "destructive_operations": False,
                "disclaimer": (
                    "Internal controlled security self-test against isolated local validators and "
                    "tenant-scoped checks. Does NOT replace external penetration testing."
                ),
            },
            started_at=started_at,
            completed_at=completed_at,
        )
        db.add(run_row)
        await db.flush()

        result_rows: list[SecurityTestResult] = []
        for chk in executed_checks:
            safe_evidence = redact_sensitive_data(dict(chk.evidence))
            if not isinstance(safe_evidence, dict):
                safe_evidence = {}
            # Never allow PASS when executed is False
            effective_status = (
                chk.status.value
                if chk.executed
                else SecurityCheckStatus.NOT_TESTED.value
            )
            res_row = SecurityTestResult(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                run_id=run_row.id,
                category=chk.category.value,
                check_key=chk.check_key,
                title=chk.title,
                status=effective_status,
                severity=chk.severity.value,
                executed=chk.executed,
                evidence_json=safe_evidence,
                remediation=chk.remediation,
                duration_ms=chk.duration_ms,
                executed_at=completed_at,
            )
            db.add(res_row)
            result_rows.append(res_row)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                action="security_testing.run.completed",
                resource_type="security_test_run",
                resource_id=run_row.id,
                outcome=AuditOutcome.SUCCESS if failed == 0 else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode="SIMULATION",
                metadata={
                    "suite_name": run_row.suite_name,
                    "passed": passed,
                    "failed": failed,
                    "warning": warning,
                    "not_tested": not_tested,
                    "overall_risk_level": highest_sev,
                },
            )
            await db.commit()

        return _run_to_resp(run_row, result_rows)

    @staticmethod
    async def list_runs(
        db: AsyncSession, *, ctx: AuthContext, limit: int = 30
    ) -> list[SecurityTestRunResponse]:
        rows = list(
            (
                await db.scalars(
                    select(SecurityTestRun)
                    .where(SecurityTestRun.organization_id == ctx.organization_id)
                    .order_by(SecurityTestRun.started_at.desc())
                    .limit(min(max(limit, 1), 100))
                )
            ).all()
        )
        return [_run_to_resp(r, []) for r in rows]

    @staticmethod
    async def get_run(
        db: AsyncSession, *, ctx: AuthContext, run_id: str
    ) -> SecurityTestRunResponse:
        row = await db.scalar(
            select(SecurityTestRun).where(
                SecurityTestRun.id == run_id,
                SecurityTestRun.organization_id == ctx.organization_id,
            )
        )
        if row is None:
            raise NotFoundError("Security test run not found.")
        results = list(
            (
                await db.scalars(
                    select(SecurityTestResult)
                    .where(
                        SecurityTestResult.organization_id == ctx.organization_id,
                        SecurityTestResult.run_id == row.id,
                    )
                    .order_by(SecurityTestResult.category.asc())
                )
            ).all()
        )
        return _run_to_resp(row, results)
