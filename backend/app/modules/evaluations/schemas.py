"""Pydantic schemas for Module 8 (AI Evaluation & Testing)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class EvalDatasetCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    workspace_id: str | None = Field(default=None, max_length=36)


class EvalCaseCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    input_text: str = Field(min_length=2, max_length=4000)
    variables: dict[str, str] = Field(default_factory=dict)
    expected_keywords: list[str] = Field(default_factory=list, max_length=20)
    expected_tool_name: str | None = Field(default=None, max_length=80)
    require_structured_output: bool = False
    require_citations: bool = False
    is_injection_test: bool = False


class EvalCaseResponse(BaseModel):
    id: str
    dataset_id: str
    name: str
    input_text: str
    variables: dict[str, str]
    expected_keywords: list[str]
    expected_tool_name: str | None
    require_structured_output: bool
    require_citations: bool
    is_injection_test: bool
    created_at: datetime


class EvalDatasetResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    description: str
    case_count: int
    cases: list[EvalCaseResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class EvalRunCreateRequest(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=36)
    agent_id: str | None = Field(default=None, max_length=36)
    prompt_template_id: str | None = Field(default=None, max_length=36)
    prompt_version_number: int | None = Field(default=None, ge=1)
    provider: Literal["simulation", "gemini"] = "simulation"


class EvalCaseResultResponse(BaseModel):
    id: str
    case_id: str
    case_name: str
    passed: bool
    score: float
    checks: dict[str, bool]
    output_preview: str
    error_message: str | None


class EvalRunResponse(BaseModel):
    id: str
    organization_id: str
    dataset_id: str
    agent_id: str | None
    prompt_template_id: str | None
    prompt_version_number: int | None
    provider: str
    evaluation_category: str
    disclaimer: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    pass_rate: float
    summary_metrics: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None
    results: list[EvalCaseResultResponse] = Field(default_factory=list)


class EvalCaseDelta(BaseModel):
    case_id: str
    case_name: str
    baseline_passed: bool
    candidate_passed: bool
    status: Literal["REGRESSED", "IMPROVED", "UNCHANGED"]


class EvalCompareResponse(BaseModel):
    baseline_run_id: str
    candidate_run_id: str
    baseline_category: str
    candidate_category: str
    baseline_pass_rate: float
    candidate_pass_rate: float
    pass_rate_delta: float
    regressions_count: int
    improvements_count: int
    case_deltas: list[EvalCaseDelta]
