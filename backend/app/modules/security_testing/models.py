"""SQLAlchemy 2.x models for Module 22 (Security Testing Center)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, utcnow


class SecurityCheckStatus(StrEnum):
    PASS = "PASS"  # nosec B105
    FAIL = "FAIL"
    WARNING = "WARNING"
    NOT_TESTED = "NOT_TESTED"


class SecuritySeverity(StrEnum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SecurityTestCategory(StrEnum):
    RBAC_MATRIX = "rbac_permission_matrix"
    CROSS_TENANT_IDOR = "cross_tenant_idor_isolation"
    SSRF_VALIDATION = "ssrf_validation"
    PROMPT_INJECTION = "prompt_injection_resistance"
    UNAUTHORIZED_TOOL = "unauthorized_tool_execution"
    FILE_UPLOAD = "file_upload_validation"
    WEBHOOK_HMAC_REPLAY = "webhook_hmac_replay_protection"
    PII_SECRET_REDACTION = "pii_and_secret_redaction"  # nosec B105
    APPROVAL_BYPASS_REPLAY = "approval_bypass_and_replay"
    AUDIT_INTEGRITY = "audit_chain_integrity"


class SecurityTestRun(Base, UUIDPrimaryKeyMixin):
    """Persisted record of an internal controlled security test execution."""

    __tablename__ = "security_test_runs"
    __table_args__ = (
        Index("ix_security_test_runs_org_started", "organization_id", "started_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    suite_name: Mapped[str] = mapped_column(String(140), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="SIMULATION")
    triggered_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    total_checks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    not_tested_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="LOW")
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class SecurityTestResult(Base, UUIDPrimaryKeyMixin):
    """Per-category security check outcome with strict executed flag and redacted evidence."""

    __tablename__ = "security_test_results"
    __table_args__ = (Index("ix_security_test_results_org_run", "organization_id", "run_id"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("security_test_runs.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    check_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SecuritySeverity.INFO.value
    )
    executed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    remediation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
