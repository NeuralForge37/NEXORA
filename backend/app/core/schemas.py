"""Shared response envelope schemas conforming to API_CONTRACTS.md."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class ResponseMeta(BaseModel):
    request_id: str
    execution_mode: str
    timestamp: str
    pagination: PaginationMeta | None = None


class Envelope[T](BaseModel):
    data: T
    meta: ResponseMeta


def build_envelope(
    data: Any,
    *,
    request_id: str,
    execution_mode: str,
    pagination: PaginationMeta | None = None,
) -> dict[str, Any]:
    """Wrap response payloads in the standard NEXORA response envelope."""
    meta: dict[str, Any] = {
        "request_id": request_id,
        "execution_mode": execution_mode,
        "timestamp": datetime.now(UTC).isoformat(),
    }
    if pagination is not None:
        meta["pagination"] = pagination.model_dump()
    return {"data": data, "meta": meta}
