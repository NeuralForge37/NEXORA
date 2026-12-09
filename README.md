# NEXORA — AI Business Automation, Security & Reliability Platform

**NEXORA** is a multi-tenant AI Business Operations, Automation, Security, and Reliability platform designed to help small businesses and enterprise teams run CRM pipelines, operational workflows, tool-calling AI agents, document intelligence (RAG), omnichannel customer communications, human-in-the-loop (HITL) approvals, security testing, and AI reliability gates from one unified architecture.

> **Honesty & Mode Separation Policy:** NEXORA never disguises simulated or mocked adapters as live integrations. Every provider, channel, and evaluation gate is explicitly labeled as `LIVE_VERIFIED`, `TESTED`, `SIMULATION`, `LOCAL`, `SANDBOX`, or `NOT_TESTED`.

---

## Why NEXORA? (Business Problems Solved)

Modern teams adopting AI automation face fragmented tools and serious governance risks:

- **Tool sprawl:** CRM records, operational tasks, knowledge documents, AI assistants, workflows, and customer messaging live in disconnected silos.
- **Uncontrolled AI tool execution:** Off-the-shelf agent demos invoke external actions without strict RBAC, schema validation, tenant isolation, or human approval gates.
- **Silent failures and duplicate side effects:** Automation pipelines fail mid-run without step-level traceability, dead-letter recovery, or safe replay from failed steps.
- **Opacity around API keys and telemetry:** Teams need Bring-Your-Own-Key (BYOK) isolation, server-side encryption, secret redaction, and OpenTelemetry tracing without leaking tenant data.

NEXORA solves these problems in a **Modular Monolith** built for practical resource footprints (developed and verified locally on Windows 11 with 8 GB RAM) while remaining ready for PostgreSQL 16 + `pgvector` and Redis 7 production deployments.

---

## Product Showcase (Real Application Screenshots)

All screenshots below were captured directly from the live running NEXORA applications (`http://localhost:5173` and `http://localhost:5174`) in English (`EN`) using synthetic, PII-free data.

### 1. Executive Dashboard
Unified business workspace with 5-step onboarding, pipeline KPIs, quick actions, and honest connection status badges per automation scenario.

![NEXORA Executive Dashboard](docs/screenshots/showcase_01_dashboard.png)

### 2. AI Agents — Live Gemini Function Calling & Execution Inspector
Natural-language task execution backed by Google Gemini (`gemini-3.5-flash-lite`, Free Tier) with persistent conversation memory, authorized tool calls (`crm_search_companies`, `rag_search_knowledge`), and a step-by-step live execution inspector.

![NEXORA AI Agents with Live Gemini Tool Calling](docs/screenshots/showcase_02_ai_agents_gemini_tool_calling.png)

### 3. Visual Workflow Builder — Published Run & Step Trace View
Drag-and-drop visual workflow studio with backend-verified action nodes, conditional branching, human approval gates, versioned publishing, failed-step replay, and visual `SUCCEEDED` step trace overlays.

![NEXORA Visual Workflow Builder Succeeded Run](docs/screenshots/showcase_03_workflow_builder_succeeded.png)

### 4. Unified Omnichannel Inbox
Single inbox architecture for WhatsApp Business Cloud API, Telegram Bot, Gmail / Google Workspace, and local Web Chat — displaying honest `NOT CONNECTED` guidance rather than fabricated conversations when external credentials are not configured.

![NEXORA Unified Omnichannel Inbox](docs/screenshots/showcase_04_unified_inbox.png)

### 5. API & Webhook Integration Hub
SSRF-guarded REST connectors, Vault-backed HMAC-SHA256 inbound/outbound webhooks, and idempotency ledgers for reliable external system connectivity.

![NEXORA API and Webhook Integration Hub](docs/screenshots/showcase_05_integrations.png)

### 6. Isolated Platform Owner Console
Completely separated frontend application (`owner-console/` on port `5174`) enforcing backend `SUPER_ADMIN` RBAC, aggregate-only privacy guarantees (zero private tenant prompts, messages, documents, or API keys), runtime health telemetry, and free-beta capacity controls.

![NEXORA Isolated Platform Owner Console](docs/screenshots/showcase_06_owner_console.png)

---

## Core Capabilities & 28 Integrated Modules

NEXORA organizes 27 core platform modules plus Module 28 (**NEXORA AI Reliability Lab**) into clean domain boundaries:

| Domain | Modules | Key Capabilities |
|---|---|---|
| **Business Management** | CRM & Sales Pipeline, Operations & Tasks, CSV Data Management, Executive Dashboard, BI Reports | Multi-workspace CRM accounts/deals, operational workflows, formula-injection-safe CSV import/export, executive metrics & exportable reports |
| **AI Intelligence** | AI Agent Engine, Multi-Agent Ops, RAG Knowledge Base, Prompt Studio, Offline Evaluations, AI Reliability Lab (Module 28) | Native tool calling with strict schema validation, persistent conversation memory, chunked RAG retrieval, prompt registry, `LIVE-01–LIVE-07` & release gate checks |
| **Automation & Channels** | Visual Workflow Automation, API & Webhook Hub, Integration Marketplace, Unified Inbox, WhatsApp Hub, Voice AI Ops, Notifications | 10 business templates, versioned workflow publishing, `from_failed_step` replay without duplicate side effects, signed webhooks, omnichannel routing |
| **Security & Governance** | Auth & RBAC, Tenant/Workspaces, AES-256-GCM Secrets Vault, MCP Gateway, Unified Human Approval Center, Security Testing Center, Hash-Chained Audit Trail | 7-role RBAC, 6-tier MCP risk matrix, self-approval-blocked SHA-256 bound HITL approvals, automated internal security checks, tamper-evident audit chain |
| **Reliability & Platform Ops** | Reliability Center & DLQ, Monitoring & Observability (OpenTelemetry W3C / `gen_ai.*`), Deployment & Environment Info, In-App Docs & Onboarding, AI Adoption, Platform Owner Console | Dead-letter recovery, W3C/OTel trace export, TR/EN localization (`Accept-Language` / `?lang=`), 5 full UI themes, isolated platform owner governance |

---

## Architecture & Application Separation

NEXORA separates responsibilities cleanly across three runtime components:

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                       NEXORA Platform Architecture                         │
├─────────────────────────────┬──────────────────────────────────────────────┤
│  Customer App (frontend/)   │  Isolated Owner Console (owner-console/)     │
│  React 19 · TS · Vite 7     │  React 19 · TS · Vite 7                      │
│  Origin: localhost:5173     │  Origin: localhost:5174                      │
│  • 0 Owner Console chunks   │  • No public sign-up route                   │
│  • 5 themes · TR/EN i18n    │  • Backend SUPER_ADMIN RBAC (403 on others)  │
│  • Memory-only access token │  • Aggregate-only privacy guarantee          │
├─────────────────────────────┴──────────────────────────────────────────────┤
│              Backend Modular Monolith (backend/ — FastAPI)                 │
│  Python 3.12 · SQLAlchemy 2.x (async) · Alembic 0001–0013 · Pydantic v2    │
│  Origin: 127.0.0.1:8000 · HttpOnly Refresh Cookie + CSRF Origin Guard      │
├────────────────────────────────────────────────────────────────────────────┤
│  Storage & External Adapters                                               │
│  • Local Dev: SQLite (aiosqlite) · Production/CI Target: PostgreSQL 16 +   │
│    pgvector & Redis 7 (Lua atomic rate limiting / concurrency)             │
│  • BYOK AI Providers: Gemini (LIVE_VERIFIED), OpenAI, Anthropic,           │
│    NVIDIA NIM, Custom OpenAI-Compatible (Vault-encrypted, no fallback)     │
└────────────────────────────────────────────────────────────────────────────┘
```

### Technology Stack
- **Backend:** Python `3.12`, FastAPI, SQLAlchemy 2.x (async), Alembic (`0001`–`0013`), Pydantic v2, Argon2id, PyJWT, AES-256-GCM Vault, `google-genai`, `mcp` (`2.3.0`), OpenTelemetry trace schema (`gen_ai.*`).
- **Customer Frontend (`frontend/`):** React 19, TypeScript, Vite 7, React Router 7, Vitest + jsdom, ESLint, `lucide-react`.
- **Platform Owner Console (`owner-console/`):** Standalone React 19 + TypeScript + Vite 7 app with independent build, lint, test suite, and origin allowlist (`owner_console_origins`).
- **Database:** Local SQLite fallback (`sqlite+aiosqlite`) for lightweight single-machine execution; PostgreSQL 16 + `pgvector` and Redis 7 targeted for production & CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

---

## Security, Tenant Isolation & Human Approval Controls

- **Authentication & Session Hardening:** Argon2id password hashing; access tokens stored strictly in memory (zero `localStorage` / `sessionStorage` token persistence); refresh tokens issued exclusively via `HttpOnly`, `SameSite` cookies with rotation, replay revocation, and strict `Origin` CSRF validation across customer (`5173`) and owner-console (`5174`) origins.
- **Password Reset Security:** Cryptographically random single-use, time-bounded reset tokens stored strictly as SHA-256 hashes (`0013_password_reset_tokens`), invalidating existing refresh sessions upon reset without leaking account existence.
- **Multi-Tenant & Workspace Isolation:** Organization and workspace scoping enforced across queries, agent memory sessions, workflows, replays, and Vault records; cross-tenant access returns `403`/`404`.
- **Secrets Vault & BYOK Protection:** Server-side AES-256-GCM encryption for API keys and integration secrets, masked readouts, secret redaction in logs/traces, and strict prevention of silent fallback to platform-owned keys.
- **Platform Owner Isolation:** Customer registrations can never mint `SUPER_ADMIN` privileges; owner accounts are provisioned exclusively via the server-side CLI bootstrap ([bootstrap.py](backend/app/modules/owner_admin/bootstrap.py)), and unauthorized customer/org-admin tokens receive `HTTP 403` from `/api/v1/owner/*`.
- **Human-in-the-Loop (HITL) Approvals & MCP Risk Matrix:** High-risk tool invocations (`BLOCKED_APPROVAL_REQUIRED`) require out-of-band approval bound by SHA-256 payload hash with self-approval prevention and hash-chained audit logging.
- **SSRF & Input Protection:** Private-IP/DNS-rebinding SSRF guards on outbound REST connectors and webhooks, CSV formula neutralization, and strict Pydantic `extra="forbid"` tool argument validation.

---

## Verified Test & Build Results

| Layer | Gate / Suite | Verified Result |
|---|---|---|
| **Backend (`backend/`)** | `ruff check app tests` | `0` errors (PASS) |
| **Backend (`backend/`)** | `mypy app` (`202` source files) | `0` errors (PASS) |
| **Backend (`backend/`)** | `bandit -r app -q` | `0` findings (PASS) |
| **Backend (`backend/`)** | `pytest` (full regression suite) | **`100 / 100` PASS** (`0` failed, `0` skipped) |
| **Backend (`backend/`)** | Dependency audit (`pip-audit`) | `0` CVEs (PASS) |
| **Customer Frontend (`frontend/`)** | `tsc --noEmit` · `eslint .` | `0` errors · `0` errors (PASS) |
| **Customer Frontend (`frontend/`)** | `vitest run` | **`57 / 57` PASS** (`17` test files) |
| **Customer Frontend (`frontend/`)** | `vite build` · `npm audit --omit=dev` | PASS (`341.89 kB` main chunk, `0` owner chunks, `0` prod CVEs) |
| **Owner Console (`owner-console/`)** | `eslint .` · `tsc --noEmit` | `0` errors · `0` errors (PASS) |
| **Owner Console (`owner-console/`)** | `vitest run` | **`2 / 2` PASS** (`1` test file) |
| **Owner Console (`owner-console/`)** | `vite build` | PASS (`243.06 kB`, `76.12 kB` gzip) |
| **Real-Browser E2E** | Customer App (`:5173`) + Owner Console (`:5174`) | **`12 / 12` PASS** (`0` console errors, `0` failed API calls, `390x844` mobile verified) |

---

## Honest Capability Matrix (`LIVE_VERIFIED` / `TESTED` / `SIMULATION` / `NOT_TESTED`)

| Capability | Status | Evidence & Notes |
|---|---|---|
| **Gemini Function Calling (`gemini-3.5-flash-lite`, Free Tier)** | `LIVE_VERIFIED` | Verified live with `AutomaticFunctionCallingConfig(disable=True)`, authorized tool execution (`crm_search_companies`, `rag_search_knowledge`), OpenTelemetry spans, and `LIVE-01–LIVE-07` lab gates using synthetic PII-free data. |
| **Auth, Registration, HttpOnly Refresh, CSRF, Password Reset** | `TESTED` | Verified across unit, integration, and real-browser E2E suites (including `F5` reload persistence and logout revocation). Live email delivery requires SMTP (`NOT_TESTED`). |
| **Isolated Platform Owner Console (`owner-console/`)** | `TESTED` | Verified in real browser: unauthorized org-admin blocked with `HTTP 403` + immediate logout; bootstrapped owner login, reload persistence, and aggregate-only analytics verified. |
| **Visual Workflow Builder, Persistence & `from_failed_step` Replay** | `TESTED` | Multi-step CRM + Operations workflow execution, DB persistence, failed-step replay with zero duplicate side effects, and cross-tenant `404` isolation verified. |
| **CRM, Operations, RAG, Prompt Studio, MCP Gateway, HITL, Security Center, Audit Chain** | `TESTED` | Covered by the `100/100` backend regression suite and `57/57` frontend test suite. |
| **BYOK Providers (OpenAI, Anthropic, NVIDIA NIM, Custom OpenAI-Compatible)** | `TESTED` (`MOCK`) | Vault encryption, tenant isolation, non-fallback guarantees, and error handling verified via `MockTransport` contract tests. Live paid API calls were not executed. |
| **WhatsApp Business Cloud API** | `SIMULATION` / `NOT_TESTED` (Live) | Deterministic simulation adapter and signature/window rules tested locally; live Meta Cloud API requires external Meta credentials (see prerequisites below). |
| **Gmail / Google OAuth 2.0 + PKCE** | `TESTED` (`MOCK`) / `NOT_TESTED` (Live) | PKCE, state, nonce, anti-account-takeover, and Gmail draft/read contract tests pass; live callback requires Google Cloud OAuth credentials. |
| **Telegram Bot API** | `TESTED` (`MOCK`) / `NOT_TESTED` (Live) | `getMe`, webhook secret validation, and agent routing contract tests pass; live bot delivery requires a BotFather token and HTTPS webhook. |
| **SMTP Email Delivery** | `NOT_TESTED` (Live) | Safe `SMTP_NOT_CONFIGURED` fallback verified without fake delivery; real delivery requires SMTP host/credentials. |
| **PostgreSQL 16 + `pgvector` & Redis 7** | `NOT_TESTED` (Live Local) | Alembic migrations `0001–0013`, Redis Lua rate-limit scripts (`MOCK_TESTED`), and CI workflow are implemented; local Windows verification ran on SQLite fallback without local Docker/Postgres/Redis services. |

---

## Live External Prerequisites

To move external channels and production infrastructure from `SIMULATION` / `NOT_TESTED` to `LIVE`, configure the following external prerequisites (none are committed to this repository):

- **Meta WhatsApp Cloud API:** Meta Developer App, WhatsApp Business Account (`WABA_ID`), verified `PHONE_NUMBER_ID`, System User Access Token (`whatsapp_business_messaging`, `whatsapp_business_management`), `META_APP_SECRET`, webhook `VERIFY_TOKEN`, public HTTPS endpoint for `POST /api/v1/whatsapp/webhook`, and `WHATSAPP_EXTERNAL_ENABLED=true`.
- **Google OAuth 2.0 & Gmail API:** Google Cloud OAuth 2.0 Client ID & Secret (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`), authorized Redirect URI, and approved Gmail OAuth scopes.
- **Telegram Bot API:** `@BotFather` bot token stored in the NEXORA Vault and a public HTTPS webhook URL.
- **SMTP (Password Reset & Email Notifications):** `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and verified sender address (`SMTP_FROM_EMAIL`).
- **Production Infrastructure:** PostgreSQL 16 with `pgvector` extension, Redis 7 for multi-worker atomic rate limiting & concurrency control, and a persistent background worker process for scheduled workflows.

---

## Local Setup & Quick Start

### Prerequisites
- **Python `3.12`** (recommended via [`uv`](https://docs.astral.sh/uv/) for isolated virtual environments)
- **Node.js `20+`** and `npm`
- **Windows PowerShell 5.1 note:** Keep `ExecutionPolicy = Restricted` intact — invoke `npm.cmd`, `npx.cmd`, and `backend\.venv\Scripts\python.exe` directly.

### 1. Configure Environment
Copy the example environment template and configure your local development values (never commit `.env`):

```powershell
Copy-Item .env.example backend\.env
```

By default, local development uses `sqlite_dev_fallback` and `SIMULATION` mode so you can explore the full platform safely without external API credentials or paid services.

### 2. Backend Setup & Database Migrations (`http://127.0.0.1:8000`)

```powershell
cd backend
uv venv --python 3.12 .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Customer Application (`http://localhost:5173`)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

### 4. Isolated Platform Owner Console (`http://localhost:5174`)

Provision a local Platform Owner account securely via the server-side CLI bootstrap (credentials are never stored in source code or frontend bundles):

```powershell
cd backend
$env:NEXORA_OWNER_EMAIL = "owner@example.local"
$env:NEXORA_OWNER_PASSWORD = "ReplaceWithStrongPassword!2026"
.\.venv\Scripts\python.exe -m app.modules.owner_admin.bootstrap
```

Then start the standalone Owner Console:

```powershell
cd owner-console
npm.cmd install
npm.cmd run dev
```

### 5. Running Verification Suites

```powershell
# Backend static checks, security scan, and full test suite
cd backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m bandit -r app -q
.\.venv\Scripts\python.exe -m pytest

# Customer frontend verification
cd frontend
npm.cmd run lint
npx.cmd tsc --noEmit
npx.cmd vitest run
npm.cmd run build

# Isolated owner-console verification
cd owner-console
npm.cmd run lint
npx.cmd tsc --noEmit
npx.cmd vitest run
npm.cmd run build
```

---

## Documentation Index

- [ARCHITECTURE.md](ARCHITECTURE.md) — Modular monolith architecture, data flow, and MCP pipeline
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — Multi-tenant schema, `pgvector`, and Alembic migrations (`0001–0013`)
- [API_CONTRACTS.md](API_CONTRACTS.md) — REST contracts, RFC 7807 errors, RBAC, and signed webhooks
- [SECURITY_STANDARDS.md](SECURITY_STANDARDS.md) — Mandatory security controls and 6-tier MCP tool risk matrix
- [TESTING_STRATEGY.md](TESTING_STRATEGY.md) — Multi-layer test strategy and mode honesty contract
- [MODULE_REGISTRY.md](MODULE_REGISTRY.md) — 27+1 module specification and capability matrix
- [INTEGRATION_STANDARDS.md](INTEGRATION_STANDARDS.md) — Adapter contract and external provider guidelines
- [DEVELOPER_GUIDE.md](docs/user-guide/DEVELOPER_GUIDE.md) — Detailed local setup, CLI tooling, and troubleshooting
- [INTEGRATION_GUIDES.md](docs/integrations/INTEGRATION_GUIDES.md) — Integration setup guides and reusable SDK (`app.modules.integrations.sdk`)
- [PORTFOLIO_SHOWCASE.md](docs/screenshots/PORTFOLIO_SHOWCASE.md) — Extended module walkthrough and historical stage screenshots
- [CHANGELOG.md](CHANGELOG.md) — Stage-by-stage development history

---

## Contributing & License Notice

- **Contributing:** Keep changes aligned with the modular monolith boundaries, preserve tenant isolation and mode-honesty labels (`SIMULATION` / `SANDBOX` / `LIVE`), run the backend/frontend/owner-console verification gates before opening a PR, and never commit `.env` files, databases, credentials, or personal user data.
- **License:** No open-source license has been selected or added yet (`LICENSE` intentionally omitted pending repository owner decision). All rights are reserved by the repository owner until an explicit license is published.
