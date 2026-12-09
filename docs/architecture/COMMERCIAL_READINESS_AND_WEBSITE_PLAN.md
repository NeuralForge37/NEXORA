# NEXORA — Commercial Readiness Assessment & Website Design Plan

> **Honesty & Scope Notice:** This assessment is strictly grounded in verified code, database schemas, and test evidence in `C:\Users\Duygunur Çaycı\Desktop\NEXORA`. No domain, hosting, billing integration, subscription, or paid design credits have been purchased or activated.

---

## 1. Commercial Pilot Readiness Assessment

| Pillar | Current Verified State | Commercial Pilot Readiness | Gaps to Close Before Paid GA |
|---|---|---|---|
| **SaaS Tenant & User Management** | Multi-tenant `organizations`, `workspaces`, `users`, `organization_memberships`, 7-role RBAC (`SUPER_ADMIN`..`VIEWER`), Argon2id, JWT refresh rotation/replay defense, org switching, member provisioning. | **Pilot-Ready (Core)** | Self-serve email invitation links, password reset flow, MFA/TOTP & SSO (SAML/OIDC), organization suspension/offboarding UI. |
| **Subscription & Usage Quota Infrastructure** | AI token tracking + model pricing registry (`observability/pricing.py`), WhatsApp/API rate limits (`InMemorySlidingWindowLimiter`), per-agent `max_rounds`/`max_tool_calls`. | **NOT IMPLEMENTED (Billing/Plans)** | No `plans`, `subscriptions`, `entitlements`, hard tenant monthly token/run/seat quotas, or Stripe/Iyzico billing webhooks. |
| **Admin Panel & System Diagnostics** | `SettingsPage` (`/settings`) with TR/EN language preference, RBAC team roster, live System Info (version, build, API URL, local port, DB status, active AI provider), plus `/workspaces`, `/vault`, `/audit`, `/security-testing`, `/reliability`, `/observability`, `/reliability-lab`. | **Pilot-Ready (Org Admin)** | Dedicated cross-tenant `SUPER_ADMIN` console (tenant directory, usage overview, feature flag toggles, global announcement banner). |
| **Setup, Deployment & Upgrade Experience** | Automated Alembic migrations (`0001`–`0008`), `.env.example` aligned with `config.py`, fail-fast staging/prod secret validation, GitHub Actions CI (SQLite + PostgreSQL 16/pgvector). | **Partial (Local Verified)** | `infra/` currently has `README.md` only (no production `Dockerfile` / `docker-compose.yml`), no automated one-click installer or backup/restore runbook tested on PostgreSQL 16 + Redis. |
| **Security & Data Isolation** | Verified `organization_id` & `workspace_id` scoping, `X-Organization-ID` spoof rejection (`403`), AES-256-GCM Secrets Vault, SHA-256 hash-chained Audit Trail, SSRF/DNS-rebinding guards, CSV formula neutralization, HITL self-approval block & SHA-256 payload binding, `extra="forbid"` tool args, zero Bandit findings. | **Strong (Pilot-Ready)** | Distributed Redis rate limiting (current limiter is single-process in-memory), external penetration test, online CVE audit (`pip-audit`/`npm audit`), production TLS/WAF & secret rotation runbook. |
| **Customer Pilot Demo Scenario** | Fully runnable end-to-end with synthetic PII-free data on local SQLite + optional live Gemini (`gemini-3.5-flash-lite` verified LIVE-01–LIVE-07). | **Ready Today** | Pre-packaged one-command synthetic demo seeder (`seed_pilot_demo.py`) for repeatable 15-minute executive demos. |
| **Live External Integrations** | Gemini API (`LIVE` verified); WhatsApp Cloud API, Voice AI, MCP Remote, n8n/Make/Zapier, PostgreSQL 16 are implemented with adapters/contracts and verified in `SIMULATION`/`LOCAL` (not live external runtime). | **Transparent & Honest** | See Section 3 below for exact live onboarding prerequisites per channel. |
| **Marketing Website vs Product Separation** | Currently single React SPA (`/` redirects to `/dashboard` behind `ProtectedRoute`, `/login`, `/register`). No separate public marketing site. | **Planned (Section 4)** | Keep public marketing site (`nexora.example`) strictly decoupled from authenticated SaaS app (`app.nexora.example`). |

---

## 2. Recommended 15-Minute Customer Pilot Demo Script (Zero PII)

1. **Executive Control Tower (`/dashboard` + `/settings`):** Show live KPIs, TR/EN instant language switch, and live System Information (version, DB health, active AI provider, honest mode badge).
2. **CRM & Operations Foundation (`/crm`, `/operations`):** Show synthetic account (*Aurora Quantum Logistics*), open deal pipeline, and controlled task status transitions.
3. **Knowledge Grounding (`/knowledge`):** Query uploaded SOP (*Warehouse Safety Rule 42*) and inspect chunk citations + prompt-injection boundary tagging.
4. **Governed AI Agent & Live Tool Calling (`/agents`):** Run a bounded agent calling `crm_search_companies` and `ops_list_tasks`, inspecting round-by-round steps, token counts, and structured JSON output; then trigger `ops_create_followup_task` to demonstrate **BLOCKED_APPROVAL_REQUIRED** (zero silent writes!).
5. **Human-in-the-Loop & Audit Proof (`/approvals`, `/audit`):** Inspect pending approval queue (SHA-256 payload binding, self-approval blocked) and verify the tamper-evident SHA-256 Audit Trail hash chain (`valid: true`).
6. **AI Reliability Lab & Security Center (`/reliability-lab`, `/security-testing`):** Show Release Gate Summary separating offline `SIMULATION` (RL-1/RL-2/RL-3) from optional `LIVE` Gemini verification, with SHA-256 evidence artifacts.

---

## 3. Live External Integration Onboarding Requirements

| Integration | Current Verified Level | Prerequisites for Customer Pilot `SANDBOX` / `LIVE` |
|---|---|---|
| **Google Gemini (`google-genai`)** | `LIVE_VERIFIED` (`gemini-3.5-flash-lite`, LIVE-01–LIVE-07) | Paid/Enterprise Gemini API key (or Vertex AI) before processing any real customer PII; configure `GEMINI_API_KEY` + model pricing in `/observability`. |
| **PostgreSQL 16 + `pgvector`** | Implemented + CI workflow configured (`NOT_TESTED` locally) | Managed PostgreSQL 16 with `pgvector` extension enabled, TLS connection string, Alembic `upgrade head`, automated daily backups. |
| **WhatsApp Business Cloud API** | `TESTED` in `SIMULATION` (`NOT_TESTED` live Meta) | Verified Meta Business Portfolio, WABA ID, Phone Number ID, permanent System User token + App Secret + Verify Token stored in Vault, public HTTPS webhook endpoint, `WHATSAPP_EXTERNAL_ENABLED=true`. |
| **Voice AI & Telephony** | `TESTED` in `SIMULATION` only (`NOT_TESTED` PSTN/STT/TTS) | Implement concrete vendor adapters for `STTProvider`, `TTSProvider`, and `TelephonyProvider` (e.g., Twilio/Vonage + Whisper/Deepgram/Google Cloud Speech), legal call-recording consent flow, `VOICE_EXTERNAL_TELEPHONY_ENABLED=true`. |
| **MCP Gateway (Remote)** | `TESTED` locally (`LOCAL_IN_MEMORY_TEST` + `LOCAL_ONLY` outbound) | HTTPS remote MCP servers explicitly allowlisted in `MCP_REMOTE_ALLOWED_HOSTS`, Vault Bearer/OAuth credentials, per-tool schema approval; remote outbound MCP requires OAuth 2.1/mTLS caller auth before disabling `LOCAL_ONLY`. |
| **n8n / Make / Zapier** | `TESTED` in `SIMULATION` (`NOT_TESTED` external cloud) | Customer-owned n8n (self-hosted SUL or Cloud), Make, or Zapier accounts, Vault API tokens, `CONNECTOR_ALLOWED_HOSTS` allowlist, `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=true`. |
| **Google Workspace / Slack / ERP** | Listed honestly as `PLANNED` in Marketplace (`NOT IMPLEMENTED`) | Requires dedicated OAuth 2.0 PKCE + token refresh lifecycle and vendor-specific adapters before offering natively. |

---

## 4. Public Website vs Post-Login Product Architecture & Design Plan (Google Stitch / Figma Make Ready)

### 4.1 Domain & Architecture Separation
- **Public Marketing Site (`https://nexora.<domain>`):** Static/SSR marketing site (Astro/Next.js or static Vite build on CDN). Zero access to tenant DB, JWT tokens, or Secrets Vault. Bilingual (`TR` / `EN`).
- **Authenticated SaaS Application (`https://app.nexora.<domain>`):** The existing NEXORA React SPA + FastAPI backend. Entry via **Sign In** (`/login`) or **Request Pilot / Create Organization** (`/register`).
- **Documentation Portal (`https://docs.nexora.<domain>`):** Generated from `docs/` (Developer Guide, Integration Guides, Security Architecture, API Reference).

### 4.2 Screen-by-Screen Blueprint for Google Stitch / Figma Make

> Design tokens to keep brand continuity with the existing NEXORA app: Slate-900 sidebar/headers (`#0f172a`), Clean Surface White (`#ffffff`), Subtle Slate Background (`#f8fafc`), Primary Trust Blue (`#2563eb`), Honest Status Badges (`LIVE` Emerald `#16a34a`, `SANDBOX` Blue `#2563eb`, `SIMULATION` Amber `#d97706`).

| Screen # | Page / Route | Core Goal | Key Sections & Visual Components | Real NEXORA Proof Assets to Embed |
|---|---|---|---|---|
| **1** | **Home / Landing (`/`)** | Explain NEXORA's differentiation in 10 seconds: *Governed AI Automation — Not Reckless Agents*. | Hero with headline + TR/EN toggle + primary CTA ("Book Pilot Demo" / "View Architecture"); 3-pillar value strip (Business Ops + Governed AI + Security/Reliability Lab); Interactive 4-layer platform architecture diagram; Real Dashboard screenshot showcase; Honest "Zero Fake Integrations" trust banner; Footer with Security, Docs, Pilot CTA. | `docs/screenshots/01_dashboard.png`, `03_agents_inspector.png` |
| **2** | **Platform & Modules (`/platform`)** | Let CTOs & Ops Leaders explore all 28 modules without jargon overload. | Tabbed explorer across 4 suites: Business Operations (CRM/Tasks/BI), AI Intelligence (Agents/RAG/Prompts/Evals), Automation & Channels (Workflows/MCP/Webhooks/WhatsApp/Voice), Trust & Governance (Approvals/Security/Reliability/Observability/AI Reliability Lab). Each tab pairs business outcome + real UI screenshot. | `02_crm_pipeline.png`, `04_workflows.png`, `05_rag_knowledge.png`, `06_mcp_gateway.png` |
| **3** | **AI Reliability Lab & Security (`/security-reliability`)** | Win enterprise security & compliance sign-off. | Release Gate showcase (`SIMULATION` vs `LIVE` separation); 6-tier MCP Tool Risk Matrix graphic; Human-in-the-Loop SHA-256 approval flow diagram; Security checklist (Tenant Isolation, AES-256-GCM Vault, Hash-Chained Audit Trail, SSRF & Prompt-Injection Guards, PII Redaction); Sample SHA-256 evidence report snippet. | `07_reliability_lab.png`, `08_security_center.png`, `09_audit_trail.png`, `10_approvals_center.png` |
| **4** | **Integrations & Transparency (`/integrations`)** | Build trust by honestly distinguishing Built-in, Adapter-Ready, and Planned connectors. | Filterable grid matching NEXORA's live Marketplace (`LIVE`, `LOCAL`, `SIMULATION`, `PLANNED` badges): Gemini `google-genai`, MCP `2.3.0`, REST/HMAC Webhooks, n8n/Make/Zapier, WhatsApp Cloud API, Voice AI; explicit licensing & data-privacy disclosures. | `11_marketplace.png` (optional) / `06_mcp_gateway.png` |
| **5** | **Pilot Program & Pricing Tiers (`/pilot`)** | Convert mid-market & enterprise teams into structured 4-week pilots (no fake checkout yet). | 3 illustrative future tiers (Pilot / Growth / Enterprise Self-Hosted) clearly marked *"Pilot Scoping — Contact for Proposal"*; 4-week pilot timeline (Week 1 Isolated Setup → Week 2 CRM/RAG/Agent Onboarding → Week 3 Security & Reliability Gate → Week 4 Executive Sign-off); Pilot Readiness FAQ. | `11_system_settings.png` |
| **6** | **Live Demo / Contact (`/contact`)** | Capture qualified pilot leads safely. | Short form (Name, Work Email, Company Size, Primary Use Case, Preferred Language TR/EN, Deployment Preference Cloud vs Self-Hosted) + link to Technical Architecture PDF/Docs. | — |
| **7** | **Product Entry Handoff (`/login` → `app.nexora.*`)** | Seamless visual bridge from marketing site to authenticated NEXORA workspace. | Existing bilingual NEXORA Sign In / Create Organization card with matching brand header, status indicator, and TR/EN toggle. | Live `/login` screen |

### 4.3 Copywriting Guidelines (TR & EN)
- **Lead with Governance + Speed:** *"Automate business operations with AI agents you can audit, approve, and prove."* / *"Denetlenebilir, insan onaylı ve güvenilirliği kanıtlanmış AI ajanlarıyla iş operasyonlarınızı otomatikleştirin."*
- **Never Overclaim:** Explicitly state which connectors are production-verified (`Gemini`, `CRM/Ops/RAG/Vault/Audit/Approvals`) vs ready for customer Sandbox onboarding (`WhatsApp Cloud API`, `n8n/Make/Zapier`, `PostgreSQL 16`, `Remote MCP`) vs planned (`Voice PSTN`, `Salesforce/HubSpot/Google Workspace OAuth`).
