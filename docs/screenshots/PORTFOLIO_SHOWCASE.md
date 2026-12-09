# NEXORA — Product Visual Showcase & Portfolio Guide

All screenshots in [`docs/screenshots/`](./) were captured directly from the live NEXORA web application (React 19 + TypeScript + Vite SPA backed by the FastAPI + SQLAlchemy 2.x backend on an isolated SQLite database) using **100% synthetic, PII-free demo data** (*Apex Industrial Robotics* / *Aurora Quantum Logistics* / *Solstice Aerospace*). Zero API keys, personal data, real customer accounts, or secret configurations appear in any image.

---

## Screen-by-Screen Module Mapping

| # | Screenshot File | Route | Module(s) Demonstrated | Key Capabilities Visible |
|---|---|---|---|---|
| 1 | [`01_executive_dashboard.png`](./01_executive_dashboard.png) | `/dashboard` | **Module 1 (Executive Dashboard)**, **Module 21 (Observability)**, **Module 25 (Analytics)** | Live database-computed CRM KPIs, open pipeline value, operational task workload, Operational Reliability & AI Telemetry with explicit `MEASURED`/`CALCULATED`/`ESTIMATED` provenance, and recent activity feed. |
| 2 | [`02_crm_sales_pipeline.png`](./02_crm_sales_pipeline.png) | `/crm` | **Module 2 (CRM Management)** | Multi-workspace customer companies (*Aurora Quantum Logistics*, *Solstice Aerospace*, *Nordic Precision Robotics*, *Helios Energy Grid*), contacts, leads, Decimal revenue pipeline, and activity timeline. |
| 3 | [`03_ai_agents_inspector.png`](./03_ai_agents_inspector.png) | `/agents` | **Module 5 (AI Agent Engine & Multi-Agent Operations)** | Bounded AI agent registry, allowed-tool scoping, Live Execution & Tool-Call Inspector displaying round counts, tool invocations, `PASS (COMPLETED)` vs `BLOCKED_APPROVAL_REQUIRED` badges, and step-by-step traces. |
| 4 | [`04_workflow_automation.png`](./04_workflow_automation.png) | `/workflows` | **Module 10 (Workflow Automation Center)** | Versioned, cycle-checked multi-step workflows (*High-Value Account Triage & Approval*), deterministic branching without arbitrary code execution, published versions, and step-level run traces. |
| 5 | [`05_rag_knowledge_base.png`](./05_rag_knowledge_base.png) | `/knowledge` | **Module 6 (RAG Knowledge System)** | Tenant- and workspace-isolated document store (*Warehouse Safety Rulebook SOP-042*, *Enterprise AI Governance Policy POL-009*), chunking status, vector search, and citation-backed grounded Q&A. |
| 6 | [`06_mcp_gateway_governance.png`](./06_mcp_gateway_governance.png) | `/mcp` | **Module 9 (MCP Gateway & Outbound MCP Server)** | Official Python MCP SDK (`mcp==2.3.0`) server lifecycle (`LOCAL_IN_MEMORY_TEST`), 6-tier risk policy governance, schema-drift revalidation, and `LOCAL_ONLY` read-only capability exposure. |
| 7 | [`07_ai_reliability_lab_release_gate.png`](./07_ai_reliability_lab_release_gate.png) | `/reliability-lab` | **Module 28 (NEXORA AI Reliability Lab — RL-1/RL-2/RL-3 & Live Gate)** | Unified **Release Gate Summary** strictly separating Offline `SIMULATION` Gate (`PROMOTE`, 4/4 required suites) from the optional `LIVE` Gemini Function Calling Gate (`LIVE-01–LIVE-07`), SHA-256 evidence artifacts, historical runs, and regression comparison. |
| 8 | [`08_security_testing_center.png`](./08_security_testing_center.png) | `/security-testing` | **Module 22 (Internal Security Testing Center)** | Controlled 10-category internal security verification suite (RBAC, Cross-Tenant IDOR, SSRF, Prompt Injection, Tool Allowlist, File/CSV Security, Webhook HMAC, PII Redaction, Approval Replay, Audit Integrity) with honest `NOT_TESTED` classification. |
| 9 | [`09_audit_trail_hash_chain.png`](./09_audit_trail_hash_chain.png) | `/audit` | **Module 18 (Audit Trail & Logging)** | Append-only, secret-redacted, SHA-256 hash-chained operational & security ledger with live **Verify Hash Chain** integrity confirmation banner. |
| 10 | [`10_human_approval_center.png`](./10_human_approval_center.png) | `/approvals` | **Module 16 (Unified Human Approval Center)** | Centralized Human-in-the-Loop (HITL) queue covering high-risk CRM exports, workflows, MCP tools, WhatsApp, and Voice CRM logs — enforcing self-approval blocking, SHA-256 payload binding, TTL expiry, and SLA escalation. |
| 11 | [`11_system_settings_en.png`](./11_system_settings_en.png) | `/settings` | **Module 14 (Auth/RBAC)**, **Module 23 (Deployment & Environment)** | Account profile, persistent TR/EN Interface Language selector, RBAC organization team roster, and live **System Information & Local Runtime** diagnostics (version, build, API address, local port, backend health, DB connectivity, active AI provider). |
| 12 | [`12_system_settings_tr.png`](./12_system_settings_tr.png) | `/settings` | **Centralized Localization (TR/EN)** + **Module 23** | Identical Settings & Navigation Shell switched live to **Türkçe (TR)** — demonstrating persistent centralized localization across menus, headers, diagnostics, and status badges without redesigning the UI. |

---

## Licensing Strategy Options (Decision Reserved for Project Owner)

> **Important:** Per project governance rules, **no `LICENSE` file has been created** and no license has been selected automatically. Because NEXORA is currently kept private locally (no public push), the project owner can choose the strategy that best aligns with commercial and portfolio goals:

| Option | License Type | Portfolio / GitHub Impact | Commercial & IP Impact | Recommended When |
|---|---|---|---|---|
| **A. Proprietary / All Rights Reserved (Private Repo)** *(Default if no LICENSE)* | Closed-source proprietary | Recruiters/clients see screenshots, architecture docs, and live demo; source code stays private. | Maximum commercial protection for SaaS/enterprise pilot licensing; zero competitor cloning risk. | You plan to commercialize NEXORA as a SaaS or enterprise product immediately. |
| **B. Dual Licensing / Source-Available (e.g., BSL 1.1 or Elastic License 2.0)** | Source-available with commercial SaaS restriction | Publicly inspectable source code on GitHub proves engineering depth to technical reviewers. | Others can read/evaluate code, but cannot host competing commercial NEXORA SaaS; converts to open-source after a change date (BSL) if desired. | You want public code credibility **and** protection against commercial copycats. |
| **C. Apache-2.0 (Permissive Open Source + Patent Grant)** | OSI Open Source | Maximum community adoption, stars, enterprise trust, and portfolio visibility. | Anyone (including competitors) can self-host or resell modified versions commercially; includes explicit patent protection. | Your goal is open-core adoption, consulting/enterprise support revenue, or an open portfolio showcase. |
| **D. AGPL-3.0 (Strong Copyleft) + Commercial License** | OSI Copyleft + Dual Commercial | Public GitHub showcase while forcing network SaaS forks to open-source their modifications. | Enterprise customers who want closed modifications must buy a commercial license from you; some enterprises avoid AGPL dependencies. | You want open-core distribution with strong SaaS-fork protection and paid enterprise licensing. |

### Third-Party Dependency Compatibility Check
- NEXORA's core runtime dependencies use permissive open-source licenses (`FastAPI`/MIT, `React`/MIT, `SQLAlchemy`/MIT, `Pydantic`/MIT, `google-genai`/Apache-2.0, `mcp`/MIT, `lucide-react`/ISC).
- External `n8n` is integrated strictly as an **external** API/webhook engine (never embedded or redistributed), maintaining full compliance with n8n's Sustainable Use License (SUL).
- **Next Step:** Once the project owner selects Option A, B, C, or D, add the chosen `LICENSE` file and update `README.md` before any public GitHub push.
