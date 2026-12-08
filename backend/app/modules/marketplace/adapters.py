"""Provider-independent Automation Platform Adapters for n8n, Make, and Zapier.

HONESTY & LICENSING GUARANTEES:
- External calls are disabled by default (`external_automation_providers_enabled=False`).
- Simulated runs ALWAYS report `adapter_status="SIMULATION"` and NEVER claim real external delivery.
- n8n: Treated strictly as an external engine respecting its Sustainable Use License (SUL);
  NEXORA never embeds or redistributes the n8n editor.
- Make: Uses Make's `Authorization: Token <key>` / custom webhook semantics; unverified external
  accounts remain UNCONFIGURED/SIMULATION.
- Zapier: Explicitly distinguishes authorized Catch Hook webhook triggering from non-existent
  public arbitrary Zap listing/status APIs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.exceptions import AppError, ForbiddenError, ValidationDomainError
from app.modules.integrations.http_client import (
    execute_safe_http_request,
    validate_connector_url,
)
from app.modules.mcp_gateway.security import (
    DNSResolver,
    reject_plaintext_secrets_in_config,
)


@dataclass(frozen=True)
class ProviderCapabilityInfo:
    provider_key: str
    display_name: str
    supports_workflow_trigger: bool
    supports_webhook_trigger: bool
    supports_workflow_listing: bool
    supports_execution_status: bool
    license_and_plan_notes: list[str] = field(default_factory=list)
    known_limitations: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AdapterHealthResult:
    provider_key: str
    adapter_status: str  # SIMULATION | LOCAL | SANDBOX | LIVE | UNCONFIGURED | UNAVAILABLE
    healthy: bool
    detail: str
    capabilities: ProviderCapabilityInfo


@dataclass(frozen=True)
class AdapterTriggerResult:
    provider_key: str
    adapter_status: str
    executed_externally: bool
    external_execution_id: str | None
    status: str
    summary: dict[str, Any]
    limitations: list[str] = field(default_factory=list)


class AutomationPlatformAdapter(Protocol):
    """Common interface for external automation engine adapters."""

    provider_key: str

    def capabilities(self) -> ProviderCapabilityInfo: ...

    def validate_config(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        has_vault_secret: bool,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> dict[str, Any]: ...

    async def health_check(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterHealthResult: ...

    async def trigger(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        workflow_ref: str,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterTriggerResult: ...


def _guard_external_enabled(environment_mode: str, settings: Settings, provider_key: str) -> None:
    if environment_mode in {"SANDBOX", "LIVE"} and not settings.external_automation_providers_enabled:
        raise ForbiddenError(
            f"External automation calls for '{provider_key}' in '{environment_mode}' mode are disabled "
            "by default (EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false). Use SIMULATION or enable explicitly."
        )


class N8nAdapter:
    """External n8n workflow engine adapter (respects Sustainable Use License — external API/webhook only)."""

    provider_key = "n8n"

    def capabilities(self) -> ProviderCapabilityInfo:
        return ProviderCapabilityInfo(
            provider_key=self.provider_key,
            display_name="n8n External Automation Engine",
            supports_workflow_trigger=True,
            supports_webhook_trigger=True,
            supports_workflow_listing=True,
            supports_execution_status=True,
            license_and_plan_notes=[
                "n8n is licensed under the Sustainable Use License (SUL). NEXORA connects only via external API/webhooks and never embeds or resells the n8n editor.",
                "Self-hosted local n8n does not require paid n8n Cloud, and is NOT required to run NEXORA's local test suite.",
            ],
            known_limitations=[
                "Full n8n REST API coverage (/api/v1/workflows, /api/v1/executions) requires a verified n8n instance and X-N8N-API-KEY in Vault.",
                "SIMULATION mode verifies contract behavior offline and never reports real external n8n execution.",
            ],
        )

    def validate_config(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        has_vault_secret: bool,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> dict[str, Any]:
        reject_plaintext_secrets_in_config(config)
        if environment_mode == "SIMULATION":
            return {"mode_note": "deterministic_offline_simulation", "webhook_path": str(config.get("webhook_path", "/webhook/nexora"))}

        base_url = str(config.get("base_url") or "").strip()
        if not base_url:
            raise ValidationDomainError("n8n non-simulation mode requires 'base_url'.")
        trusted_local = bool(config.get("trusted_local_infra", False))
        validated = validate_connector_url(
            base_url,
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=trusted_local,
            dns_resolver=dns_resolver,
        )
        if environment_mode in {"SANDBOX", "LIVE"} and not has_vault_secret:
            raise ValidationDomainError(
                "n8n SANDBOX/LIVE connection requires X-N8N-API-KEY stored in Secrets Vault (vault_secret_id)."
            )
        return {
            "base_url": validated.rstrip("/"),
            "trusted_local_infra": trusted_local,
            "webhook_path": str(config.get("webhook_path", "/webhook/nexora")),
        }

    async def health_check(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterHealthResult:
        caps = self.capabilities()
        if environment_mode == "SIMULATION":
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                healthy=True,
                detail="n8n Simulation adapter healthy (offline deterministic mode; no external n8n instance connected).",
                capabilities=caps,
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        base_url = str(config.get("base_url") or "")
        if not base_url:
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="UNCONFIGURED",
                healthy=False,
                detail="Missing n8n base_url.",
                capabilities=caps,
            )
        headers = {"X-N8N-API-KEY": secret_value} if secret_value else {}
        try:
            resp = await execute_safe_http_request(
                url=f"{base_url}/healthz",
                method="GET",
                environment_mode=environment_mode,
                settings=settings,
                trusted_local_infra=bool(config.get("trusted_local_infra", False)),
                headers=headers,
                timeout_seconds=10,
                dns_resolver=dns_resolver,
                transport_override=transport_override,
            )
            ok = 200 <= resp.status_code < 300
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status=environment_mode if ok else "UNAVAILABLE",
                healthy=ok,
                detail=f"n8n health endpoint returned HTTP {resp.status_code}.",
                capabilities=caps,
            )
        except (httpx.HTTPError, AppError, TimeoutError) as exc:
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="UNAVAILABLE",
                healthy=False,
                detail=f"n8n health check failed: {getattr(exc, 'detail', exc)}",
                capabilities=caps,
            )

    async def trigger(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        workflow_ref: str,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterTriggerResult:
        if environment_mode == "SIMULATION":
            return AdapterTriggerResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                executed_externally=False,
                external_execution_id=f"sim-n8n-{workflow_ref}",
                status="SIMULATED_SUCCESS",
                summary={"workflow_ref": workflow_ref, "payload_keys": sorted(payload.keys())},
                limitations=["Simulated n8n webhook trigger only; no external n8n instance was contacted."],
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        base_url = str(config.get("base_url") or "")
        webhook_path = str(config.get("webhook_path") or "/webhook/nexora").lstrip("/")
        if not base_url:
            raise ValidationDomainError("n8n trigger requires configured base_url.")
        headers = {"Content-Type": "application/json"}
        if secret_value:
            headers["X-N8N-API-KEY"] = secret_value
        try:
            resp = await execute_safe_http_request(
                url=f"{base_url}/{webhook_path}",
                method="POST",
                environment_mode=environment_mode,
                settings=settings,
                trusted_local_infra=bool(config.get("trusted_local_infra", False)),
                headers=headers,
                json_body={"workflow_ref": workflow_ref, "data": payload},
                timeout_seconds=15,
                dns_resolver=dns_resolver,
                transport_override=transport_override,
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise AppError(
                504,
                "https://nexora.local/errors/provider-timeout",
                "Provider Timeout",
                "n8n trigger request timed out.",
            ) from exc
        if resp.status_code >= 400:
            raise AppError(
                502,
                "https://nexora.local/errors/provider-error",
                "Provider Error",
                f"n8n returned HTTP {resp.status_code}.",
            )
        return AdapterTriggerResult(
            provider_key=self.provider_key,
            adapter_status=environment_mode,
            executed_externally=True,
            external_execution_id=str(
                (resp.body_json or {}).get("executionId", f"n8n-http-{resp.status_code}")
                if isinstance(resp.body_json, dict)
                else f"n8n-http-{resp.status_code}"
            ),
            status="TRIGGERED",
            summary={"http_status": resp.status_code, "response": resp.body_json or resp.body_text[:200]},
        )


class MakeAdapter:
    """Make (Integromat) automation adapter supporting Custom Webhook & documented API auth."""

    provider_key = "make"

    def capabilities(self) -> ProviderCapabilityInfo:
        return ProviderCapabilityInfo(
            provider_key=self.provider_key,
            display_name="Make Automation Scenarios",
            supports_workflow_trigger=True,
            supports_webhook_trigger=True,
            supports_workflow_listing=False,
            supports_execution_status=False,
            license_and_plan_notes=[
                "Make free/paid tiers impose monthly operation and data-transfer quotas; verify active Make plan limits before enabling SANDBOX/LIVE.",
                "API access uses `Authorization: Token <API_KEY>` against regional Make endpoints (e.g. eu1.make.com/api/v2); Custom Webhooks use hook.eu1/us1.make.com.",
            ],
            known_limitations=[
                "Stage 6 implements authorized Custom Webhook scenario triggering and contract validation; full Make scenario CRUD/polling is marked PENDING.",
                "SIMULATION mode never contacts Make servers.",
            ],
        )

    def validate_config(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        has_vault_secret: bool,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> dict[str, Any]:
        reject_plaintext_secrets_in_config(config)
        if environment_mode == "SIMULATION":
            return {"mode_note": "deterministic_offline_simulation"}
        hook_url = str(config.get("webhook_url") or "").strip()
        if not hook_url:
            raise ValidationDomainError("Make non-simulation mode requires a configured 'webhook_url'.")
        if not has_vault_secret and environment_mode in {"SANDBOX", "LIVE"}:
            raise ValidationDomainError(
                "Make SANDBOX/LIVE requires an API/webhook token stored in Secrets Vault (vault_secret_id)."
            )
        validated = validate_connector_url(
            hook_url,
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=bool(config.get("trusted_local_infra", False)),
            dns_resolver=dns_resolver,
        )
        return {
            "webhook_url": validated,
            "trusted_local_infra": bool(config.get("trusted_local_infra", False)),
        }

    async def health_check(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterHealthResult:
        caps = self.capabilities()
        if environment_mode == "SIMULATION":
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                healthy=True,
                detail="Make Simulation adapter healthy (offline mode; no Make account connected).",
                capabilities=caps,
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        if not config.get("webhook_url") or not secret_value:
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="UNCONFIGURED",
                healthy=False,
                detail="Make webhook_url or Vault token is missing.",
                capabilities=caps,
            )
        return AdapterHealthResult(
            provider_key=self.provider_key,
            adapter_status=environment_mode,
            healthy=True,
            detail="Make webhook destination and Vault token validated (webhook endpoints do not expose a separate health GET).",
            capabilities=caps,
        )

    async def trigger(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        workflow_ref: str,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterTriggerResult:
        if environment_mode == "SIMULATION":
            return AdapterTriggerResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                executed_externally=False,
                external_execution_id=f"sim-make-{workflow_ref}",
                status="SIMULATED_SUCCESS",
                summary={"scenario_ref": workflow_ref, "payload_keys": sorted(payload.keys())},
                limitations=["Simulated Make trigger only; no external Make scenario was invoked."],
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        if not secret_value:
            raise ValidationDomainError("Make trigger requires a Vault secret token.")
        resp = await execute_safe_http_request(
            url=str(config["webhook_url"]),
            method="POST",
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=bool(config.get("trusted_local_infra", False)),
            headers={"Authorization": f"Token {secret_value}", "Content-Type": "application/json"},
            json_body={"scenario_ref": workflow_ref, "data": payload},
            timeout_seconds=15,
            dns_resolver=dns_resolver,
            transport_override=transport_override,
        )
        if resp.status_code >= 400:
            raise AppError(
                502,
                "https://nexora.local/errors/provider-error",
                "Make Provider Error",
                f"Make webhook returned HTTP {resp.status_code}.",
            )
        return AdapterTriggerResult(
            provider_key=self.provider_key,
            adapter_status=environment_mode,
            executed_externally=True,
            external_execution_id=None,
            status="TRIGGERED",
            summary={"http_status": resp.status_code, "body": resp.body_text[:200]},
            limitations=["Make custom webhooks return synchronous acceptance only; async execution polling is not claimed."],
        )


class ZapierAdapter:
    """Zapier Catch Hook webhook adapter (honestly distinguishes webhook trigger from private Zap API)."""

    provider_key = "zapier"

    def capabilities(self) -> ProviderCapabilityInfo:
        return ProviderCapabilityInfo(
            provider_key=self.provider_key,
            display_name="Zapier Catch Hook Webhook Integration",
            supports_workflow_trigger=False,
            supports_webhook_trigger=True,
            supports_workflow_listing=False,
            supports_execution_status=False,
            license_and_plan_notes=[
                "Zapier Webhooks ('Webhooks by Zapier') typically require a paid Zapier plan and consume task quotas.",
                "Zapier does NOT expose a general public REST API to list or control arbitrary account Zaps.",
            ],
            known_limitations=[
                "Supported mechanism is strictly authorized Catch Hook webhook triggering (`hooks.zapier.com` allowlisted).",
                "Listing account Zaps or polling Zap execution status is NOT supported and is explicitly marked unavailable.",
            ],
        )

    def validate_config(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        has_vault_secret: bool,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
    ) -> dict[str, Any]:
        reject_plaintext_secrets_in_config(config)
        if environment_mode == "SIMULATION":
            return {"mode_note": "deterministic_offline_simulation"}
        hook_url = str(config.get("catch_hook_url") or "").strip()
        if not hook_url:
            raise ValidationDomainError("Zapier non-simulation mode requires 'catch_hook_url'.")
        validated = validate_connector_url(
            hook_url,
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=bool(config.get("trusted_local_infra", False)),
            dns_resolver=dns_resolver,
        )
        return {
            "catch_hook_url": validated,
            "trusted_local_infra": bool(config.get("trusted_local_infra", False)),
            "has_signing_secret": has_vault_secret,
        }

    async def health_check(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterHealthResult:
        caps = self.capabilities()
        if environment_mode == "SIMULATION":
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                healthy=True,
                detail="Zapier Simulation adapter healthy (offline webhook contract mode; no Zapier account connected).",
                capabilities=caps,
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        if not config.get("catch_hook_url"):
            return AdapterHealthResult(
                provider_key=self.provider_key,
                adapter_status="UNCONFIGURED",
                healthy=False,
                detail="Zapier catch_hook_url is missing.",
                capabilities=caps,
            )
        return AdapterHealthResult(
            provider_key=self.provider_key,
            adapter_status=environment_mode,
            healthy=True,
            detail="Zapier Catch Hook URL validated (Zapier Catch Hooks do not expose a non-triggering health probe).",
            capabilities=caps,
        )

    async def trigger(
        self,
        *,
        environment_mode: str,
        config: dict[str, Any],
        secret_value: str | None,
        workflow_ref: str,
        payload: dict[str, Any],
        settings: Settings,
        dns_resolver: DNSResolver | None = None,
        transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> AdapterTriggerResult:
        if environment_mode == "SIMULATION":
            return AdapterTriggerResult(
                provider_key=self.provider_key,
                adapter_status="SIMULATION",
                executed_externally=False,
                external_execution_id=f"sim-zapier-{workflow_ref}",
                status="SIMULATED_SUCCESS",
                summary={"hook_ref": workflow_ref, "payload_keys": sorted(payload.keys())},
                limitations=[
                    "Simulated Zapier Catch Hook only; no external Zapier account or paid Zapier task was triggered."
                ],
            )
        _guard_external_enabled(environment_mode, settings, self.provider_key)
        headers = {"Content-Type": "application/json"}
        if secret_value:
            headers["X-Zapier-Webhook-Token"] = secret_value
        resp = await execute_safe_http_request(
            url=str(config["catch_hook_url"]),
            method="POST",
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=bool(config.get("trusted_local_infra", False)),
            headers=headers,
            json_body={"event": workflow_ref, "data": payload},
            timeout_seconds=15,
            dns_resolver=dns_resolver,
            transport_override=transport_override,
        )
        if resp.status_code >= 400:
            raise AppError(
                502,
                "https://nexora.local/errors/provider-error",
                "Zapier Webhook Error",
                f"Zapier Catch Hook returned HTTP {resp.status_code}.",
            )
        return AdapterTriggerResult(
            provider_key=self.provider_key,
            adapter_status=environment_mode,
            executed_externally=True,
            external_execution_id=str(
                (resp.body_json or {}).get("request_id")
                if isinstance(resp.body_json, dict)
                else ""
            ) or None,
            status="TRIGGERED",
            summary={"http_status": resp.status_code, "body": resp.body_json or resp.body_text[:200]},
            limitations=["Zapier Catch Hook confirms webhook receipt only; Zap internal execution outcome is not queried."],
        )


AUTOMATION_ADAPTERS: dict[str, AutomationPlatformAdapter] = {
    "n8n": N8nAdapter(),
    "make": MakeAdapter(),
    "zapier": ZapierAdapter(),
}


def get_automation_adapter(provider_key: str) -> AutomationPlatformAdapter:
    adapter = AUTOMATION_ADAPTERS.get((provider_key or "").strip().lower())
    if adapter is None:
        raise ValidationDomainError(
            f"Unsupported automation provider '{provider_key}'. Supported: n8n, make, zapier."
        )
    return adapter
