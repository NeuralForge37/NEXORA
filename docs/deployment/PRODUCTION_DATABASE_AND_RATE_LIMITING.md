# Production Database & Centralized Rate Limiting Design

## 1. Database Strategy: SQLite Fallback vs. PostgreSQL 16 + pgvector

| Dimension | Local Dev / Stage 2 Tests (`sqlite_dev_fallback`) | Production & CI (`postgresql_pgvector`) |
|---|---|---|
| **Driver / URL** | `sqlite+aiosqlite:///./data/nexora_dev.db` | `postgresql+psycopg://user:pass@host:5432/nexora` |
| **Hardware Impact** | ~0 extra RAM (fits 8 GB RAM / 1.21 GB free) | Dedicated PostgreSQL 16 container or managed instance |
| **Migrations** | Alembic `render_as_batch=True` | Alembic standard DDL + `pgvector` extension |
| **Audit Chain Concurrency** | Process-local `asyncio.Lock` per org + `PRAGMA busy_timeout=5000` | `SELECT ... FOR UPDATE` on `organizations` row + `UNIQUE(organization_id, sequence_number)` |
| **Runtime Verification Status (Stage 2)** | **Runtime-tested locally** (`pytest` + Alembic round-trip) | **Prepared & defined in CI (`ci.yml`)**; NOT runtime-tested locally (no local PostgreSQL installed) |

### Production PostgreSQL Checklist
1. Provision PostgreSQL 16 with `CREATE EXTENSION IF NOT EXISTS vector;`.
2. Set `APP_ENV=production`, `DATABASE_BACKEND=postgresql_pgvector`, and TLS-enabled `DATABASE_URL` (`?sslmode=require`).
3. Set strong random `JWT_SECRET_KEY` (>= 32 chars) and 32-byte `VAULT_MASTER_KEY` (startup fails fast otherwise).
4. Run `alembic upgrade head` prior to starting workers/API replicas.

---

## 2. Rate Limiting: Local In-Memory vs. Centralized Production Design

### Current Stage 2 Implementation (`InMemorySlidingWindowLimiter`)
- **Scope:** Protects `/api/v1/auth/login`, `/api/v1/auth/register`, and `/api/v1/auth/refresh` using a thread-safe `collections.deque` sliding window.
- **Limitation:** State is stored **inside a single Python process memory**. If deployed across multiple Uvicorn/Gunicorn workers or multiple containers, each worker tracks an independent counter (allowing $N \times \text{limit}$ requests) and state resets on restart.

### Required Production Architecture
For multi-worker or multi-instance production deployments:
1. **Edge / API Gateway Layer:** Enforce coarse IP rate limits and DDoS throttling at Cloudflare / Nginx / Envoy before requests reach FastAPI.
2. **Centralized Store (Redis / Valkey):** Replace `InMemorySlidingWindowLimiter` behind a `RateLimiterBackend` protocol using atomic Lua sliding-window or token-bucket scripts keyed by `rl:{route_group}:{client_ip_or_tenant}`.
3. **Fail-Safe Policy:** Define explicit fail-open vs. fail-closed behavior for auth endpoints if the central Redis/Valkey store is temporarily unreachable.
