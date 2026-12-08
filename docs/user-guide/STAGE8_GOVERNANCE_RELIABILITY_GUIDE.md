# Stage 8 User & Governance Guide — Approvals, Security Testing & AI Reliability Lab (RL-1)

This guide covers the three governance and reliability modules delivered in **Stage 8**:

1. **Module 16 — Unified Human Approval Center** (`/approvals`, `/api/v1/approvals/...`)
2. **Module 22 — Internal Security Testing Center** (`/security-testing`, `/api/v1/security-testing/...`)
3. **Module 28 — NEXORA AI Reliability Lab (RL-1)** (`/reliability-lab`, `/api/v1/reliability-lab/...`)

---

## 1. Unified Human Approval Center (Module 16)

- Mirrors pending human approvals from **MCP Gateway**, **Workflows**, **WhatsApp Business Hub**, **Voice CRM Activities**, and **Manual High-Risk Operations** into a single tenant-isolated queue.
- **Safety Controls:**
  - `PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`, `CANCELLED`, and `CONSUMED` lifecycle states with immutable `unified_approval_events` history and hash-chained `AuditService` logging.
  - Self-approval prevention (`prevent_self_approval=true` blocks requesters with `403 Forbidden`).
  - SHA-256 payload binding (`POST /api/v1/approvals/{id}/consume`) blocks modified arguments (`403`) and replay (`409`).
  - Escalation (`POST /api/v1/approvals/{id}/escalate`) notifies the escalated reviewer via Module 20 Notification Center.
  - Expiration sweep (`POST /api/v1/approvals/sweep-expired`) marks overdue requests `EXPIRED`.
  - Bounded callback retry (`POST /api/v1/approvals/{id}/retry-execution`) recovers failed downstream dispatches safely.

---

## 2. Internal Security Testing Center (Module 22)

- Executes controlled internal checks exclusively against isolated local test data and NEXORA's real validators across 10 categories: RBAC Matrix, Cross-Tenant/IDOR, SSRF Validation, Prompt Injection Resistance, Unauthorized Tool Execution, File Upload Validation, Webhook HMAC & Replay, PII & Secret Redaction, Approval Bypass & Replay, and Audit Chain Integrity.
- Unselected categories are honestly recorded as `NOT_TESTED` (`executed=false`) and never reported as `PASS`.
- Never contacts external websites or third-party infrastructure (`SECURITY_TESTING_ALLOW_EXTERNAL_TARGETS=false`).

---

## 3. NEXORA AI Reliability Lab — RL-1 (Module 28)

- Protocol-isolated evaluation runner (`ReliabilityTargetBundle`) separated cleanly into `protocols.py`, `targets.py`, `fixtures.py`, `evaluators.py`, and `reporting.py`.
- Ships built-in deterministic offline suites (`rl1-security-and-safety`, `rl1-groundedness-and-reliability`) and supports custom declarative suites (zero arbitrary code execution).
- Generates redacted JSON + Markdown evidence reports with SHA-256 `report_sha256` and supports baseline-vs-candidate regression comparison (`POST /api/v1/reliability-lab/compare`).
- All RL-1 runs execute in offline `SIMULATION` (`SIMULATION_BASED`) mode without paid APIs.
