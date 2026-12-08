"""Pydantic schemas for Module 22 (Security Testing Center)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.modules.security_testing.models import SecurityTestCategory


class SecurityTestRunRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    suite_name: str = Field(default="NEXORA Internal Security Suite", min_length=3, max_length=140)
    categories: list[SecurityTestCategory] | None = None


class SecurityTestResultResponse(BaseModel):
    id: str
    category: str
    check_key: str
    title: str
    status: str
    severity: str
    executed: bool
    evidence_json: dict[str, Any]
    remediation: str
    duration_ms: int
    executed_at: datetime


class SecurityTestRunResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    suite_name: str
    execution_mode: str
    triggered_by: str | None
    status: str
    total_checks: int
    passed_count: int
    failed_count: int
    warning_count: int
    not_tested_count: int
    overall_risk_level: str
    summary_json: dict[str, Any]
    started_at: datetime
    completed_at: datetime
    results: list[SecurityTestResultResponse] = Field(default_factory=list)
