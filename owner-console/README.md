# NEXORA — Isolated Platform Owner Console

Dedicated standalone frontend application for **Platform Owner** operations, completely separated from the customer-facing NEXORA app (`frontend/`).

## Security Model

- **Separate Origin & Port:** Runs on `http://localhost:5174` (dev) / `http://localhost:4174` (preview), while the customer app stays on `http://localhost:5173`.
- **Zero Public Registration:** Platform Owner accounts can **only** be created via the server-side bootstrap CLI (`python -m app.modules.owner_admin.bootstrap`).
- **Argon2id + HttpOnly Cookie Auth:** Passwords are hashed with Argon2id on the server; refresh tokens live strictly in `HttpOnly` cookies; access tokens live strictly in memory.
- **Server-Side Authorization (`403`):** Every `/api/v1/owner/*` endpoint requires `require_platform_owner()` on the backend. Standard users and organization admins (`TENANT_ADMIN`) are rejected with `403 Forbidden`.
- **Zero Embedded Secrets:** No owner emails, passwords, API keys, or `.env` files exist in this directory.

## Provisioning a Platform Owner (Interactive Bootstrap CLI)

Run from `backend/` (password is prompted securely with hidden input and never logged):

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.modules.owner_admin.bootstrap
```

## Local Startup

```powershell
Set-Location owner-console
npm.cmd install
npm.cmd run dev
```

Access URL: `http://localhost:5174`

## Private Production Deployment Recommendation

Although this source code contains **zero secrets** and is safe for GitHub, in production the built `owner-console/dist/` bundle should be deployed on a **separate private administrative host/subdomain** (e.g., behind VPN, IP allowlist, Cloudflare Access / Zero Trust, or private internal network) rather than exposing it on the public customer domain.
