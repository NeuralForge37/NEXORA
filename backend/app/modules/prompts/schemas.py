"""Pydantic schemas for Module 7 (Prompt Engineering Studio)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class VariableDefinition(BaseModel):
    required: bool = True
    default: str | None = Field(default=None, max_length=1000)
    max_length: int = Field(default=1000, ge=1, le=8000)
    description: str = Field(default="", max_length=300)


class PromptTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9][a-z0-9-_]{1,119}$")
    description: str = Field(default="", max_length=1000)
    category: str = Field(default="general", min_length=2, max_length=64)
    workspace_id: str | None = Field(default=None, max_length=36)
    tags: list[str] = Field(default_factory=list, max_length=15)
    initial_template_text: str = Field(min_length=5, max_length=16000)
    variables_schema: dict[str, VariableDefinition] = Field(default_factory=dict)
    changelog: str = Field(default="Initial version", max_length=400)


class PromptVersionCreateRequest(BaseModel):
    template_text: str = Field(min_length=5, max_length=16000)
    variables_schema: dict[str, VariableDefinition] = Field(default_factory=dict)
    changelog: str = Field(default="", max_length=400)


class PromptVersionUpdateRequest(BaseModel):
    template_text: str = Field(min_length=5, max_length=16000)
    variables_schema: dict[str, VariableDefinition] | None = None
    changelog: str | None = Field(default=None, max_length=400)


class PromptVersionResponse(BaseModel):
    id: str
    template_id: str
    version_number: int
    status: str
    template_text: str
    variables_schema: dict[str, Any]
    detected_variables: list[str]
    changelog: str
    published_at: datetime | None
    created_at: datetime


class PromptTemplateResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    slug: str
    description: str
    category: str
    tags: list[str]
    latest_version: int
    published_version: int | None
    created_at: datetime
    updated_at: datetime
    versions: list[PromptVersionResponse] = Field(default_factory=list)


class PromptRenderRequest(BaseModel):
    version_number: int | None = Field(default=None, ge=1)
    variables: dict[str, str] = Field(default_factory=dict)


class PromptRenderResponse(BaseModel):
    template_id: str
    version_number: int
    status: str
    rendered_text: str
    used_variables: dict[str, str]


class PromptDiffResponse(BaseModel):
    template_id: str
    from_version: int
    to_version: int
    unified_diff: list[str]
    added_variables: list[str]
    removed_variables: list[str]


class PromptTestRequest(BaseModel):
    version_number: int | None = Field(default=None, ge=1)
    variables: dict[str, str] = Field(default_factory=dict)
    provider: Literal["simulation", "gemini"] = "simulation"
    output_schema_name: Literal["generic_answer", "specialist_report"] | None = None


class PromptTestResponse(BaseModel):
    template_id: str
    version_number: int
    provider: str
    model_name: str
    execution_mode: str
    rendered_prompt: str
    output_text: str
    structured_output: dict[str, Any] | None
    input_tokens: int | None
    output_tokens: int | None
