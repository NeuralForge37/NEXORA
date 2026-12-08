# PROMPT-017 — Safely Exposing Existing Business APIs Through an Outbound MCP Server

- **Verification Status:** `VERIFIED` (`LOCAL_ONLY` mode over official `mcp==2.3.0` JSON-RPC protocol — `test_mcp_outbound_server.py`)
- **Applies To:** NEXORA Module 9 (`backend/app/modules/mcp_gateway/nexora_server.py`, `backend/app/modules/mcp_gateway/service.py`)

---

## 1. Purpose
Expose strictly selected, read-only business capabilities (CRM search, task listing, dashboard metrics, RAG search, business reports) through a dedicated NEXORA `MCPServer` using a separate exposure allowlist, caller RBAC enforcement, organization/workspace isolation, audit logging, and `LOCAL_ONLY` restriction until remote MCP caller authentication is built.

## 2. Inputs & Variables
- `{{capability_key}}`: strictly one of `crm_search_companies`, `ops_list_tasks`, `dashboard_summary`, `rag_search_knowledge`, `business_report_sales_pipeline`
- `{{mcp_server_exposure_mode}}`: `LOCAL_ONLY` (default) or `DISABLED`

## 3. Complete Implementation Prompt (Model-Agnostic)
> Inspect existing business services (CRM, Operations, Dashboard, RAG, Reporting), RBAC, and AuditService before writing code. Do NOT auto-expose FastAPI routes over MCP. Build a dedicated allowlist (`EXPOSABLE_NEXORA_CAPABILITIES`) containing only vetted read-only business capabilities with explicit tool names, schemas, risk classes (`READ_ONLY`), and required permissions. Persist per-organization opt-in policies in `mcp_exposure_policies` (all disabled by default; managed via `mcp:exposure:manage`). Reject requests to expose Vault secrets, raw database access, unrestricted audit data, filesystem, shell, or unapproved writes with HTTP 422. Build a caller-scoped `mcp.server.mcpserver.MCPServer` registering ONLY enabled capabilities, verifying caller RBAC and organization/workspace scope on every tool invocation, and recording hash-chained audit logs. Restrict exposure to `LOCAL_ONLY` mode; never open an unauthenticated remote MCP server. Write a protocol-level test connecting a real `ClientSession` to verify allowlist boundaries, cross-tenant data isolation, RBAC denial, and audit integrity.

## 4. Backup, Rollback & Verification Steps
- **Rollback:** Immediately revoke exposure per capability via `PUT /api/v1/mcp/exposures/{capability_key}` (`{"is_enabled": false}`) or globally via `MCP_SERVER_EXPOSURE_MODE=DISABLED`.
- **Verification:** Run `pytest tests/test_mcp_outbound_server.py -v`.

## 5. Honest Limitations
- Outbound NEXORA MCP Server is intentionally restricted to `LOCAL_ONLY` mode in Stage 5 because a remote OAuth 2.1 / mTLS caller authentication gateway is not yet deployed.

## 6. Türkçe Kullanım Rehberi
1. `/mcp` ekranındaki **Outbound Exposure** sekmesinden yalnızca izin listesindeki salt-okunur iş yeteneklerini (CRM arama, görev listesi, dashboard özeti, RAG arama, satış pipeline raporu) tek tek etkinleştirin.
2. Secrets Vault, ham veritabanı, sınırsız audit logu veya yazma araçları kesinlikle dışarı açılamaz.
3. Yetkisiz uzak erişim riskini sıfırlamak için sunucu Aşama 5'te yalnızca `LOCAL_ONLY` modunda çalışır ve her çağrıyı Audit Trail'e kaydeder.
