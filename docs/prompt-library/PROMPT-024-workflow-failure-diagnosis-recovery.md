# PROMPT-024 — Workflow & Webhook Failure Diagnosis, Recovery & Audit Verification

- **Verification Status:** `VERIFIED` (SQLite + pytest — `test_workflows.py`, `test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`)
- **Business Problem Solved:** Diagnose failed workflow steps, rejected webhooks, idempotency conflicts, and connector timeouts rapidly while preserving cryptographic audit integrity and preventing duplicate recovery writes.
- **When to Use It:** During operational incident triage or post-failure recovery for automated business workflows and webhooks.
- **Required Environment & Permissions:** `workflows:read`, `workflows:cancel`, `webhooks:history:read`, `audit:read`, `audit:verify`.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect the workflow run history (`automation_workflow_runs`, `automation_workflow_step_runs`), webhook delivery ledger (`webhook_deliveries`), idempotency table (`idempotency_records`), and hash-chained AuditService (`GET /api/v1/audit/verify-chain`) before performing recovery actions. Diagnose failures strictly by `correlation_id`: (1) distinguish `FAILED` step errors from `WAITING_APPROVAL`, `BLOCKED`, and `CANCELLED` states (never treat a failed step as `SUCCEEDED`), (2) inspect `webhook_deliveries` for `REJECTED` signatures, replay timestamps, or `DUPLICATE` claims, (3) verify whether an operation is idempotent before re-triggering (use the same `Idempotency-Key` only for identical payload recovery after `FAILED` status; never reuse a key with a modified payload), and (4) run cryptographic audit chain verification after recovery. Add automated tests confirming failed steps halt execution honestly, paused runs cancel cleanly, and audit chains remain valid across failure and recovery flows.

## Security, Privacy, Backup & Rollback
- **Rollback & Recovery:** Cancel stuck `WAITING_APPROVAL` runs via `POST /api/v1/workflows/runs/{run_id}/cancel`; disable faulty connectors/webhooks before replaying failed deliveries; verify `/api/v1/audit/verify-chain` returns `valid=true`.
- **Verification Evidence:** `test_workflows.py`, `test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`.
- **Known Limitations:** Automatic dead-letter queue (DLQ) replay workers are planned for Stage 9 (Module 17).

## Türkçe Kullanım Rehberi
1. Başarısız bir iş akışında `/workflows` altındaki **Execution History** listesinden `correlation_id` ve hata veren adımı tespit edin.
2. Onayda bekleyen bir koşuyu iptal etmek için `POST /api/v1/workflows/runs/{run_id}/cancel` kullanın.
3. Webhook teslimat hatalarında `/integrations` altındaki **Recent Deliveries** tablosunda `REJECTED` / `DUPLICATE` / `FAILED` durumunu inceleyin ve kurtarma sonrası `/audit` ekranından hash zincirini doğrulayın.
