"""Versioned AI model pricing registry & honest cost estimation (never invents prices)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ModelPricingConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization-scoped configurable model pricing for transparent cost estimation."""

    __tablename__ = "reliability_lab_model_pricing"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "provider_key",
            "model_name",
            "pricing_version",
            name="uq_rl_pricing_org_model_ver",
        ),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    provider_key: Mapped[str] = mapped_column(String(48), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    pricing_version: Mapped[str] = mapped_column(String(40), nullable=False)
    input_cost_per_1k_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    output_cost_per_1k_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    source_note: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


def estimate_token_cost(
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    pricing: ModelPricingConfig | None,
) -> dict[str, Any]:
    """Estimate cost strictly from measured tokens + active pricing; returns UNKNOWN if missing."""
    if input_tokens is None or output_tokens is None:
        return {
            "status": "UNKNOWN",
            "provenance": "UNAVAILABLE",
            "estimated_cost_usd": None,
            "pricing_version": pricing.pricing_version if pricing else None,
            "reason": "Provider did not report input/output token counts.",
        }
    if pricing is None:
        return {
            "status": "UNKNOWN",
            "provenance": "UNAVAILABLE",
            "estimated_cost_usd": None,
            "pricing_version": None,
            "reason": "No active pricing configuration registered for this provider/model.",
        }

    in_cost = (Decimal(input_tokens) / Decimal(1000)) * Decimal(pricing.input_cost_per_1k_usd)
    out_cost = (Decimal(output_tokens) / Decimal(1000)) * Decimal(pricing.output_cost_per_1k_usd)
    total = (in_cost + out_cost).quantize(Decimal("0.000001"))
    return {
        "status": "ESTIMATED",
        "provenance": "ESTIMATED",
        "estimated_cost_usd": float(total),
        "currency": pricing.currency,
        "pricing_version": pricing.pricing_version,
        "input_cost_per_1k_usd": float(pricing.input_cost_per_1k_usd),
        "output_cost_per_1k_usd": float(pricing.output_cost_per_1k_usd),
        "formula": f"({input_tokens}/1000)*{pricing.input_cost_per_1k_usd} + ({output_tokens}/1000)*{pricing.output_cost_per_1k_usd}",
    }
