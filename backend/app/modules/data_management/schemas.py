"""Pydantic schemas for Module 19 (Data Management)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ImportRowError(BaseModel):
    row_number: int
    field: str
    message: str


class ImportPreviewResponse(BaseModel):
    entity_type: str
    filename: str
    detected_headers: list[str]
    applied_mapping: dict[str, str]
    total_rows: int
    valid_rows: int
    duplicate_rows: int
    error_rows: int
    sample_rows: list[dict[str, Any]]
    errors: list[ImportRowError]


class ImportJobResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    entity_type: str
    filename: str
    duplicate_strategy: str
    status: str
    total_rows: int
    valid_rows: int
    imported_rows: int
    skipped_rows: int
    error_rows: int
    errors_json: list[dict[str, Any]]
    created_by: str | None
    created_at: datetime
    completed_at: datetime | None


class ExportJobResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    entity_type: str
    row_count: int
    status: str
    created_by: str | None
    created_at: datetime
