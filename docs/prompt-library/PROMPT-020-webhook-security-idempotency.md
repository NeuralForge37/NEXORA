# PROMPT-020 — Webhook Security, HMAC-SHA256 Verification & Concurrent Idempotency

- **Verification Status:** `VERIFIED` (SQLite + concurrent `asyncio.gather` tests + Vitest + Vite build — `test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`)
- **Business Problem Solved:** Receive and dispatch webhook events without spoofed payloads, replay attacks, duplicate business records, or accidental retries of non-idempotent writes.
- **When to Use It:** When exposing inbound webhook receivers or dispatching signed outbound notifications to partner systems.
- **Required Environment & Permissions:** `webhooks:manage`, `webhooks:history:read`, Vault HMAC secret (`vault_secret_id`).

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect the existing Secrets Vault, database transaction model, and AuditService before coding. Implement tenant-isolated inbound and outbound webhook registries (`webhook_endpoints`, `webhook_deliveries`) plus a reusable organization-scoped `IdempotencyService` (`idempotency_records` with unique `(organization_id, source, idempotency_key)`). Verify inbound webhooks using constant-time `hmac.compare_digest` over `<unix_timestamp>.<raw_body>` with SHA-256, enforcing a strict replay timestamp window (`±300s`), maximum body size (`256 KB`), `application/json` Content-Type, allowed event list, and mandatory `Idempotency-Key` header. Serialize concurrent duplicate deliveries so identical `(key, payload_sha256)` triggers side effects exactly once and returns `DUPLICATE`, while reusing the same key with a different payload fails with `409 Conflict`. For outbound webhooks, sign every delivery with HMAC-SHA256, retry transiently failed calls ONLY when `is_idempotent_operation=True`, and never log raw secrets or raw signatures. Test valid/invalid signatures, expired timestamps, oversized/bad content-type bodies, concurrent duplicate deliveries (`asyncio.gather`), payload conflicts, and idempotent vs non-idempotent outbound retries.

## Security, Privacy, Backup & Rollback
- **Rollback:** Rotate the Vault HMAC secret immediately if leaked; disable the webhook endpoint without erasing `webhook_deliveries` or `audit_logs`.
- **Verification Evidence:** `test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`.
- **Known Limitations:** Outbound retries run bounded within the request lifecycle; durable async delivery workers belong to Stage 9.

## Türkçe Kullanım Rehberi
1. Webhook imzalama sırrını Secrets Vault'ta oluşturun ve webhook kaydında yalnızca `vault_secret_id` seçin.
2. Gelen isteklerde `X-Nexora-Timestamp`, `X-Nexora-Signature` (`sha256=<hex>`), `X-Nexora-Event` ve `Idempotency-Key` başlıkları zorunludur.
3. Aynı `Idempotency-Key` aynı gövdeyle eşzamanlı gelse bile iş akışı yalnızca 1 kez çalışır; farklı gövdeyle gönderilirse `409 Conflict` döner.
