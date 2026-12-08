# NEXORA Developer Experience & Onboarding Guide

This guide explains how a developer installs, configures, runs, tests, extends, and troubleshoots NEXORA using verified commands and actual repository paths.

---

## 1. Prerequisites & Hardware Notes

- **OS / Shell Tested:** Windows 11 AMD64, PowerShell 5.1 (`ExecutionPolicy = Restricted`). Use `npm.cmd` / `npx.cmd` and `backend\.venv\Scripts\python.exe` — never weaken `ExecutionPolicy`.
- **Tooling:** `uv` (managing isolated Python `3.12`), Node.js `v20+` (`v26.13.1` verified).
- **Lightweight Runtime (8 GB RAM):** Local development uses `DATABASE_BACKEND=sqlite_dev_fallback` (`sqlite+aiosqlite`) and `DEFAULT_EXECUTION_MODE=SIMULATION`. Do not start Docker/PostgreSQL/Redis locally on an 8 GB RAM host unless testing production profiles explicitly.

---

## 2. Install & Configure Locally

```powershell
# 1. Create local .env from the safe template (NEVER commit .env)
Copy-Item .env.example .env

# 2. Install isolated Python 3.12 environment and backend dependencies
cd backend
uv --system-certs python install 3.12
uv --system-certs sync --python 3.12 --extra dev --extra ai

# 3. Generate local JWT and 32-byte AES-256-GCM Vault keys (paste into .env)
.\.venv\Scripts\python.exe -c "import base64, os, secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(40)); print('VAULT_MASTER_KEY=' + base64.urlsafe_b64encode(os.urandom(32)).decode())"

# 4. Run Alembic database migrations (0001 -> 0008)
.\.venv\Scripts\alembic.exe upgrade head

# 5. Install frontend dependencies
cd ..\frontend
$env:PATH = "C:\Program Files\nodejs;$env:PATH"
npm.cmd install
```

See [`.env.example`](../../.env.example) and [`backend/app/core/config.py`](../../backend/app/core/config.py) for every supported environment variable.

---

## 3. Start NEXORA Locally

**Terminal 1 — Backend API (`http://127.0.0.1:8000`):**
```powershell
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend SPA (`http://localhost:5173`):**
```powershell
cd frontend
$env:PATH = "C:\Program Files\nodejs;$env:PATH"
npm.cmd run dev
```

Verify health endpoints: `GET http://127.0.0.1:8000/api/v1/health/live` and `GET http://127.0.0.1:8000/api/v1/health/ready`.

---

## 4. Run Tests, Static Checks & Reliability Lab CLI

Run suites sequentially on 8 GB RAM:

```powershell
# Backend static & security checks
cd backend
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\bandit.exe -r app -q

# Focused test example (fast)
.\.venv\Scripts\pytest.exe tests\test_integration_sdk.py tests\test_stage10_security_and_cli.py -v

# Full backend regression suite (Stages 2–10 + Alembic 0001–0008 round-trip)
.\.venv\Scripts\pytest.exe tests -v

# Standalone Reliability Lab CLI (RL-1, RL-2 & RL-3 offline SIMULATION)
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe -m app.modules.reliability_lab.cli list-suites
.\.venv\Scripts\python.exe -m app.modules.reliability_lab.cli run --suite rl3-e2e-security-and-release-gate --format json

# Frontend checks & production build
cd ..\frontend
$env:PATH = "C:\Program Files\nodejs;$env:PATH"
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

---

## 5. Create or Extend an Integration

1. Import shared contracts and guards from [`backend/app/modules/integrations/sdk.py`](../../backend/app/modules/integrations/sdk.py) (`IntegrationAdapterConfig`, `BaseIntegrationAdapter`, `IntegrationRequest`, `IntegrationResponse`, `verify_webhook_hmac_signature`, `execute_safe_http_request`, `execute_with_reliability`).
2. Store all external API keys or webhook secrets in the Secrets Vault (`POST /api/v1/vault/secrets`) and pass only `vault_secret_id` in configuration. Never place raw credentials in config dictionaries or logs.
3. Default every new adapter to `SIMULATION` mode, gate real external calls behind an explicit config flag in `backend/app/core/config.py`, and honestly declare `verified_local_modes` and `limitations` via `IntegrationCapabilityDeclaration`.
4. Register RBAC permissions in `backend/app/core/rbac.py`, emit hash-chained audit events via `AuditService.append_event`, and add deterministic unit tests using `SimulationIntegrationFixtureAdapter`.

See [INTEGRATION_GUIDES.md](../integrations/INTEGRATION_GUIDES.md) for full provider-specific rules.

---

## 6. Inspecting Errors, DLQ, Telemetry & Audit Logs

- **Structured JSON Logs:** Emitted with `request_id` correlation headers (`X-Request-ID`) and automatic PII/secret redaction (`backend/app/core/logging.py`).
- **Reliability & DLQ (`/reliability` or `/api/v1/reliability`):** Inspect classified errors (`GET /errors`), circuit breaker states (`GET /circuit-breakers`), and Dead-Letter Queue jobs (`GET /dlq`). Idempotent DLQ jobs support safe replay (`POST /dlq/{id}/retry`); non-idempotent jobs refuse blind retry (`422`) and must be reconciled/discarded.
- **Observability (`/observability` or `/api/v1/observability`):** Inspect per-endpoint latency (`p95`/`p99` require ≥5 samples), AI token usage, and pricing-backed cost estimates (`UNKNOWN` when unpriced).
- **Tamper-Evident Audit Trail (`/audit` or `/api/v1/audit`):** Every sensitive mutation appends a SHA-256 hash-chained event (`GET /api/v1/audit/verify-chain`).

---

## 7. Security & Human Approval Requirements

- **Tenant Isolation:** Every database query is scoped by `organization_id` resolved from verified JWT + active membership (`X-Organization-ID` spoofing returns `403`).
- **RBAC:** 7 centralized roles (`SUPER_ADMIN`, `TENANT_ADMIN`, `OPS_MANAGER`, `AI_ENGINEER`, `AGENT_OPERATOR`, `AUDITOR`, `VIEWER`) enforced via `require_permission(...)`.
- **Unified Human Approvals (`/approvals` or `/api/v1/approvals`):** High-risk MCP tools, approval-gated workflow steps, WhatsApp outbound drafts, and Voice CRM logs require human approval with SHA-256 payload binding, self-approval prevention (`403`), expiry enforcement, and single-use replay defense (`409`).

---

## 8. Common Troubleshooting

| Symptom | Cause & Resolution |
|---|---|
| `npm` blocked by PowerShell `ExecutionPolicy` | Use `npm.cmd` and `npx.cmd` with `$env:PATH = "C:\Program Files\nodejs;$env:PATH"`. |
| Backend startup fails in `staging`/`production` | Replace placeholder `JWT_SECRET_KEY` (≥32 chars) and `VAULT_MASTER_KEY` (32-byte key) in `.env`. |
| `403` calling external provider / WhatsApp / Voice | External calls are intentionally disabled in `SIMULATION` mode; set the explicit opt-in flag (`EXTERNAL_AUTOMATION_PROVIDERS_ENABLED`, `WHATSAPP_EXTERNAL_ENABLED`, or `VOICE_EXTERNAL_TELEPHONY_ENABLED`) only when authorized with real Vault credentials. |
| AI cost displays `UNKNOWN` or latency p95 shows `N/A` | Honest provenance behavior: register active model pricing via `POST /api/v1/observability/pricing` and send ≥5 API requests for p95/p99 calculation. |
| DLQ manual retry returns `422` or `409` | `422` protects non-idempotent jobs from duplicate side effects; `409` prevents replaying already resolved/discarded jobs. |
