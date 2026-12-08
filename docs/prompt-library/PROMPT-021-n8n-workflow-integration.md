# PROMPT-021 — External n8n Workflow Engine Integration & Licensing Governance

- **Verification Status:** `PARTIAL` — `N8nAdapter` contract, `SIMULATION` mode, `LOCAL` MockTransport timeout/500 error normalization, approval lifecycle, and Sustainable Use License (SUL) architectural separation are **VERIFIED** (`test_marketplace_and_adapters.py`, `test_stage6_e2e_acceptance.py`). Live external n8n Cloud / self-hosted runtime execution is **PENDING** owner-provisioned n8n instance.
- **Business Problem Solved:** Trigger and coordinate existing company n8n workflows from NEXORA without embedding n8n, violating its SUL license, or requiring Docker Desktop for local tests.
- **When to Use It:** When connecting an enterprise platform to an existing self-hosted or cloud n8n instance.
- **Required Environment & Permissions:** `integrations:register`, `integrations:approve`, `providers:manage`; optional `X-N8N-API-KEY` in Secrets Vault; `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true` for remote traffic.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect existing provider adapters, Secrets Vault, HTTP SSRF defenses, and licensing policies first. Implement a provider-independent `N8nAdapter` treating n8n strictly as an external workflow engine accessed via documented webhook/REST endpoints (never embed or redistribute the n8n editor, respecting the Sustainable Use License). Support `SIMULATION` (zero-network deterministic contract verification), `LOCAL` (explicitly trusted local n8n), and `SANDBOX`/`LIVE` (requiring Vault `X-N8N-API-KEY`, HTTPS, host allowlist, approval, and `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true`). Normalize timeouts (`504`) and upstream failures (`502`), never report simulated triggers as external `LIVE` runs, and log every health check and trigger in AuditService. Test simulation, unapproved denial, timeout, upstream HTTP 500 normalization, and missing credentials without requiring Docker Desktop or paid n8n Cloud.

## Security, Privacy, Backup & Rollback
- **Rollback:** Disable provider connection via `POST /api/v1/marketplace/providers/{id}/disable` or set `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false`.
- **Verification Evidence:** `test_marketplace_and_adapters.py`, `test_stage6_e2e_acceptance.py`.
- **Known Limitations:** Full n8n REST API workflow CRUD/execution polling requires an active owner-authorized n8n instance.

## Türkçe Kullanım Rehberi
1. `/marketplace` ekranında `n8n` sağlayıcısını `SIMULATION` modunda kaydedip onaylayarak dış hesap olmadan sözleşmeyi doğrulayın.
2. Gerçek harici n8n sunucusu bağlarken `X-N8N-API-KEY` anahtarını Secrets Vault'a ekleyin ve sunucuyu izin listesine alın.
3. NEXORA, n8n editörünü gömmez; n8n SUL lisans sınırlarına tam uyumlu biçimde yalnızca dış API/webhook köprüsü kurar.
