# PROMPT-018 — Enterprise Workflow Automation Center Implementation

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_workflows.py`, `test_stage6_e2e_acceptance.py`; scheduled background worker remains `PENDING_SCHEDULER`)
- **Business Problem Solved:** Automate multi-step business operations across CRM, tasks, RAG, AI agents, MCP tools, and REST connectors without exposing arbitrary code execution or losing human control.
- **When to Use It:** When building or extending a versioned, auditable workflow engine in an enterprise SaaS or operations platform.
- **Required Environment & Permissions:** Authenticated workspace; `workflows:read`, `workflows:write`, `workflows:publish`, `workflows:execute`, `workflows:cancel`, `workflows:approve`.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect the existing company codebase, database migrations, authentication, RBAC, Secrets Vault, and AuditService before writing any code. Do not rewrite working modules or assume a specific stack without verifying what exists. Design and implement a tenant-isolated Workflow Automation Center with versioned workflow definitions (`DRAFT`, `PUBLISHED`, `DISABLED`, `ARCHIVED`) where published versions are strictly immutable (`409 Conflict` on mutation). Support explicit trigger types (`MANUAL`, `INBOUND_WEBHOOK`, `INTERNAL_EVENT`, `SCHEDULED` contract with honest `PENDING_SCHEDULER` disclosure when no permanent background scheduler exists, and `EXTERNAL_INTEGRATION`). Implement a strict allowlisted action registry (zero arbitrary Python, shell, SQL, or filesystem execution) and a zero-`eval` deterministic condition evaluator (`equals`, `not_equals`, `gt`, `lt`, `contains`, `exists`, `and`, `or`, `not`). Validate DAG acyclicity via DFS, step limits, and timeout ceilings before publishing. Enforce environment separation (`SIMULATION`/`LOCAL`/`SANDBOX`/`LIVE`), bound single-use human approvals for sensitive steps, step-level redacted execution logs, and cryptographic audit entries. Verify via automated tests covering cycle detection, invalid actions/conditions, immutability, approval binding/replay, failed-step accuracy, cancellation, and cross-tenant isolation.

## Security, Privacy, Backup & Rollback
- **Security:** Zero `eval`/`exec`; secrets redacted in step summaries; cross-tenant IDs return `404`; `SIMULATION` workflows cannot escalate to `LIVE`.
- **Backup & Rollback:** Snapshot database before applying migration `0005_stage6_workflow_automation`; disable misbehaving workflows via `POST /api/v1/workflows/{id}/disable` or roll back schema via `alembic downgrade 0004_stage5_mcp_gateway`.
- **Expected Deliverables:** Versioned workflow CRUD/publish/validate/execute/cancel/approval APIs, structured frontend UI, and automated regression tests.
- **Verification Evidence:** `test_workflows.py`, `test_stage6_e2e_acceptance.py`, `stage6Automation.test.ts`.
- **Known Limitations:** Scheduled triggers are stored as validated contracts only until an external production scheduler is deployed.

## Türkçe Kullanım Rehberi
1. `/workflows` ekranından yapısal adım listesiyle yeni iş akışı oluşturun (`v1 DRAFT`).
2. `Validate` ve `Publish` sonrası sürüm değişmez olur; güncelleme için yeni taslak sürüm açın.
3. `SCHEDULED` tetikleyicilerinin yerel SQLite geliştirme modunda otomatik zamanlayıcı olmadan yalnızca sözleşme olarak saklandığını unutmayın.
4. Hassas adımlara `human_approval_gate` ekleyerek yürütmeyi insan onayına bağlayın.
