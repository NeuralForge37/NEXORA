# PROMPT-015 — MCP Tool Risk Governance, Policy Engine & Single-Use Bound Approvals

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_mcp_security_and_policy.py`, `test_stage5_e2e_acceptance.py`)
- **Applies To:** NEXORA Module 9 (`backend/app/modules/mcp_gateway/{policy,service}.py`, `backend/app/modules/agents/tools.py`)

---

## 1. Purpose
Enforce a centralized 6-tier risk classification and authorization policy engine (`ALLOW`, `DENY`, `REQUIRE_APPROVAL`) paired with single-use, argument-hashed, schema-bound, expiring human approval records and Agent Engine allowlist integration.

## 2. Inputs & Variables
- `{{risk_class}}`: `READ_ONLY` | `LOW_RISK_WRITE` | `SENSITIVE_WRITE` | `DESTRUCTIVE` | `EXTERNAL_COMMUNICATION` | `FINANCIAL_OR_HIGH_IMPACT`
- `{{approval_ttl_minutes}}`: default 30 minutes
- `{{agent_allowed_tools}}`: explicit `mcp::<server_slug>::<tool_name>` allowlist per agent

## 3. Complete Implementation Prompt (Model-Agnostic)
> Inspect existing RBAC, AgentToolExecutor, and AuditService before implementing. Build a centralized `MCPPolicyEngine` returning `ALLOW`, `DENY`, or `REQUIRE_APPROVAL` based on authenticated user, organization/workspace scope, server approval status, tool enabled state, schema revalidation state, caller RBAC permissions, and 6 risk classes: `READ_ONLY`, `LOW_RISK_WRITE`, `SENSITIVE_WRITE` (`REQUIRE_APPROVAL`), `EXTERNAL_COMMUNICATION` (`REQUIRE_APPROVAL`), `DESTRUCTIVE` (`DENY` by default), and `FINANCIAL_OR_HIGH_IMPACT` (`DENY` — no autonomous financial execution). For `REQUIRE_APPROVAL`, create a single-use `MCPApprovalRequest` bound via SHA-256 to exact tool, server, org, workspace, canonical arguments, and `schema_fingerprint` with an expiration TTL. Reject argument tampering, replay of consumed approvals, expired approvals, schema drift, and callers whose permissions were revoked before execution. Integrate approved MCP tools into `AgentToolExecutor` only via explicit agent allowlists so agents cannot register/approve servers, escalate privileges, or bypass approvals.

## 4. Backup, Rollback & Verification Steps
- **Rollback:** Revoke tool enablement or disable the MCP server immediately; pending approvals expire automatically after TTL.
- **Verification:** Run `pytest tests/test_mcp_security_and_policy.py -v` (verifies all 6 risk classes, tampering, replay, expiry, permission revocation, and agent allowlist isolation).

## 5. Honest Limitations
- Full multi-stage enterprise approval workflow queues (escalation chains, multi-approver quorum) belong to Stage 8 (Module 16 — Human Approval Center); Stage 5 enforces strict single-use bound approvals and blocks financial/destructive execution safely.

## 6. Türkçe Kullanım Rehberi
1. **Tool Registry** sekmesinde her aracın 6 risk sınıfından (`READ_ONLY` → `FINANCIAL_OR_HIGH_IMPACT`) hangisinde olduğunu denetleyin.
2. `SENSITIVE_WRITE` ve `EXTERNAL_COMMUNICATION` araçları çağrıldığında yürütme durur ve **Bound Approval Request** oluşur.
3. Onay yalnızca birebir aynı argümanlar, aynı şema parmak izi ve süre dolmadan tek sefer kullanılabilir; argüman değiştirme veya tekrar kullanım (replay) 403 ile reddedilir.
4. `DESTRUCTIVE` ve `FINANCIAL_OR_HIGH_IMPACT` araçları Aşama 5 politikası gereği varsayılan olarak blokludur.
