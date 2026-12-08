# PROMPT-008 — Permission-Aware AI Agent Engine & Tool Execution Security

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_agents.py`, `test_stage4_e2e_acceptance.py`)
- **Applies To:** NEXORA Module 5 (`backend/app/modules/agents/{models,tools,service,router}.py`, `frontend/src/modules/agents/AgentsPage.tsx`)

---

## 1. Purpose
Build a multi-tenant AI Agent Engine where every tool call is validated against a safe static registry, the agent's allowlist, the caller's RBAC permissions, Pydantic parameter schemas, byte-size caps, timeouts, round/tool-call limits, and Human-in-the-Loop approval gates.

## 2. Inputs & Variables
- `{{agent_name}}`, `{{role_type}}` (`GENERAL` | `COORDINATOR` | `SPECIALIST`)
- `{{allowed_tools}}`: subset of safe registered tools (`crm_search_companies`, `ops_list_tasks`, `rag_search_knowledge`, `ops_create_followup_task`)
- `{{max_rounds}}` (1–10), `{{max_tool_calls}}` (0–20), `{{timeout_seconds}}` (1–120)

## 3. Non-Negotiable Guardrails
1. **Prohibited tools:** Never register arbitrary shell, Python `eval`/`exec`, unrestricted filesystem, or unrestricted HTTP fetch tools.
2. **Consequential write actions:** Tools marked `requires_human_approval=True` must halt execution with `BLOCKED_APPROVAL_REQUIRED` and log an `APPROVAL_GATE` step + audit trail entry.
3. **Bounded execution:** Wrap the execution loop in `asyncio.wait_for(..., timeout=agent.timeout_seconds)` and enforce `max_rounds` and `max_tool_calls`.
4. **Secret redaction:** Redact token/key patterns before storing step summaries or execution logs.

## 4. Reusable Implementation Prompt
> Implement a tenant-isolated AI Agent Engine in FastAPI + SQLAlchemy 2.x with tables `ai_agents`, `agent_executions`, and `agent_execution_steps`. Create an `AgentToolExecutor` backed by a strict allowlisted registry of Pydantic-validated domain tools. Enforce caller RBAC, input/output byte caps, per-tool timeouts, agent-level `max_rounds`, `max_tool_calls`, and overall timeout. For tools flagged `requires_human_approval=True`, block execution cleanly with status `BLOCKED_APPROVAL_REQUIRED`. Persist redacted step traces and hash-chained audit logs for every execution.

## 5. Verification Checklist
- [x] Unregistered tool denied at agent creation and runtime (`test_agents.py`)
- [x] Invalid tool parameters rejected cleanly (`test_agents.py`)
- [x] Sensitive write tool blocked with `BLOCKED_APPROVAL_REQUIRED` (`test_agents.py`)
- [x] `max_tool_calls`, `max_rounds`, and `TIMED_OUT` guardrails verified (`test_agents.py`)
- [x] Cross-tenant agent access returns 404 (`test_agents.py`)

## 6. Known Limitations
- Full interactive approval queue resolution (approve/resume pending tool execution) is scheduled for Stage 8 (Module 16 — Human Approval Center).

## 7. Türkçe Kullanım Rehberi
1. `/agents` ekranından veya `POST /api/v1/agents` ile ajan oluştururken yalnızca güvenli kayıtlı araçları (`allowed_tools`) seçin.
2. Yazma etkili araçlar (ör. `ops_create_followup_task`) çağrıldığında ajan otomatik olarak `BLOCKED_APPROVAL_REQUIRED` durumuna geçer ve Audit Trail'e kaydedilir.
3. Her koşunun adım adım izini (`LLM_CALL`, `TOOL_CALL`, `APPROVAL_GATE`, `GUARDRAIL`) "Recent Agent Executions" panelinden inceleyin.
