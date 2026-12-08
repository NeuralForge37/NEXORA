"""Service layer for Module 17 (Reliability Center, DLQ & Circuit Breakers)."""

from __future__ import annotations

import asyncio
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.reliability.engine import RetryPolicy, execute_with_reliability
from app.modules.reliability.models import (
    CircuitBreakerMode,
    CircuitBreakerState,
    DeadLetterJob,
    DLQJobStatus,
    ReliabilityErrorEvent,
)
from app.modules.reliability.schemas import (
    CircuitBreakerResponse,
    DeadLetterJobResponse,
    DLQDiscardRequest,
    DLQRetryRequest,
    ReliabilityErrorEventResponse,
    ReliabilitySimulatePolicyRequest,
    ReliabilitySimulatePolicyResponse,
)


def _err_to_resp(row: ReliabilityErrorEvent) -> ReliabilityErrorEventResponse:
    return ReliabilityErrorEventResponse(
        id=row.id,
        correlation_id=row.correlation_id,
        source_module=row.source_module,
        operation_name=row.operation_name,
        dependency_key=row.dependency_key,
        error_category=row.error_category,
        severity=row.severity,
        retryable=row.retryable,
        attempt_number=row.attempt_number,
        max_attempts=row.max_attempts,
        duration_ms=row.duration_ms,
        message_redacted=row.message_redacted,
        metadata_json=dict(row.metadata_json or {}),
        created_at=row.created_at,
    )


def _dlq_to_resp(row: DeadLetterJob) -> DeadLetterJobResponse:
    return DeadLetterJobResponse(
        id=row.id,
        correlation_id=row.correlation_id,
        source_module=row.source_module,
        operation_name=row.operation_name,
        dependency_key=row.dependency_key,
        idempotency_key=row.idempotency_key,
        is_idempotent=row.is_idempotent,
        payload_sha256=row.payload_sha256,
        payload_redacted_json=dict(row.payload_redacted_json or {}),
        error_category=row.error_category,
        last_error=row.last_error,
        status=row.status,
        retry_count=row.retry_count,
        max_retries=row.max_retries,
        escalated=row.escalated,
        last_retried_at=row.last_retried_at,
        resolved_at=row.resolved_at,
        resolved_by=row.resolved_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _cb_to_resp(row: CircuitBreakerState) -> CircuitBreakerResponse:
    return CircuitBreakerResponse(
        id=row.id,
        dependency_key=row.dependency_key,
        state=row.state,
        failure_count=row.failure_count,
        success_count=row.success_count,
        failure_threshold=row.failure_threshold,
        recovery_timeout_seconds=row.recovery_timeout_seconds,
        last_failure_at=row.last_failure_at,
        last_success_at=row.last_success_at,
        opened_at=row.opened_at,
        last_error=row.last_error,
        updated_at=row.updated_at,
    )


class ReliabilityService:
    """Tenant-isolated DLQ, Circuit Breaker, Error Event, and Policy Simulation service."""

    @staticmethod
    async def get_overview(db: AsyncSession, *, ctx: AuthContext) -> dict[str, Any]:
        dlq_counts = (
            await db.execute(
                select(DeadLetterJob.status, func.count(DeadLetterJob.id))
                .where(DeadLetterJob.organization_id == ctx.organization_id)
                .group_by(DeadLetterJob.status)
            )
        ).all()
        cb_counts = (
            await db.execute(
                select(CircuitBreakerState.state, func.count(CircuitBreakerState.id))
                .where(CircuitBreakerState.organization_id == ctx.organization_id)
                .group_by(CircuitBreakerState.state)
            )
        ).all()
        err_counts = (
            await db.execute(
                select(ReliabilityErrorEvent.error_category, func.count(ReliabilityErrorEvent.id))
                .where(ReliabilityErrorEvent.organization_id == ctx.organization_id)
                .group_by(ReliabilityErrorEvent.error_category)
            )
        ).all()
        return {
            "dlq_by_status": {str(k): int(v) for k, v in dlq_counts},
            "circuit_breakers_by_state": {str(k): int(v) for k, v in cb_counts},
            "errors_by_category": {str(k): int(v) for k, v in err_counts},
        }

    @staticmethod
    async def list_errors(
        db: AsyncSession, *, ctx: AuthContext, dependency_key: str | None = None, limit: int = 50
    ) -> list[ReliabilityErrorEventResponse]:
        stmt = (
            select(ReliabilityErrorEvent)
            .where(ReliabilityErrorEvent.organization_id == ctx.organization_id)
            .order_by(ReliabilityErrorEvent.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        if dependency_key:
            stmt = stmt.where(ReliabilityErrorEvent.dependency_key == dependency_key.strip())
        rows = list((await db.scalars(stmt)).all())
        return [_err_to_resp(r) for r in rows]

    @staticmethod
    async def list_circuit_breakers(
        db: AsyncSession, *, ctx: AuthContext
    ) -> list[CircuitBreakerResponse]:
        rows = list(
            (
                await db.scalars(
                    select(CircuitBreakerState)
                    .where(CircuitBreakerState.organization_id == ctx.organization_id)
                    .order_by(CircuitBreakerState.updated_at.desc())
                )
            ).all()
        )
        return [_cb_to_resp(r) for r in rows]

    @staticmethod
    async def reset_circuit_breaker(
        db: AsyncSession, *, ctx: AuthContext, dependency_key: str, settings: Settings
    ) -> CircuitBreakerResponse:
        cb = await db.scalar(
            select(CircuitBreakerState).where(
                CircuitBreakerState.organization_id == ctx.organization_id,
                CircuitBreakerState.dependency_key == dependency_key,
            )
        )
        if cb is None:
            raise NotFoundError("Circuit breaker not found for this dependency.")
        cb.state = CircuitBreakerMode.CLOSED.value
        cb.failure_count = 0
        cb.opened_at = None
        cb.last_error = None
        cb.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="reliability.circuit_breaker.reset",
                resource_type="circuit_breaker",
                resource_id=cb.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"dependency_key": dependency_key},
            )
            await db.commit()
        return _cb_to_resp(cb)

    @staticmethod
    async def list_dlq(
        db: AsyncSession, *, ctx: AuthContext, status_filter: str | None = None, limit: int = 50
    ) -> list[DeadLetterJobResponse]:
        stmt = (
            select(DeadLetterJob)
            .where(DeadLetterJob.organization_id == ctx.organization_id)
            .order_by(DeadLetterJob.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        if status_filter and status_filter.upper() != "ALL":
            stmt = stmt.where(DeadLetterJob.status == status_filter.strip().upper())
        rows = list((await db.scalars(stmt)).all())
        return [_dlq_to_resp(r) for r in rows]

    @staticmethod
    async def retry_dlq_job(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        job_id: str,
        payload: DLQRetryRequest,
        settings: Settings,
    ) -> DeadLetterJobResponse:
        job = await db.scalar(
            select(DeadLetterJob).where(
                DeadLetterJob.id == job_id,
                DeadLetterJob.organization_id == ctx.organization_id,
            )
        )
        if job is None:
            raise NotFoundError("Dead-letter job not found.")
        if job.status in {DLQJobStatus.RESOLVED.value, DLQJobStatus.DISCARDED.value}:
            raise ConflictError(f"Dead-letter job is already '{job.status}' (replay blocked).")
        if not job.is_idempotent:
            raise ValidationDomainError(
                "Cannot automatically retry a non-idempotent dead-letter job; "
                "manual reconciliation and discard are required."
            )
        if job.retry_count >= job.max_retries:
            job.status = DLQJobStatus.EXHAUSTED.value
            job.updated_at = utcnow()
            await db.commit()
            raise ConflictError(f"Maximum DLQ retry limit ({job.max_retries}) exhausted.")

        now = utcnow()
        job.retry_count += 1
        job.last_retried_at = now
        if payload.simulate_recovery:
            job.status = DLQJobStatus.RESOLVED.value
            job.resolved_at = now
            job.resolved_by = ctx.user_id
        else:
            job.status = (
                DLQJobStatus.EXHAUSTED.value
                if job.retry_count >= job.max_retries
                else DLQJobStatus.OPEN.value
            )
            job.last_error = f"Manual retry #{job.retry_count} failed: {payload.note}"
        job.updated_at = now

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=job.workspace_id,
                actor_user_id=ctx.user_id,
                action="reliability.dlq.retried",
                resource_type="dead_letter_job",
                resource_id=job.id,
                outcome=(
                    AuditOutcome.SUCCESS
                    if job.status == DLQJobStatus.RESOLVED.value
                    else AuditOutcome.FAILURE
                ),
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "dependency_key": job.dependency_key,
                    "retry_count": job.retry_count,
                    "status": job.status,
                },
            )
            await db.commit()
        return _dlq_to_resp(job)

    @staticmethod
    async def discard_dlq_job(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        job_id: str,
        payload: DLQDiscardRequest,
        settings: Settings,
    ) -> DeadLetterJobResponse:
        job = await db.scalar(
            select(DeadLetterJob).where(
                DeadLetterJob.id == job_id,
                DeadLetterJob.organization_id == ctx.organization_id,
            )
        )
        if job is None:
            raise NotFoundError("Dead-letter job not found.")
        if job.status in {DLQJobStatus.RESOLVED.value, DLQJobStatus.DISCARDED.value}:
            raise ConflictError(f"Dead-letter job is already '{job.status}'.")
        now = utcnow()
        job.status = DLQJobStatus.DISCARDED.value
        job.last_error = f"Discarded: {payload.reason.strip()}"
        job.resolved_at = now
        job.resolved_by = ctx.user_id
        job.updated_at = now
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=job.workspace_id,
                actor_user_id=ctx.user_id,
                action="reliability.dlq.discarded",
                resource_type="dead_letter_job",
                resource_id=job.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"reason": payload.reason.strip()},
            )
            await db.commit()
        return _dlq_to_resp(job)

    @staticmethod
    async def simulate_policy(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ReliabilitySimulatePolicyRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> ReliabilitySimulatePolicyResponse:
        """Exercise RetryPolicy, Timeout, CircuitBreaker, and DLQ safely in SIMULATION mode."""
        is_idemp = False if payload.scenario == "NON_IDEMPOTENT_FAIL" else payload.is_idempotent
        policy = RetryPolicy(
            max_attempts=payload.max_attempts,
            base_backoff_ms=10,
            max_backoff_ms=60,
            jitter_ratio=0.1,
            timeout_seconds=payload.timeout_seconds,
            is_idempotent=is_idemp,
            failure_threshold=payload.failure_threshold,
            recovery_timeout_seconds=payload.recovery_timeout_seconds,
        )

        async def _sim_op(attempt: int) -> dict[str, Any]:
            if payload.scenario == "TRANSIENT_RECOVER":
                if attempt < 2:
                    raise ConnectionError("Simulated 503 transient dependency unavailable")
                return {"recovered_on_attempt": attempt}
            if payload.scenario == "TIMEOUT":
                await asyncio.sleep(payload.timeout_seconds + 0.08)
                return {"never": True}
            if payload.scenario == "NON_IDEMPOTENT_FAIL":
                raise ConnectionError("Simulated transient failure on non-idempotent payment call")
            raise ConnectionError("Simulated persistent 503 dependency outage")

        res = await execute_with_reliability(
            db,
            ctx=ctx,
            settings=settings,
            source_module="reliability_simulator",
            operation_name=payload.operation_name,
            dependency_key=payload.dependency_key,
            policy=policy,
            operation=_sim_op,
            payload_for_dlq={"scenario": payload.scenario, "dependency": payload.dependency_key},
            idempotency_key=payload.idempotency_key,
            workspace_id=payload.workspace_id,
            vault_cipher=vault_cipher,
        )
        return ReliabilitySimulatePolicyResponse(
            succeeded=res.succeeded,
            attempts_made=res.attempts_made,
            circuit_state=res.circuit_state,
            error_category=res.error_category,
            dlq_job_id=res.dlq_job_id,
            backoff_ms_schedule=res.backoff_ms_schedule,
            correlation_id=ctx.request_id,
            detail=res.detail,
        )
