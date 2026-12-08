"""Centralized Retry Policy, Exponential Backoff+Jitter, Timeout & Circuit Breaker engine."""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    RateLimitError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.logging import redact_pii_text, redact_sensitive_data
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.notifications.models import NotificationChannel, NotificationSeverity
from app.modules.notifications.schemas import NotificationDispatchRequest
from app.modules.notifications.service import NotificationService
from app.modules.reliability.models import (
    CircuitBreakerMode,
    CircuitBreakerState,
    DeadLetterJob,
    DLQJobStatus,
    ErrorCategory,
    ReliabilityErrorEvent,
)


class CircuitBreakerOpenError(AppError):
    """Raised immediately when a dependency's circuit breaker is OPEN."""

    def __init__(self, dependency_key: str, retry_after_seconds: int) -> None:
        super().__init__(
            503,
            "https://nexora.local/errors/circuit-breaker-open",
            "Dependency Circuit Breaker Open",
            f"Circuit breaker for '{dependency_key}' is OPEN. Retry after ~{retry_after_seconds}s.",
        )


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_backoff_ms: int = 50
    max_backoff_ms: int = 1000
    jitter_ratio: float = 0.2
    timeout_seconds: float = 15.0
    is_idempotent: bool = True
    failure_threshold: int = 3
    recovery_timeout_seconds: int = 30


@dataclass(frozen=True)
class ReliabilityExecutionResult:
    succeeded: bool
    value: Any
    attempts_made: int
    circuit_state: str
    error_category: str | None
    dlq_job_id: str | None
    backoff_ms_schedule: list[int]
    detail: str


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def classify_error(exc: BaseException) -> tuple[ErrorCategory, bool, str]:
    """Classify an exception into canonical ErrorCategory, retryability, and severity."""
    if isinstance(exc, CircuitBreakerOpenError):
        return ErrorCategory.CIRCUIT_OPEN, False, "HIGH"
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return ErrorCategory.TRANSIENT_TIMEOUT, True, "HIGH"
    if isinstance(exc, RateLimitError):
        return ErrorCategory.RATE_LIMITED, True, "MEDIUM"
    if isinstance(exc, (UnauthorizedError, ForbiddenError)):
        return ErrorCategory.AUTH_FORBIDDEN, False, "HIGH"
    if isinstance(exc, ValidationDomainError):
        return ErrorCategory.VALIDATION_ERROR, False, "LOW"
    if isinstance(exc, ConnectionError):
        return ErrorCategory.DEPENDENCY_UNAVAILABLE, True, "HIGH"
    msg = str(exc).lower()
    if any(k in msg for k in ("503", "unavailable", "transient", "temporary", "connection")):
        return ErrorCategory.DEPENDENCY_UNAVAILABLE, True, "HIGH"
    if "429" in msg or "rate limit" in msg:
        return ErrorCategory.RATE_LIMITED, True, "MEDIUM"
    return ErrorCategory.INTERNAL_ERROR, False, "HIGH"


def compute_backoff_ms(
    attempt_index: int,
    *,
    base_backoff_ms: int = 50,
    max_backoff_ms: int = 1000,
    jitter_ratio: float = 0.2,
) -> int:
    """Compute bounded exponential backoff with bounded jitter in milliseconds."""
    exp_delay = min(max_backoff_ms, base_backoff_ms * (2 ** max(0, attempt_index - 1)))
    if jitter_ratio <= 0:
        return int(exp_delay)
    max_jitter = max(1, int(exp_delay * min(jitter_ratio, 0.5)))
    jitter = secrets.randbelow(max_jitter + 1)
    return int(min(max_backoff_ms, exp_delay + jitter))


async def get_or_create_circuit_breaker(
    db: AsyncSession,
    *,
    organization_id: str,
    dependency_key: str,
    failure_threshold: int = 3,
    recovery_timeout_seconds: int = 30,
) -> CircuitBreakerState:
    cb = await db.scalar(
        select(CircuitBreakerState).where(
            CircuitBreakerState.organization_id == organization_id,
            CircuitBreakerState.dependency_key == dependency_key,
        )
    )
    if cb is not None:
        return cb
    cb = CircuitBreakerState(
        id=new_uuid(),
        organization_id=organization_id,
        dependency_key=dependency_key,
        state=CircuitBreakerMode.CLOSED.value,
        failure_count=0,
        success_count=0,
        failure_threshold=failure_threshold,
        recovery_timeout_seconds=recovery_timeout_seconds,
    )
    db.add(cb)
    await db.flush()
    return cb


async def execute_with_reliability[T](
    db: AsyncSession,
    *,
    ctx: AuthContext,
    settings: Settings,
    source_module: str,
    operation_name: str,
    dependency_key: str,
    policy: RetryPolicy,
    operation: Callable[[int], Awaitable[T]],
    payload_for_dlq: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    workspace_id: str | None = None,
    vault_cipher: AES256GCMEnvelopeCipher | None = None,
) -> ReliabilityExecutionResult:
    """Execute an async operation with circuit breaker, timeout, safe retry, and DLQ escalation."""
    cb = await get_or_create_circuit_breaker(
        db,
        organization_id=ctx.organization_id,
        dependency_key=dependency_key,
        failure_threshold=policy.failure_threshold,
        recovery_timeout_seconds=policy.recovery_timeout_seconds,
    )
    now = utcnow()

    # 1. Circuit breaker pre-flight check (CLOSED / OPEN / HALF_OPEN)
    if cb.state == CircuitBreakerMode.OPEN.value:
        opened = _ensure_utc(cb.opened_at) or now
        elapsed = (now - opened).total_seconds()
        if elapsed < cb.recovery_timeout_seconds:
            remaining = max(1, int(cb.recovery_timeout_seconds - elapsed))
            err_msg = f"Circuit breaker OPEN for '{dependency_key}' ({remaining}s remaining)."
            db.add(
                ReliabilityErrorEvent(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=workspace_id,
                    correlation_id=ctx.request_id,
                    source_module=source_module,
                    operation_name=operation_name,
                    dependency_key=dependency_key,
                    error_category=ErrorCategory.CIRCUIT_OPEN.value,
                    severity="HIGH",
                    retryable=False,
                    attempt_number=0,
                    max_attempts=policy.max_attempts,
                    duration_ms=0,
                    message_redacted=err_msg,
                    metadata_json={"state": cb.state, "remaining_seconds": remaining},
                )
            )
            await db.commit()
            return ReliabilityExecutionResult(
                succeeded=False,
                value=None,
                attempts_made=0,
                circuit_state=cb.state,
                error_category=ErrorCategory.CIRCUIT_OPEN.value,
                dlq_job_id=None,
                backoff_ms_schedule=[],
                detail=err_msg,
            )
        cb.state = CircuitBreakerMode.HALF_OPEN.value
        cb.updated_at = now
        await db.flush()

    # Never blindly retry non-idempotent operations!
    effective_max_attempts = policy.max_attempts if policy.is_idempotent else 1
    backoff_schedule: list[int] = []
    attempts_made = 0
    last_category: ErrorCategory = ErrorCategory.INTERNAL_ERROR
    last_err_text = ""

    for attempt in range(1, effective_max_attempts + 1):
        attempts_made = attempt
        started = time.perf_counter()
        try:
            result = await asyncio.wait_for(operation(attempt), timeout=policy.timeout_seconds)
            cb.state = CircuitBreakerMode.CLOSED.value
            cb.failure_count = 0
            cb.success_count += 1
            cb.last_success_at = utcnow()
            cb.opened_at = None
            cb.last_error = None
            cb.updated_at = utcnow()
            await db.commit()
            return ReliabilityExecutionResult(
                succeeded=True,
                value=result,
                attempts_made=attempts_made,
                circuit_state=cb.state,
                error_category=None,
                dlq_job_id=None,
                backoff_ms_schedule=backoff_schedule,
                detail=f"Completed cleanly in {attempts_made} attempt(s).",
            )
        except BaseException as exc:
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            dur_ms = int((time.perf_counter() - started) * 1000)
            category, is_retryable, severity = classify_error(exc)
            if not policy.is_idempotent and is_retryable:
                category = ErrorCategory.NON_IDEMPOTENT_ABORT
                is_retryable = False
            last_category = category
            safe_msg, _ = redact_pii_text(str(getattr(exc, "detail", exc))[:400] or type(exc).__name__)
            last_err_text = safe_msg

            db.add(
                ReliabilityErrorEvent(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=workspace_id,
                    correlation_id=ctx.request_id,
                    source_module=source_module,
                    operation_name=operation_name,
                    dependency_key=dependency_key,
                    error_category=category.value,
                    severity=severity,
                    retryable=is_retryable,
                    attempt_number=attempt,
                    max_attempts=effective_max_attempts,
                    duration_ms=dur_ms,
                    message_redacted=safe_msg,
                    metadata_json={"is_idempotent": policy.is_idempotent},
                )
            )

            cb.failure_count += 1
            cb.last_failure_at = utcnow()
            cb.last_error = safe_msg
            if (
                cb.state == CircuitBreakerMode.HALF_OPEN.value
                or cb.failure_count >= cb.failure_threshold
            ):
                cb.state = CircuitBreakerMode.OPEN.value
                cb.opened_at = utcnow()
            cb.updated_at = utcnow()
            await db.flush()

            if not is_retryable or attempt >= effective_max_attempts:
                break

            delay_ms = compute_backoff_ms(
                attempt,
                base_backoff_ms=policy.base_backoff_ms,
                max_backoff_ms=policy.max_backoff_ms,
                jitter_ratio=policy.jitter_ratio,
            )
            backoff_schedule.append(delay_ms)
            await asyncio.sleep(min(delay_ms / 1000.0, 0.25))

    # Retry exhausted or non-retryable failure -> Enqueue DLQ + Escalate via Notification Center + Audit
    dlq_payload = redact_sensitive_data(dict(payload_for_dlq or {}))
    if not isinstance(dlq_payload, dict):
        dlq_payload = {}
    canonical_bytes = json.dumps(dlq_payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    payload_sha = hashlib.sha256(canonical_bytes).hexdigest()
    idemp_key = (
        idempotency_key.strip()
        if idempotency_key and idempotency_key.strip()
        else f"dlq:{source_module}:{operation_name}:{ctx.request_id}"
    )

    existing_dlq = await db.scalar(
        select(DeadLetterJob).where(
            DeadLetterJob.organization_id == ctx.organization_id,
            DeadLetterJob.idempotency_key == idemp_key,
        )
    )
    if existing_dlq is None:
        dlq_job = DeadLetterJob(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            correlation_id=ctx.request_id,
            source_module=source_module,
            operation_name=operation_name,
            dependency_key=dependency_key,
            idempotency_key=idemp_key,
            is_idempotent=policy.is_idempotent,
            payload_sha256=payload_sha,
            payload_redacted_json=dlq_payload,
            error_category=last_category.value,
            last_error=last_err_text,
            status=DLQJobStatus.OPEN.value,
            retry_count=0,
            max_retries=3,
            escalated=True,
        )
        db.add(dlq_job)
        await db.flush()
    else:
        dlq_job = existing_dlq
        dlq_job.last_error = last_err_text
        dlq_job.updated_at = utcnow()

    await NotificationService.emit_notification(
        db,
        ctx=ctx,
        payload=NotificationDispatchRequest(
            workspace_id=workspace_id,
            category="RELIABILITY_DLQ_ESCALATION",
            severity=NotificationSeverity.CRITICAL,
            title=f"Dead-Letter Job queued: {dependency_key} / {operation_name}",
            body=f"Category={last_category.value}, attempts={attempts_made}, circuit={cb.state}: {last_err_text[:200]}",
            channels=[NotificationChannel.IN_APP],
            source_module="reliability",
            source_entity_type="dead_letter_job",
            source_entity_id=dlq_job.id,
        ),
        settings=settings,
        vault_cipher=vault_cipher,
        commit=False,
    )

    async with AuditService.org_chain_guard(ctx.organization_id):
        await AuditService.append_event(
            db,
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            actor_user_id=ctx.user_id,
            action="reliability.dlq.enqueued",
            resource_type="dead_letter_job",
            resource_id=dlq_job.id,
            outcome=AuditOutcome.FAILURE,
            request_id=ctx.request_id,
            execution_mode=settings.default_execution_mode,
            metadata={
                "dependency_key": dependency_key,
                "error_category": last_category.value,
                "attempts_made": attempts_made,
                "circuit_state": cb.state,
                "is_idempotent": policy.is_idempotent,
            },
        )
        await db.commit()

    return ReliabilityExecutionResult(
        succeeded=False,
        value=None,
        attempts_made=attempts_made,
        circuit_state=cb.state,
        error_category=last_category.value,
        dlq_job_id=dlq_job.id,
        backoff_ms_schedule=backoff_schedule,
        detail=last_err_text,
    )
