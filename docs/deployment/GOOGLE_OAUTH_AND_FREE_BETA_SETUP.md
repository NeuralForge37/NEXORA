# NEXORA — Google OAuth 2.0 (PKCE), Free Beta & Production Deployment Guide

> **Status Note:** This guide documents the verified technical foundation implemented in NEXORA for a future **Free Public Beta (Centralized Multi-Tenant SaaS + Google Login + BYOK)**. No cloud infrastructure has been purchased or deployed, and live Google OAuth requires real Google Cloud Console credentials configured by the platform owner.

---

## 1. Required Google Cloud OAuth 2.0 Settings (PKCE + OIDC)

1. Open **Google Cloud Console → APIs & Services → OAuth consent screen**:
   - User Type: **External** (Start in *Testing* with explicit test users, then submit for verification before public beta).
   - Scopes required (least-privilege only): `openid`, `email`, `profile`.
2. Open **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized JavaScript origins:
     - Local dev: `http://localhost:5173`
     - Future staging/prod: `https://<your-beta-domain>`
   - Authorized redirect URIs:
     - Local dev: `http://localhost:5173/auth/google/callback`
     - Future staging/prod: `https://<your-beta-domain>/auth/google/callback`
3. Configure server environment variables (NEVER commit to Git, NEVER expose `CLIENT_SECRET` to frontend):
   ```env
   GOOGLE_OAUTH_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
   GOOGLE_OAUTH_CLIENT_SECRET=<your-client-secret>
   GOOGLE_OAUTH_REDIRECT_URI=https://<your-beta-domain>/auth/google/callback
   GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS=https://<your-beta-domain>/auth/google/callback
   ```
4. **Security Guarantees Enforced Server-Side:**
   - PKCE `S256` challenge generated per request; `code_verifier` encrypted at rest with AES-256-GCM in `oauth_login_states`.
   - Cryptographic `state` and `nonce` stored as SHA-256 hashes, single-use atomically consumed (`consumed_at`) to prevent replay & CSRF.
   - Google `id_token` cryptographically verified against Google JWKS (`RS256`, `aud`, `iss`, `exp`, `nonce`, **`email_verified === true`**).
   - **Anti-Account-Takeover (Anti-ATO):** If an email already exists with password authentication (`google_sub IS NULL`), automatic linking is **blocked (`409 Conflict`)**. The user must sign in with password first and explicitly call `POST /api/v1/auth/google/link`.

---

## 2. Owner Full Access vs Free Beta Mode Separation

- **Local Development (Default — Preserves Existing Owner Workflow):**
  - `APP_ENV=development`, `BETA_MODE_ENABLED=false`, `DATABASE_BACKEND=sqlite_dev_fallback`, `RATE_LIMITER_BACKEND=memory`.
  - Existing local startup commands remain unchanged:
    - Backend: `backend\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
    - Frontend: `npm.cmd run dev` (with `C:\Program Files\nodejs` on `PATH`)
- **Centralized Free Beta Staging / Production:**
  ```env
  APP_ENV=production
  BETA_MODE_ENABLED=true
  OWNER_EMAILS=owner@yourdomain.com
  DATABASE_BACKEND=postgresql_pgvector
  DATABASE_URL=postgresql+psycopg://nexora:<STRONG_SECRET>@postgres:5432/nexora
  RATE_LIMITER_BACKEND=redis
  REDIS_URL=redis://:<STRONG_REDIS_SECRET>@redis:6379/0
  REDIS_FAIL_CLOSED_AUTH=true
  JWT_SECRET_KEY=<min-32-byte-random-secret>
  VAULT_MASTER_KEY=<32-byte-hex-or-base64url-secret>
  CORS_ORIGINS=https://<your-beta-domain>
  COOKIE_SECURE=true
  COOKIE_SAMESITE=lax
  ```
- **BYOK Cost Isolation:** Beta users (`account_tier=BETA` or non-owners when `BETA_MODE_ENABLED=true`) **never** fall back to the platform owner's `GEMINI_API_KEY`. Real Gemini execution requires a tenant-scoped encrypted BYOK key under `Settings → AI Provider Keys (BYOK)`.

---

## 3. Database Migration, Backup & Rollback Guidance

- **Current Migration Chain:** `0001_stage2_foundation` → … → `0009_gap_closure_m23_m24_m26` → `0010_free_beta_foundation`.
- **Upgrade Command:** `alembic upgrade head` (run before rolling new backend workers; always take a snapshot first!).
- **Rollback Command:** `alembic downgrade 0009_gap_closure_m23_m24_m26` (verified in automated round-trip migration tests).
- **PostgreSQL 16 + pgvector Backup & Recovery:**
  - Pre-migration logical backup: `pg_dump -Fc --no-owner -U nexora -h <host> nexora > nexora_pre_upgrade_$(date +%F_%H%M).dump`
  - Point-in-time recovery / restore: `pg_restore --clean --if-exists -U nexora -d nexora nexora_pre_upgrade.dump`
  - Backup encryption: encrypt dumps at rest (KMS / age / GPG) and verify restore quarterly on an isolated staging DB.
  - **CRITICAL:** Never store `VAULT_MASTER_KEY` inside the database backup! Keep it in a dedicated secret manager (Cloud Secret Manager / Vault / KMS) with documented key-version rotation (`VAULT_KEY_VERSION`).

---

## 4. Worker Sizing, Graceful Shutdown & Resource Limits

- Backend container runs Uvicorn with `--workers ${UVICORN_WORKERS:-2} --timeout-graceful-shutdown 30` and `stop_grace_period: 35s`.
- Lifespan hook closes Redis rate limiter and disposes SQLAlchemy engine pools cleanly on `SIGTERM`.
- Health probes:
  - Liveness: `GET /api/v1/health/live`
  - Readiness: `GET /api/v1/health/ready` (verifies DB connectivity + Redis ping when `RATE_LIMITER_BACKEND=redis`)

---

## 5. Estimated Infrastructure Requirements (No Purchases Made)

| Tier | Target Load | Compute / Services | Est. Monthly Cost (Planning Only) |
|---|---|---|---|
| **Closed Free Beta (10–50 users)** | Low-moderate BYOK traffic | 1× 2 vCPU / 2–4 GB RAM VM (or PaaS container) + Managed PostgreSQL 16 (`pgvector`, 10–20 GB) + Managed Redis 7 (256 MB) + Reverse Proxy TLS (Caddy/Nginx/Cloudflare) | ~$15–$40 / month (AI token costs borne by users via BYOK) |
| **Open Free Beta (50–250 users)** | Moderate concurrent runs | 2× 2 vCPU / 4 GB RAM backend workers + Managed PostgreSQL 16 (`pgvector`, 50 GB, automated daily backups) + Managed Redis 7 (1 GB, AOF) + Object storage for backups | ~$60–$130 / month |
