# PROMPT-014 — MCP Client Tool, Resource & Prompt Discovery with Schema Drift Detection

- **Verification Status:** `VERIFIED` (SQLite + official `mcp==2.3.0` local JSON-RPC protocol tests + Vitest + Vite build — `test_mcp_security_and_policy.py`, `test_stage5_e2e_acceptance.py`)
- **Applies To:** NEXORA Module 9 (`backend/app/modules/mcp_gateway/{transport,security,service}.py`)

---

## 1. Purpose
Discover tools, resources, and prompts from approved MCP servers over official `ClientSession`, store discovered tools under collision-proof namespaced IDs (`<server_slug>::<tool_name>`), treat all remote descriptions and schemas as untrusted data, keep newly discovered tools disabled by default, and automatically disable tools requiring revalidation whenever a schema fingerprint changes.

## 2. Inputs & Variables
- `{{server_id}}`: approved MCP server UUID in caller's organization
- `{{max_schema_bytes}}`: 32 KB limit; reject `$ref` and unsupported JSON Schema types
- `{{namespaced_id_pattern}}`: `<server_slug>::<raw_tool_name>`

## 3. Complete Implementation Prompt (Model-Agnostic)
> Inspect the existing MCP server registration table and RBAC matrix before making changes. Implement an official `mcp.client.session.ClientSession` discovery workflow (`POST /api/v1/mcp/servers/{id}/discover`, requiring `mcp:tools:discover`) that refuses unapproved or disabled servers with HTTP 403. Discover tools (`list_tools`), optional resources (`list_resources`), and optional prompts (`list_prompts`) within explicit timeouts. Validate every untrusted JSON Schema (root `object`, bounded properties, no `$ref`), flag prompt-injection signals in untrusted tool descriptions, store tools under unique per-organization `<server_slug>::<raw_tool_name>` identifiers to prevent cross-server collisions, and compute a canonical SHA-256 `schema_fingerprint`. Newly discovered tools must default to `is_enabled=False` and `revalidation_required=True`. On subsequent discovery runs, if a tool's `schema_fingerprint` changes, automatically set `is_enabled=False` and `revalidation_required=True`, log the discovery event in AuditService, and block execution until an authorized reviewer explicitly approves the updated schema.

## 4. Backup, Rollback & Verification Steps
- **Backup & Rollback:** Keep previous schema fingerprints in audit logs; disable drifted tools immediately via `PATCH /api/v1/mcp/tools/{id}/policy` (`is_enabled=false`).
- **Verification:** Run `pytest tests/test_mcp_security_and_policy.py tests/test_stage5_e2e_acceptance.py -v`.

## 5. Honest Limitations
- Schema validation covers standard JSON Schema object types (`string`, `integer`, `number`, `boolean`, `array`, `object`, `required`, `enum`, `minimum`/`maximum`, `maxLength`); complex combinators (`oneOf`/`anyOf`/`$ref`) are intentionally rejected for safety.

## 6. Türkçe Kullanım Rehberi
1. Onaylanmış bir MCP sunucusu için **Discover Tools** butonunu çalıştırın.
2. Keşfedilen her araç `<sunucu_slug>::<arac_adi>` formatında kaydedilir ve varsayılan olarak **DISABLED** gelir.
3. Uzak sunucu bir aracın şemasını değiştirirse sistem `schema_fingerprint` farkını yakalar, aracı otomatik kapatır ve **Revalidation Required** uyarısı gösterir.
4. Şemayı incelemeden ve `Approve Schema & Enable` demeden araç çalıştırılamaz.
