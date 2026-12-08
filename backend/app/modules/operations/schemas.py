"""Pydantic schemas for Module 3 (Business Operations Management)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.operations.models import ProjectStatus, TaskPriority, TaskStatus


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    workspace_id: str | None = Field(default=None, max_length=36)
    description: str = Field(default="", max_length=1000)
    statuses_json: list[str] | None = None
    transitions_json: dict[str, list[str]] | None = None
    is_default: bool = False


class WorkflowResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    name: str
    description: str
    statuses_json: list[str]
    transitions_json: dict[str, list[str]]
    is_default: bool
    created_at: datetime


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    workspace_id: str | None = Field(default=None, max_length=36)
    workflow_id: str | None = Field(default=None, max_length=36)
    description: str = Field(default="", max_length=2000)
    owner_user_id: str | None = Field(default=None, max_length=36)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus | None = None
    owner_user_id: str | None = Field(default=None, max_length=36)


class ProjectResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    workflow_id: str | None
    name: str
    description: str
    status: str
    owner_user_id: str | None
    created_at: datetime
    updated_at: datetime


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    workspace_id: str | None = Field(default=None, max_length=36)
    project_id: str | None = Field(default=None, max_length=36)
    parent_task_id: str | None = Field(default=None, max_length=36)
    workflow_id: str | None = Field(default=None, max_length=36)
    related_entity_type: str | None = Field(default=None, max_length=32)
    related_entity_id: str | None = Field(default=None, max_length=36)
    description: str = Field(default="", max_length=4000)
    priority: TaskPriority = TaskPriority.MEDIUM
    assignee_user_id: str | None = Field(default=None, max_length=36)
    due_at: datetime | None = None


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    project_id: str | None = Field(default=None, max_length=36)


class TaskTransitionRequest(BaseModel):
    to_status: TaskStatus
    note: str = Field(default="", max_length=500)


class TaskAssignRequest(BaseModel):
    assignee_user_id: str | None = Field(default=None, max_length=36)


class TaskCommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class TaskCommentResponse(BaseModel):
    id: str
    task_id: str
    author_user_id: str | None
    body: str
    created_at: datetime


class TaskActivityResponse(BaseModel):
    id: str
    task_id: str
    actor_user_id: str | None
    action: str
    from_status: str | None
    to_status: str | None
    summary: str
    created_at: datetime


class TaskResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    project_id: str | None
    parent_task_id: str | None
    workflow_id: str | None
    related_entity_type: str | None
    related_entity_id: str | None
    title: str
    description: str
    status: str
    priority: str
    assignee_user_id: str | None
    reporter_user_id: str | None
    due_at: datetime | None
    completed_at: datetime | None
    is_overdue: bool
    allowed_next_statuses: list[str]
    created_at: datetime
    updated_at: datetime


class TaskDetailResponse(TaskResponse):
    subtasks: list[TaskResponse]
    comments: list[TaskCommentResponse]
    activities: list[TaskActivityResponse]
