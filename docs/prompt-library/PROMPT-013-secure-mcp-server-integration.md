# PROMPT-013 — Secure MCP Server Registration & Transport Hardening

- **Verification Status:** `PARTIAL` — Registration lifecycle (`DRAFT`→`PENDING_REVIEW`→`APPROVED`→`CONNECTED`/`DISABLED`), Secrets Vault binding, SSRF/DNS-rebinding/redirect/TLS validation (`validate_remote_mcp_url`), `stdio` disabled-by-default & command-injection prevention (`validate_stdio_config`), and real JSON-RPC protocol verification over `LOCAL_IN_MEMORY_TEST` (`mcp==2.3.0`) are **VERIFIED** locally on SQLite (`test_mcp_security_and_policy.py`, `test_stage5_e2e_acceptance.py`). Live external remote HTTPS MCP server integration is **PENDING** owner-approved external host registration.
- **Applies To:** NEXORA Module 9 (`backend/app/modules/mcp_gateway/{models,security,transport,service}.py`)

---

## 1. Purpose
Implement a controlled MCP server registration and trust lifecycle that defends remote Streamable HTTP connections against SSRF, DNS rebinding, unsafe schemes, blind redirects, and TLS downgrade, while keeping local `stdio` disabled by default with strict executable allowlisting and zero shell execution.

## 2. Inputs & Variables
- `{{server_name}}`, `{{server_slug}}`, `{{transport_type}}` (`STREAMABLE_HTTP` | `STDIO` | `LOCAL_IN_MEMORY_TEST`)
- `{{environment_mode}}` (`SIMULATION` | `LOCAL` | `SANDBOX` | `LIVE`)
- `{{vault_secret_id}}`: optional AES-256-GCM Secrets Vault record ID (never plaintext in config)
- `{{remote_allowed_hosts}}`: explicit `MCP_REMOTE_ALLOWED_HOSTS` allowlist

## 3. Complete Implementation Prompt (Model-Agnostic)
> Inspect the existing authentication, RBAC, Secrets Vault, and AuditService layers first; do not rewrite them or weaken existing controls. Using the official Python MCP SDK (`mcp>=2.0.0,<3.0.0`), implement tenant- and workspace-scoped MCP server registration (`mcp_servers`) starting strictly in `DRAFT` / `PENDING` / `UNTRUSTED` states. Reject plaintext credentials in `connection_config_json` and reference credentials exclusively via `vault_secret_id`. Require separate RBAC permissions for registration (`mcp:servers:register`), configuration (`mcp:servers:configure`), approval (`mcp:servers:approve`), and disablement (`mcp:servers:disable`). Reset approval status whenever connection configuration changes on an approved server. Enforce HTTPS, host allowlists, DNS resolution checks blocking loopback/private/link-local IPs, redirect re-validation, `verify=True` TLS, and disabled-by-default `stdio` with absolute allowlisted executables and zero shell metacharacters. Write deterministic security tests covering SSRF, DNS rebinding, redirect validation, disabled TLS, stdio injection, unauthorized approval, and connection failures. Provide rollback via Alembic `downgrade` and server disablement without deleting audit logs.

## 4. Backup, Rollback & Verification Steps
- **Backup:** Snapshot the database before applying Alembic migration `0004_stage5_mcp_gateway`.
- **Rollback:** Disable any misconfigured server immediately via `POST /api/v1/mcp/servers/{id}/disable` (preserves audit trail), or roll back schema via `alembic downgrade 0003_stage4_ai_core`.
- **Verification:** Run `pytest tests/test_mcp_security_and_policy.py tests/test_migrations.py -v`.

## 5. Honest Limitations
- Local verification uses a controlled `LOCAL_IN_MEMORY_TEST` `MCPServer` over official `mcp==2.3.0` JSON-RPC streams; it verifies protocol behavior locally and is NOT proof of a remote LIVE SaaS MCP server.

## 6. Türkçe Kullanım Rehberi
1. `/mcp` ekranındaki **Servers** sekmesinden yeni bir MCP sunucusu kaydedin; yeni kayıtlar otomatik olarak `DRAFT` / `UNTRUSTED` başlar.
2. Gizli anahtarları asla bağlantı JSON'una yazmayın; önce Secrets Vault'a kaydedip yalnızca `vault_secret_id` referansını bağlayın.
3. Yalnızca `mcp:servers:approve` yetkisine sahip yönetici sunucuyu onaylayabilir; bağlantı ayarları değişirse onay otomatik sıfırlanır.
4. Acil durumda sunucuyu **Disable** ile anında devre dışı bırakın; denetim kayıtları korunur.
