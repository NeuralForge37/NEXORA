"""Provider-independent WhatsApp adapter & Meta WhatsApp Cloud API implementation.

Verified against official Meta WhatsApp Cloud API documentation:
- Webhook verification GET: `hub.mode=subscribe`, `hub.verify_token`, echoes `hub.challenge`
- Webhook signature POST: `X-Hub-Signature-256: sha256=<HMAC_SHA256(app_secret, raw_body)>`
- Send message POST: `https://graph.facebook.com/{api_version}/{phone_number_id}/messages`
  with `Authorization: Bearer <access_token>` and `messaging_product: "whatsapp"`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.database import new_uuid
from app.core.exceptions import AppError, ForbiddenError
from app.modules.integrations.http_client import execute_safe_http_request
from app.modules.mcp_gateway.security import DNSResolver


def compute_meta_hub_signature_256(app_secret: str, raw_body: bytes) -> str:
    """Compute official Meta `X-Hub-Signature-256` header (`sha256=<hex>`)."""
    digest = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_meta_hub_signature_256(app_secret: str, raw_body: bytes, signature_header: str) -> bool:
    """Constant-time verification of Meta `X-Hub-Signature-256`."""
    cleaned = (signature_header or "").strip()
    if not cleaned.startswith("sha256=") or len(cleaned) <= 7:
        return False
    expected = compute_meta_hub_signature_256(app_secret, raw_body)
    return hmac.compare_digest(expected, cleaned)


@dataclass(frozen=True)
class WhatsAppDispatchResult:
    success: bool
    execution_mode: str
    external_message_id: str | None = None
    provider_status: str = "SENT"
    error_message: str | None = None
    raw_summary: dict[str, Any] | None = None


class WhatsAppProviderAdapter(Protocol):
    """Replaceable WhatsApp messaging provider interface."""

    async def send_payload(
        self,
        *,
        phone_number_id: str,
        api_version: str,
        environment_mode: str,
        access_token: str | None,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> WhatsAppDispatchResult: ...


class MetaWhatsAppCloudAdapter:
    """Meta WhatsApp Cloud API adapter with deterministic SIMULATION & gated SANDBOX/LIVE."""

    async def send_payload(
        self,
        *,
        phone_number_id: str,
        api_version: str,
        environment_mode: str,
        access_token: str | None,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> WhatsAppDispatchResult:
        if environment_mode == "SIMULATION":
            body_preview = ""
            if payload.get("type") == "text":
                body_preview = str((payload.get("text") or {}).get("body") or "")
            if "[SIM_FAIL]" in body_preview:
                return WhatsAppDispatchResult(
                    success=False,
                    execution_mode="SIMULATION",
                    provider_status="FAILED",
                    error_message="Simulated transient Meta Cloud API delivery error.",
                    raw_summary={"simulated": True, "failed_on_marker": True},
                )
            sim_wamid = f"wamid.SIM.{new_uuid().replace('-', '')[:20]}"
            return WhatsAppDispatchResult(
                success=True,
                execution_mode="SIMULATION",
                external_message_id=sim_wamid,
                provider_status="SENT",
                raw_summary={
                    "messaging_product": "whatsapp",
                    "simulated": True,
                    "messages": [{"id": sim_wamid}],
                },
            )

        # SANDBOX / LIVE strict opt-in gate (fail-closed)
        if not settings.whatsapp_external_enabled:
            raise ForbiddenError(
                "External Meta WhatsApp Cloud API calls are disabled by default "
                "(WHATSAPP_EXTERNAL_ENABLED=false). Use SIMULATION mode or explicitly enable external calls."
            )
        if not access_token:
            return WhatsAppDispatchResult(
                success=False,
                execution_mode=environment_mode,
                provider_status="FAILED",
                error_message="Missing Vault access token for Meta WhatsApp Cloud API.",
            )

        url = f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"
        raw_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        try:
            resp = await execute_safe_http_request(
                url=url,
                method="POST",
                environment_mode=environment_mode,
                settings=settings,
                trusted_local_infra=False,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                raw_body=raw_bytes,
                timeout_seconds=15,
                max_response_bytes=settings.connector_max_response_bytes,
                dns_resolver=dns_resolver,
                transport_override=transport_override,
            )
        except (AppError, httpx.HTTPError, TimeoutError) as exc:
            return WhatsAppDispatchResult(
                success=False,
                execution_mode=environment_mode,
                provider_status="FAILED",
                error_message=str(getattr(exc, "detail", exc))[:300],
            )

        if 200 <= resp.status_code < 300:
            parsed = resp.body_json if isinstance(resp.body_json, dict) else {}
            msgs = parsed.get("messages") if isinstance(parsed.get("messages"), list) else []
            ext_id = str(msgs[0].get("id")) if msgs and isinstance(msgs[0], dict) else None
            return WhatsAppDispatchResult(
                success=True,
                execution_mode=environment_mode,
                external_message_id=ext_id or f"wamid.EXT.{new_uuid()[:12]}",
                provider_status="SENT",
                raw_summary={"http_status": resp.status_code, "message_id": ext_id},
            )
        return WhatsAppDispatchResult(
            success=False,
            execution_mode=environment_mode,
            provider_status="FAILED",
            error_message=f"Meta Cloud API returned HTTP {resp.status_code}",
            raw_summary={"http_status": resp.status_code},
        )
