# PROMPT-012 — Controlled Multi-Agent Operations (Workflow 5)

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_agents.py`, `test_stage4_e2e_acceptance.py`)
- **Applies To:** NEXORA Workflow 5 (`backend/app/modules/agents/multi_agent.py`, `frontend/src/modules/agents/AgentsPage.tsx`)

---

## 1. Purpose
Coordinate a single `COORDINATOR` agent delegating bounded subtasks to 1–3 `SPECIALIST` agents with strict delegation caps, structured specialist reports, synthesized final evidence/limitations, and automatic blocking of destructive or consequential actions for human approval.

## 2. Inputs & Variables
- `{{coordinator_agent_id}}`: agent with `role_type="COORDINATOR"`
- `{{specialist_agent_ids}}`: 1–3 agents with `role_type="SPECIALIST"`
- `{{task_input}}`: bounded operational request
- `{{max_delegations}}`: hard cap (1–3)

## 3. Non-Negotiable Guardrails
1. **No open-ended autonomous loops:** Coordinator cannot delegate to itself, specialists cannot spawn recursive sub-agents, and total delegations are hard-capped at `min(max_delegations, 3)`.
2. **Pre-flight & runtime approval blocking:** Requests involving destructive data actions, production changes, financial transactions, or external customer messaging are blocked before delegation (`status="BLOCKED_APPROVAL_REQUIRED"`, `delegations_used=0`). If a specialist triggers an approval-gated tool, the overall run bubbles up `BLOCKED_APPROVAL_REQUIRED`.
3. **Structured synthesis:** Every run persists `{result, evidence, limitations, blocked_actions, specialist_executions}` in `multi_agent_runs` and records a hash-chained audit event.

## 4. Reusable Implementation Prompt
> Implement Workflow 5 (`MultiAgentService` + `multi_agent_runs` table) orchestrating a `COORDINATOR` agent and bounded `SPECIALIST` agents. Validate agent roles and tenant ownership, pre-screen task inputs for sensitive/destructive intents (blocking with `BLOCKED_APPROVAL_REQUIRED`), enforce `max_delegations` (1–3), run each specialist with `specialist_report` structured output, bubble up any specialist approval gates, synthesize a structured final output with evidence and limitations, and write audit records.

## 5. Verification Checklist
- [x] Coordinator delegates cleanly to bounded specialists and synthesizes structured output (`test_stage4_e2e_acceptance.py`)
- [x] Destructive / external-messaging task blocked with `BLOCKED_APPROVAL_REQUIRED` and `delegations_used=0` (`test_agents.py`, `test_stage4_e2e_acceptance.py`)
- [x] Audit trail records every multi-agent execution and approval block (`test_stage4_e2e_acceptance.py`)

## 6. Known Limitations
- Multi-agent runs execute sequentially within the request lifecycle to remain lightweight on 8 GB RAM; asynchronous background orchestration and interactive approval resumption are planned for Stages 6 & 8.

## 7. Türkçe Kullanım Rehberi
1. `/agents` sayfasında 1 adet `COORDINATOR` ve en az 1 adet `SPECIALIST` ajan oluşturun.
2. "Workflow 5: Controlled Multi-Agent Operations" bölümünden koordinatörü, uzmanları ve maksimum delegasyon limitini (1–3) seçip görevi çalıştırın.
3. Yıkıcı, üretim değiştirici, finansal veya harici müşteri mesajı içeren talepler otomatik olarak insan onayı için bloklanır (`BLOCKED_APPROVAL_REQUIRED`).
