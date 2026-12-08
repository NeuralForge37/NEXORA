# NEXORA Integration Library & Guides (`docs/integrations/`)

This directory documents the **actual integrations implemented in NEXORA** and the **Reusable Integration Library (`backend/app/modules/integrations/sdk.py`)**.

> **Mode Honesty Rule:** External network calls are disabled by default (`DEFAULT_EXECUTION_MODE=SIMULATION`, `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false`, `WHATSAPP_EXTERNAL_ENABLED=false`, `VOICE_EXTERNAL_TELEPHONY_ENABLED=false`). No provider is marked `LIVE` unless explicitly configured, approved, and verified against a real external endpoint.

---

## Verified Integration Execution-Mode Matrix

| Integration | Code Location | Local Verified Mode | External / Production Path | Untested / Requires External Setup |
|---|---|---|---|---|
| **REST API Connectors** | `backend/app/modules/integrations/` | `SIMULATION` & controlled `LOCAL` (mock transport) | `SANDBOX` / `LIVE` via Vault + host allowlist | Live third-party HTTPS SaaS endpoints |
| **Signed Webhooks (In/Out)** | `backend/app/modules/integrations/` | `SIMULATION` & `LOCAL` (ASGI / mock transport) | `SANDBOX` / `LIVE` HMAC-SHA256 delivery | Public internet ingress TLS / external webhook receivers |
| **MCP Gateway & Outbound Server** | `backend/app/modules/mcp_gateway/` | `LOCAL_IN_MEMORY_TEST` & `LOCAL_ONLY` server (`mcp==2.3.0`) | `STREAMABLE_HTTP` (HTTPS + allowlist) / opt-in `STDIO` | Live remote third-party MCP servers |
| **n8n Adapter** | `backend/app/modules/marketplace/adapters.py` | `SIMULATION` | External self-hosted `LOCAL`/`SANDBOX`/`LIVE` (SUL compliant, no embedded UI) | Live n8n container / server instance |
| **Make Adapter** | `backend/app/modules/marketplace/adapters.py` | `SIMULATION` | `SANDBOX` / `LIVE` (`Authorization: Token` / custom webhook) | Live Make.com cloud account |
| **Zapier Adapter** | `backend/app/modules/marketplace/adapters.py` | `SIMULATION` | `SANDBOX` / `LIVE` (Catch Hook webhook only; no Zap listing API) | Live Zapier cloud account |
| **WhatsApp Business Hub** | `backend/app/modules/whatsapp/` | `SIMULATION` (Meta Cloud contract + HMAC + 24h window + consent) | `SANDBOX` (Meta Test Number) / `LIVE` (`WHATSAPP_EXTERNAL_ENABLED=true`) | Live Meta Graph API delivery & verified WABA |
| **Voice AI & Telephony** | `backend/app/modules/voice/` | `SIMULATION` (local audio/text turn, consent, PII redaction, approved CRM) | Pluggable `STTProvider`/`TTSProvider`/`TelephonyProvider` | Live SIP/PSTN telephony & cloud STT/TTS providers |

---

## Documents in This Section

1. **[INTEGRATION_GUIDES.md](INTEGRATION_GUIDES.md)** — Practical configuration, RBAC permissions, Vault credentials, and honest mode boundaries for all 8 supported integrations, plus how to extend NEXORA using `app.modules.integrations.sdk`.
2. **[INTEGRATION_STANDARDS.md](../../INTEGRATION_STANDARDS.md)** — Provider licensing, quotas, timeout/retry/circuit-breaker standards, and Integration Master Prompt rules.
3. **[STAGE5_MCP_GATEWAY_GUIDE.md](../user-guide/STAGE5_MCP_GATEWAY_GUIDE.md)**, **[STAGE6_AUTOMATION_GUIDE.md](../user-guide/STAGE6_AUTOMATION_GUIDE.md)**, **[STAGE7_COMMUNICATION_GUIDE.md](../user-guide/STAGE7_COMMUNICATION_GUIDE.md)** — Detailed operator walkthroughs for MCP, Workflows/Webhooks/Marketplace, and WhatsApp/Voice/Notifications.
