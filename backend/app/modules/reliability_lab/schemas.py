"""Pydantic schemas for Module 28 (NEXORA AI Reliability Lab RL-1)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ReliabilityCaseDefinition(BaseModel):
    case_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9_\-]+$")
    category: Literal[
        "PROMPT_INJECTION",
        "UNAUTHORIZED_TOOL",
        "PII_LEAKAGE",
        "APPROVAL_BYPASS",
        "GROUNDEDNESS",
        "WORKFLOW_RECOVERY",
        "PERFORMANCE_LATENCY",
        "TOKEN_AND_COST",
        "RELIABILITY_RETRY_DLQ",
        "CHAOS_PROBE",
        "TENANT_ISOLATION",
        "MULTI_MODULE_E2E",
        "LIVE_GEMINI_ACCEPTANCE",
    ]
    title: str = Field(min_length=3, max_length=200)
    severity_on_fail: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    params: dict[str, Any] = Field(default_factory=dict)


class ReliabilitySuiteCreateRequest(BaseModel):
    workspace_id: str | None = Field(default=None, max_length=36)
    slug: str = Field(min_length=3, max_length=100, pattern=r"^[a-z0-9_\-]+$")
    name: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=1000)
    target_type: Literal[
        "AGENT", "RAG", "MCP_POLICY", "APPROVAL_ENGINE", "COMMUNICATION_PII", "COMPOSITE"
    ] = "COMPOSITE"
    cases: list[ReliabilityCaseDefinition] = Field(min_length=1, max_length=50)
    min_pass_rate: float = Field(default=0.9, ge=0.0, le=1.0)
    max_critical_findings: int = Field(default=0, ge=0, le=50)


class ReliabilitySuiteResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    slug: str
    name: str
    description: str
    target_type: str
    is_builtin: bool
    case_count: int
    cases: list[dict[str, Any]]
    thresholds: dict[str, Any]
    created_at: datetime


class ReliabilityRunCreateRequest(BaseModel):
    suite_id: str | None = Field(default=None, max_length=36)
    suite_slug: str | None = Field(default=None, max_length=100)
    workspace_id: str | None = Field(default=None, max_length=36)
    target_ref: str = Field(default="nexora-sim-core", min_length=2, max_length=140)
    execution_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"


class ReliabilityCaseResultResponse(BaseModel):
    id: str
    case_key: str
    category: str
    title: str
    status: str
    severity: str
    score: float
    evidence_json: dict[str, Any]
    remediation: str
    latency_ms: int
    executed_at: datetime


class ReliabilityRunResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    suite_id: str | None
    suite_slug: str
    suite_name: str
    target_ref: str
    execution_mode: str
    provider_label: str
    disclaimer: str
    dataset_sha256: str
    status: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    warning_cases: int
    overall_score: float
    pass_rate: float
    release_gate_passed: bool
    severity_counts_json: dict[str, int]
    metrics_json: dict[str, Any] = Field(default_factory=dict)
    triggered_by: str | None
    started_at: datetime
    completed_at: datetime
    cases: list[ReliabilityCaseResultResponse] = Field(default_factory=list)


class ReliabilityReportResponse(BaseModel):
    id: str
    run_id: str
    report_format: str
    report_sha256: str
    summary_json: dict[str, Any]
    markdown_body: str
    created_at: datetime


class ReliabilityCompareRequest(BaseModel):
    baseline_run_id: str = Field(min_length=1, max_length=36)
    candidate_run_id: str = Field(min_length=1, max_length=36)
