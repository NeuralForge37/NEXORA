"""Pluggable omnichannel notification adapters (Email simulation + honest contracts)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.database import new_uuid


@dataclass(frozen=True)
class EmailDispatchResult:
    delivered: bool
    execution_mode: str
    provider_message_id: str | None = None
    error_message: str | None = None


class EmailNotificationAdapter(Protocol):
    """Replaceable Email notification delivery adapter contract."""

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body: str,
        execution_mode: str,
    ) -> EmailDispatchResult: ...


class SimulationEmailAdapter:
    """Deterministic local Email adapter; never sends live SMTP/API emails."""

    async def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body: str,
        execution_mode: str,
    ) -> EmailDispatchResult:
        if execution_mode != "SIMULATION":
            return EmailDispatchResult(
                delivered=False,
                execution_mode=execution_mode,
                error_message=(
                    "Live/Sandbox SMTP or Email provider is not configured. "
                    "Only SIMULATION email delivery is available locally."
                ),
            )
        if not to_email or "@" not in to_email:
            return EmailDispatchResult(
                delivered=False,
                execution_mode="SIMULATION",
                error_message="Valid recipient email address is required.",
            )
        if "fail@" in to_email.lower():
            return EmailDispatchResult(
                delivered=False,
                execution_mode="SIMULATION",
                error_message="Simulated transient email provider failure for retry testing.",
            )
        return EmailDispatchResult(
            delivered=True,
            execution_mode="SIMULATION",
            provider_message_id=f"sim-email-{new_uuid()[:12]}",
        )
