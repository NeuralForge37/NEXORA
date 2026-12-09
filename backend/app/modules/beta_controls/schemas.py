"""Pydantic schemas for Free Beta usage limits and user-visible quota summaries."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BetaLimitsConfigResponse(BaseModel):
    beta_signups_enabled: bool
    max_beta_users: int
    max_beta_organizations: int
    user_daily_agent_runs: int
    org_daily_agent_runs: int
    user_daily_workflow_runs: int
    org_daily_workflow_runs: int
    user_daily_ai_requests: int
    max_concurrent_executions: int
    max_execution_seconds: int
    max_upload_bytes: int
    max_workflow_steps: int
    updated_by: str | None = None
    updated_at: datetime


class BetaLimitsUpdateRequest(BaseModel):
    beta_signups_enabled: bool | None = None
    max_beta_users: int | None = Field(default=None, ge=1, le=100000)
    max_beta_organizations: int | None = Field(default=None, ge=1, le=100000)
    user_daily_agent_runs: int | None = Field(default=None, ge=1, le=10000)
    org_daily_agent_runs: int | None = Field(default=None, ge=1, le=50000)
    user_daily_workflow_runs: int | None = Field(default=None, ge=1, le=10000)
    org_daily_workflow_runs: int | None = Field(default=None, ge=1, le=50000)
    user_daily_ai_requests: int | None = Field(default=None, ge=1, le=50000)
    max_concurrent_executions: int | None = Field(default=None, ge=1, le=50)
    max_execution_seconds: int | None = Field(default=None, ge=5, le=300)
    max_upload_bytes: int | None = Field(default=None, ge=1024, le=10 * 1024 * 1024)
    max_workflow_steps: int | None = Field(default=None, ge=1, le=100)


class QuotaMetricStatus(BaseModel):
    metric_key: str
    user_used_today: int
    user_daily_limit: int | None
    org_used_today: int
    org_daily_limit: int | None
    exempt: bool


class UserUsageSummaryResponse(BaseModel):
    usage_date: str
    account_tier: str
    is_platform_owner: bool
    beta_quotas_enforced: bool
    active_concurrent_executions: int
    max_concurrent_executions: int | None
    physical_safety_limits: dict[str, int]
    metrics: list[QuotaMetricStatus]
    byok_notice: str
