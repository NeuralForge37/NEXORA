"""SQLAlchemy 2.x models for Module 17 (Reliability & Error Handling)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class ErrorCategory(StrEnum):
    TRANSIENT_TIMEOUT = "TRANSIENT_TIMEOUT"
    RATE_LIMITED = "RATE_LIMITED"
    DEPENDENCY_UNAVAILABLE = "DEPENDENCY_UNAVAILABLE"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTH_FORBIDDEN = "AUTH_FORBIDDEN"
    NON_IDEMPOTENT_ABORT = "NON_IDEMPOTENT_ABORT"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class DLQJobStatus(StrEnum):
    OPEN = "OPEN"
    RETRYING = "RETRYING"
    RESOLVED = "RESOLVED"
    DISCARDED = "DISCARDED"
    EXHAUSTED = "EXHAUSTED"


class CircuitBreakerMode(StrEnum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class ReliabilityErrorEvent(Base, UUIDPrimaryKeyMixin):
    """Classified, correlation-linked, redacted failure telemetry record."""

    __tablename__ = "reliability_error_events"
    __table_args__ = (
        Index("ix_reliability_errors_org_created", "organization_id", "created_at"),
        Index("ix_reliability_errors_org_dep", "organization_id", "dependency_key"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_module: Mapped[str] = mapped_column(String(48), nullable=False)
    operation_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dependency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    error_category: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    retryable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    message_redacted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class DeadLetterJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant-scoped Dead-Letter Queue job with idempotency & replay defense."""

    __tablename__ = "dead_letter_jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_dlq_org_idemp"),
        Index("ix_dlq_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_module: Mapped[str] = mapped_column(String(48), nullable=False)
    operation_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dependency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    is_idempotent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_redacted_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_category: Mapped[str] = mapped_column(String(40), nullable=False)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=DLQJobStatus.OPEN.value)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_retried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class CircuitBreakerState(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-organization, per-dependency circuit breaker state machine (CLOSED/OPEN/HALF_OPEN)."""

    __tablename__ = "circuit_breaker_states"
    __table_args__ = (UniqueConstraint("organization_id", "dependency_key", name="uq_cb_org_dep"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    dependency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(
        String(16), nullable=False, default=CircuitBreakerMode.CLOSED.value
    )
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_threshold: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    recovery_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
