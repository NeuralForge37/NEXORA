# NEXORA — Production Security & SaaS Architecture Evaluation (Section D)

> **Honesty & Verification Boundary:** Every item below explicitly distinguishes what is **implemented & verified today** from what is **designed / NOT YET IMPLEMENTED / NOT_TESTED** (especially features requiring Redis, external SMTP, IdP/OAuth providers, or payment processors).

---

## 1. Multi-Worker Rate Limiter Evaluation

### Current Verified State (`TESTED` — Single-Process Only)
- Implemented in `backend/app/core/rate_limit.py` (`InMemorySlidingWindowLimiter`) and instantiated on `app.state.rate_limiter`.
- Protects `/api/v1/auth/*` and `/api/v1/whatsapp/webhooks/*` cleanly in single-process local development and SQLite CI.
- **Limitation:** Because counters live in Python process RAM, deploying `uvicorn --workers 4` or multiple container replicas multiplies effective per-key limits by `N` workers and loses state on restart.

### Recommended Production Design (`NOT IMPLEMENTED / NOT_TESTED Locally — Requires Redis`)
1. Introduce a `RateLimiter` `Protocol` (`async def check_and_record(key, limit, window_seconds) -> RateLimitDecision`) with two adapters:
   - `InMemorySlidingWindowLimiter` (local dev & unit tests — zero external dependency).
   - `RedisSlidingWindowRateLimiter` (production multi-worker — atomic Lua script using Redis `ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` + `PEXPIRE`, eliminating TOCTOU race conditions across workers).
2. **Fail-Closed vs Fail-Open Policy:**
   - Auth login/register/refresh endpoints: **fail-closed or local-fallback strict cap** if Redis disconnects, emitting a `CRITICAL` reliability event.
   - Standard read endpoints: **degrade to per-worker in-memory limiter** with `DEGRADED` status on `/api/v1/health/ready`.
3. **Honest Status:** `infra/docker-compose.yml` defines an opt-in `scaling` Redis 7 profile, but Redis runtime is **NOT_TESTED** locally (no Docker/Redis installed on 8 GB RAM host).

---

## 2. Subscription, Plan & Usage Quota Engine Blueprint (`NOT IMPLEMENTED`)

NEXORA currently tracks measured AI token counts and pricing estimates (`observability/pricing.py`), plus per-agent execution bounds (`max_rounds`, `max_tool_calls`), **but has NO billing, plan, subscription, or hard monthly tenant quota tables yet.**

### Target Data Model (Future Alembic Migration)
| Table | Core Columns | Tenant Isolation & Integrity |
|---|---|---|
| `subscription_plans` | `id`, `slug` (`pilot`, `growth`, `enterprise`), `name`, `max_workspaces`, `max_seats`, `monthly_ai_tokens`, `monthly_workflow_runs`, `allowed_modes_json`, `is_active` | Global catalog read-only to tenants; editable only by `SUPER_ADMIN`. |
| `tenant_subscriptions` | `id`, `organization_id` (unique active), `plan_id`, `status` (`TRIALING`/`ACTIVE`/`PAST_DUE`/`SUSPENDED`/`CANCELLED`), `current_period_start`, `current_period_end`, `external_customer_ref`, `external_subscription_ref` | Strictly scoped by `organization_id`; mutations require signed billing webhook (HMAC + `IdempotencyService`) or `SUPER_ADMIN` action + Audit Trail. |
| `tenant_usage_counters` | `id`, `organization_id`, `period_key` (`YYYY-MM`), `metric_key` (`ai_tokens`, `workflow_runs`, `rag_bytes`, `active_seats`), `used_amount`, `reserved_amount`, `updated_at` | Atomic `UPDATE ... WHERE used_amount + reserved_amount + :delta <= :limit` (PostgreSQL row lock) prevents concurrent race-condition quota bypass. |
| `quota_override_policies` | `id`, `organization_id`, `metric_key`, `override_limit`, `expires_at`, `approved_by`, `reason` | Audited temporary enterprise burst overrides. |

### Mandatory Quota Security Requirements
- **Atomic Pre-Check & Reservation:** Reserve estimated budget before invoking paid LLM/external adapters; reconcile exact token usage on completion.
- **No Client-Side Trust:** Quota & plan tier are resolved exclusively from verified `ctx.organization_id` in DB — never from headers or JWT claims alone.
- **Webhook Safety:** Payment/subscription webhooks (Stripe/Iyzico) must use constant-time HMAC verification, replay-window timestamp checks, and Module 13 `IdempotencyService`.
- **Graceful Degradation:** Quota exhaustion returns RFC 7807 `HTTP 402` or `HTTP 429` with clear remediation and writes an `AuditOutcome.DENIED` event.

---

## 3. Enterprise Identity & Lifecycle Gaps (`NOT IMPLEMENTED / PARTIAL`)

| Capability | Current Verified State | Security & Implementation Requirements Before Enterprise GA |
|---|---|---|
| **Core Auth & RBAC** | `TESTED` (Argon2id, HS256 JWT, refresh rotation + family replay revocation, 7 centralized roles). | Production-ready core for controlled pilots. |
| **MFA (TOTP / WebAuthn)** | `MISSING` | Add encrypted TOTP secret (via AES-256-GCM Vault cipher) + single-use hashed recovery codes + step-up MFA challenge before Vault writes, `system:admin` changes, and high-risk HITL approvals. |
| **Enterprise SSO (OIDC / SAML 2.0)** | `MISSING` | Per-organization `identity_providers` config, verified `state`/`nonce`/`PKCE` (RFC 7636), strict email-domain verification to prevent cross-tenant account takeover, JIT role mapping capped below `SUPER_ADMIN`. |
| **Password Reset Flow** | `MISSING` | Cryptographically random 256-bit single-use token stored **SHA-256 hashed only** with 15-minute TTL, generic non-enumerating response (`202 Accepted`), automatic revocation of all active `refresh_tokens` upon reset, requires real verified SMTP/transactional email provider. |
| **Team Email Invitations** | `MISSING` (Admins currently provision accounts directly in `/settings` with initial password). | Time-bound (72h) signed/hashed invite token bound to `(organization_id, invited_email, assigned_role)`, prevents privilege escalation (`TENANT_ADMIN` cannot invite `SUPER_ADMIN`), requires verified email delivery. |
| **Third-Party OAuth 2.0 PKCE (Google Workspace / M365 / Salesforce)** | `MISSING` (`PLANNED`) | Requires dedicated `oauth_connections` table storing encrypted access/refresh tokens in Secrets Vault, PKCE `S256` + `state` CSRF binding, scoped minimal OAuth permissions, and verified vendor OAuth consent screen (cannot be live-verified without external paid/approved vendor app). |
