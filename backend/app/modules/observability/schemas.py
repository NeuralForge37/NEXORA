"""Pydantic schemas for Module 21 (Monitoring & Observability)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ModelPricingCreateRequest(BaseModel):
    provider_key: str = Field(min_length=2, max_length=48)
    model_name: str = Field(min_length=2, max_length=120)
    pricing_version: str = Field(default="v1", min_length=1, max_length=40)
    input_cost_per_1k_usd: Decimal = Field(ge=Decimal(0), le=Decimal(1000))
    output_cost_per_1k_usd: Decimal = Field(ge=Decimal(0), le=Decimal(1000))
    currency: str = Field(default="USD", min_length=3, max_length=8)
    source_note: str = Field(default="", max_length=255)


class ModelPricingResponse(BaseModel):
    id: str
    provider_key: str
    model_name: str
    pricing_version: str
    input_cost_per_1k_usd: float
    output_cost_per_1k_usd: float
    currency: str
    source_note: str
    is_active: bool
    updated_at: datetime
