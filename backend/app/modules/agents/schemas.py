"""Pydantic schemas for Module 5 (AI Agent Engine & Multi-Agent Operations)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.modules.agents.models import AgentRoleType


class AgentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    workspace_id: str | None = Field(default=None, max_length=36)
    role_type: AgentRoleType = AgentRoleType.GENERAL
    description: str = Field(default="", max_length=1000)
    provider: Literal[
        "simulation", "gemini", "openai", "anthropic", "nvidia_nim", "openai_compatible"
    ] = "simulation"
    model_name: str = Field(default="nexora-sim-deterministic-v1", min_length=2, max_length=120)
    prompt_template_id: str | None = Field(default=None, max_length=36)
    system_instructions: str = Field(default="", max_length=4000)
    allowed_tools: list[str] = Field(default_factory=list)
    max_rounds: int = Field(default=3, ge=1, le=10)
    max_tool_calls: int = Field(default=5, ge=0, le=20)
    timeout_seconds: int = Field(default=20, ge=1, le=120)
    output_schema_name: Literal["generic_answer", "specialist_report"] | None = None


class AgentResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    role_type: str
    description: str
    provider: str
    model_name: str
    prompt_template_id: str | None
    system_instructions: str
    allowed_tools: list[str]
    max_rounds: int
    max_tool_calls: int
    timeout_seconds: int
    output_schema_name: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class AgentRunRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=6000)
    workspace_id: str | None = Field(default=None, max_length=36)
    session_id: str | None = Field(default=None, min_length=2, max_length=80)
    memory_window: int = Field(default=6, ge=0, le=20)


class AgentExecutionStepResponse(BaseModel):
    id: str
    step_index: int
    step_type: str
    tool_name: str | None
    status: str
    input_summary_json: dict[str, Any]
    output_summary_json: dict[str, Any]
    error_message: str | None
    created_at: datetime


class AgentExecutionResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    agent_id: str
    provider: str
    model_name: str
    execution_mode: str
    status: str
    input_text: str
    output_text: str
    structured_output_json: dict[str, Any] | None
    error_message: str | None
    rounds_used: int
    tool_calls_used: int
    input_tokens: int | None
    output_tokens: int | None
    duration_ms: int
    created_at: datetime
    completed_at: datetime | None
    steps: list[AgentExecutionStepResponse] = Field(default_factory=list)


class MultiAgentRunRequest(BaseModel):
    coordinator_agent_id: str = Field(min_length=1, max_length=36)
    specialist_agent_ids: list[str] = Field(min_length=1, max_length=3)
    task_input: str = Field(min_length=3, max_length=4000)
    workspace_id: str | None = Field(default=None, max_length=36)
    max_delegations: int = Field(default=2, ge=1, le=3)


class MultiAgentRunResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    coordinator_agent_id: str
    specialist_agent_ids: list[str]
    task_input: str
    status: str
    delegations_used: int
    max_delegations: int
    execution_mode: str
    final_result_json: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None
