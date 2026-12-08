# NEXORA Practical Integration Guides & Reusable SDK Reference

This guide documents every integration currently implemented in NEXORA, how to configure and authorize it, its verified `SIMULATION` / `SANDBOX` / `LIVE` status, and how to extend NEXORA using the Reusable Integration Library (`backend/app/modules/integrations/sdk.py`).

---

## 1. Reusable Integration Library (`app.modules.integrations.sdk`)

Import shared integration contracts and security/reliability utilities from one place:

```python
from app.modules.integrations.sdk import (
    BaseIntegrationAdapter,
    IntegrationAdapterConfig,
    IntegrationCapabilityDeclaration,
    IntegrationRequest,
    IntegrationResponse,
    SimulationIntegrationFixtureAdapter,
    build_redacted_integration_log,
    classify_error,
    compute_backoff_ms,
    compute_webhook_hmac_signature,
    execute_safe_http_request,
    execute_with_reliability,
    validate_connector_url,
    verify_webhook_hmac_signature,
)
```

### Key Guarantees Built Into `sdk.py`
- **No Plaintext Secrets:** `IntegrationAdapterConfig` validates `extra_config` with `reject_plaintext_secrets_in_config`; credentials must be stored in the AES-256-GCM Secrets Vault and referenced by `vault_secret_id`.
- **Error Classification & Bounded Retry:** `config.to_retry_policy()` maps directly to Module 17 `RetryPolicy` (automatically capped to `1` attempt when `is_idempotent=False`).
- **SSRF Protection:** `validate_connector_url` and `execute_safe_http_request` block private/loopback/metadata IPs, DNS rebinding, unsafe schemes, blind redirects, and oversized payloads.
- **Webhook Verification:** `verify_webhook_hmac_signature` enforces constant-time `HMAC-SHA256` verification and `±300s` replay-window checks.
- **Safe Logging:** `build_redacted_integration_log` strips PII (`redact_pii_text`) and secret keys (`redact_sensitive_data`) while preserving integer LLM token metrics.
- **Deterministic Test Fixture:** `SimulationIntegrationFixtureAdapter` enables offline unit/CI tests without network calls or paid APIs (see `backend/tests/test_integration_sdk.py`).

---

## 2. Supported Integration Guides

### 2.1 REST API Connectors (`/api/v1/integrations/connectors`)
- **What Currently Works:** Organization-scoped connector registration, Vault-backed `NONE` / `API_KEY_VAULT` / `BEARER_VAULT` authentication, method and endpoint-pattern allowlists, SSRF/DNS-rebinding/TLS/redirect/response-size guards, health check, and audited execution.
- **How to Configure:** Register via `POST /api/v1/integrations/connectors` (or UI `/integrations`). For external hosts, add hostnames to `CONNECTOR_ALLOWED_HOSTS` in `.env`. Local HTTP is allowed only when `CONNECTOR_ALLOW_TRUSTED_LOCAL_HTTP=true` and `trusted_local_infra=true`.
- **Auth & RBAC Permissions:** `connectors:read`, `connectors:write`, `connectors:disable`.
- **Required Credentials:** Optional `vault_secret_id` created via `POST /api/v1/vault/secrets` (requires `vault:write`).
- **Mode Status:** `SIMULATION` & controlled `LOCAL` verified; `SANDBOX` / `LIVE` supported by code when explicitly allowlisted.
- **Untested / External Setup Needed:** Live third-party HTTPS SaaS endpoints are not runtime-tested locally.

### 2.2 Signed Webhooks — Inbound & Outbound (`/api/v1/integrations/webhooks`)
- **What Currently Works:** Inbound and outbound webhook registration, Vault-backed `HMAC-SHA256` signing (`X-Nexora-Signature`, `X-Nexora-Timestamp`, `X-Nexora-Event`), `±300s` replay-window enforcement, concurrent-safe `Idempotency-Key` deduplication (`RECEIVED` vs `DUPLICATE` vs `409 Conflict`), inbound workflow triggering, outbound retries on idempotent deliveries, and delivery history.
- **How to Configure:** Create a Vault secret (`POST /api/v1/vault/secrets`), then register via `POST /api/v1/integrations/webhooks`. Inbound webhooks expose `inbound_path` (`/api/v1/integrations/webhooks/inbound/{webhook_id}`).
- **Auth & RBAC Permissions:** Management requires `webhooks:manage` and `webhooks:history:read`; inbound runtime requests authenticate via HMAC signature + timestamp (no JWT).
- **Required Credentials:** `vault_secret_id` holding the shared HMAC signing secret.
- **Mode Status:** `SIMULATION` & `LOCAL` verified; `SANDBOX` / `LIVE` outbound requires HTTPS + allowed host.
- **Untested / External Setup Needed:** Public internet TLS ingress and live external webhook receivers.

### 2.3 MCP Gateway & Outbound MCP Server (`/api/v1/mcp`)
- **What Currently Works:** Official `mcp==2.3.0` client discovery and execution, server trust lifecycle (`DRAFT` -> `PENDING_REVIEW` -> `APPROVED`), default-disabled discovered tools with SHA-256 schema-drift detection, 6-tier risk policy (`READ_ONLY` to `FINANCIAL_OR_HIGH_IMPACT`), single-use payload-bound approvals, Agent Engine `mcp::<slug>::<tool>` integration, and `LOCAL_ONLY` NEXORA Outbound MCP Server exposing 5 read-only business tools.
- **How to Configure:** Register via `POST /api/v1/mcp/servers` (or UI `/mcp`). Remote `STREAMABLE_HTTP` requires HTTPS and `MCP_REMOTE_ALLOWED_HOSTS`; `STDIO` is disabled by default (`MCP_STDIO_ENABLED=false`) and requires explicit absolute executable allowlist (`MCP_STDIO_ALLOWED_EXECUTABLES`).
- **Auth & RBAC Permissions:** `mcp:servers:read`, `mcp:servers:register`, `mcp:servers:approve`, `mcp:tools:discover`, `mcp:tools:execute`, `mcp:policies:manage`, `mcp:approvals:decide`, `mcp:exposure:manage`.
- **Required Credentials:** Optional `vault_secret_id` for authenticated remote MCP servers.
- **Mode Status:** `LOCAL_IN_MEMORY_TEST` & `LOCAL_ONLY` server verified; remote `STREAMABLE_HTTP` SSRF/TLS guards unit-tested.
- **Untested / External Setup Needed:** Live external remote MCP servers and production `STDIO` binaries.

### 2.4 n8n External Automation Adapter (`/api/v1/marketplace/providers`)
- **What Currently Works:** External engine registration (`provider_key="n8n"`), config validation (no plaintext keys), `SIMULATION` health checks and workflow/webhook trigger execution, and SSRF-safe external webhook/API call structure honoring n8n's Sustainable Use License (SUL — NEXORA never embeds or white-labels the n8n UI).
- **How to Configure:** Register via `POST /api/v1/marketplace/providers` (`provider_key="n8n"`). For real external execution, set `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true`, allowlist the n8n host, and store the API/webhook token in Secrets Vault.
- **Auth & RBAC Permissions:** `marketplace:read`, `providers:manage`, `integrations:approve`.
- **Required Credentials:** `vault_secret_id` containing the n8n API key or webhook header token (external modes only).
- **Mode Status:** `SIMULATION` verified locally; `LOCAL`/`SANDBOX`/`LIVE` gated off by default.
- **Untested / External Setup Needed:** Running self-hosted n8n container/server (deferred locally to respect 8 GB RAM).

### 2.5 Make Adapter (`/api/v1/marketplace/providers`)
- **What Currently Works:** Registration (`provider_key="make"`), `SIMULATION` health/trigger execution, and `Authorization: Token <key>` / Custom Webhook trigger contract.
- **How to Configure:** Register via `POST /api/v1/marketplace/providers` with `webhook_url` and `vault_secret_id`; enable `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true` and host allowlist for non-simulation runs.
- **Auth & RBAC Permissions:** `marketplace:read`, `providers:manage`, `integrations:approve`.
- **Required Credentials:** Make API token / webhook secret stored in Secrets Vault (`SANDBOX`/`LIVE`).
- **Mode Status:** `SIMULATION` verified locally (`SANDBOX`/`LIVE` disabled by default).
- **Untested / External Setup Needed:** Live Make.com cloud scenarios; asynchronous scenario listing/status remains `PENDING` / `NOT_TESTED`.

### 2.6 Zapier Adapter (`/api/v1/marketplace/providers`)
- **What Currently Works:** Registration (`provider_key="zapier"`), `SIMULATION` health/trigger execution, and authorized Catch Hook webhook trigger contract.
- **How to Configure:** Register with `catch_hook_url` via `POST /api/v1/marketplace/providers`; enable `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true` for real external hooks.
- **Auth & RBAC Permissions:** `marketplace:read`, `providers:manage`, `integrations:approve`.
- **Required Credentials:** Optional Vault webhook header secret if protected; Zapier Catch Hook URL is validated against SSRF rules.
- **Mode Status:** `SIMULATION` verified locally (`SANDBOX`/`LIVE` disabled by default).
- **Untested / External Setup Needed:** Live Zapier Catch Hook account. Zapier does not expose a general public Zap listing/status API (honestly declared in `capabilities()`).

### 2.7 WhatsApp Business Communication Hub (`/api/v1/whatsapp`)
- **What Currently Works:** Meta WhatsApp Cloud API adapter contract (`v20.0`), Vault-backed `hub.challenge` GET verification and `X-Hub-Signature-256` POST HMAC validation, replay protection, concurrent `wamid` idempotency, 24-hour customer service window enforcement, template approval gating, `STOP` opt-out consent blocking (`403`), CRM contact matching & redacted activity logging, RAG + AI Agent draft replies, human approval queue (`PENDING_APPROVAL`), status progression (`sent` -> `delivered` -> `read`), and bounded retries.
- **How to Configure:** Store Meta `app_secret`, `verify_token`, and `access_token` in Secrets Vault; register account via `POST /api/v1/whatsapp/accounts` (UI `/whatsapp`). External Meta Graph API calls remain blocked unless `WHATSAPP_EXTERNAL_ENABLED=true` and `environment_mode` is `SANDBOX`/`LIVE`.
- **Auth & RBAC Permissions:** `whatsapp:read`, `whatsapp:manage`, `whatsapp:send`, `whatsapp:approve`.
- **Required Credentials:** Vault references (`access_token_secret_id`, `app_secret_id`, `verify_token_secret_id`) for `SANDBOX`/`LIVE`.
- **Mode Status:** `SIMULATION` fully verified; `SANDBOX`/`LIVE` disabled by default.
- **Untested / External Setup Needed:** Live Meta Test Number (`SANDBOX`) and production verified WABA (`LIVE`) delivery.

### 2.8 Voice AI & Telephony Operations (`/api/v1/voice`)
- **What Currently Works:** Pluggable `STTProvider`, `TTSProvider`, and `TelephonyProvider` interfaces with deterministic `SIMULATION` adapters, mandatory caller consent enforcement (`403` without consent), safe local audio file upload validation (extension, size limit, magic bytes, traversal protection), automatic PII redaction (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`, etc.), intent/summary/AI reply draft generation, human-approved CRM `CALL` activity logging, and human handoff with Module 20 `VOICE_ALERT` notifications.
- **How to Configure:** Create sessions via `POST /api/v1/voice/sessions` (UI `/voice`). External telephony remains disabled unless `VOICE_EXTERNAL_TELEPHONY_ENABLED=true`.
- **Auth & RBAC Permissions:** `voice:read`, `voice:use`, `voice:manage`.
- **Required Credentials:** None in `SIMULATION` mode; custom external STT/TTS/telephony adapters require Vault-backed provider credentials.
- **Mode Status:** **SIMULATION-ONLY locally** (verified end-to-end).
- **Untested / External Setup Needed:** Real PSTN/SIP telephony (Twilio/Vonage/etc.) and live cloud STT/TTS providers are **not implemented or tested**.
