# PROMPT-005 — Real-Data Executive Dashboard

- **Unique ID:** `PROMPT-005`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Leadership dashboards frequently rely on hardcoded sample numbers, slow N+1 loops, or misleading comparisons when historical data is absent.
- **Intended Users & Scenarios:** Executives, tenant admins, and operations managers monitoring live accounts, sales pipeline value, deal outcomes, overdue tasks, and team workload.
- **Required Technologies & Prerequisites:** Existing CRM, Operations, Workspace, and Auth/RBAC tables; SQLAlchemy aggregate queries; React SPA.
- **Required Access & Permissions:** `dashboard:read`.

## Standalone Model-Independent Implementation Prompt (English)

```text
You are building a real-data Executive Dashboard API and React UI inside an existing multi-tenant CRM + Operations platform.

1. INSPECT FIRST: Inspect existing CRM, Operations, Workspace, RBAC, and frontend design-system files before implementing.

2. DATA ACCURACY & PERFORMANCE RULES:
- Compute every KPI from real authorized SQL aggregate queries (COUNT, SUM, CASE, GROUP BY) scoped strictly by organization_id and optional workspace_id / date_from / date_to (validated: date_from <= date_to, span <= 365 days). Avoid N+1 queries.
- Include active/total accounts, active contacts, new/qualified leads, open opportunities and Decimal pipeline value, won/lost counts & values, win rate (null when zero closed deals), open/completed/overdue/unassigned tasks, assignee workload breakdown, and merged recent CRM+Ops activities.
- Handle empty states and unavailable comparisons honestly: return period_comparison.available = false with a clear reason whenever no explicit date window or prior historical records exist. NEVER hardcode sample values.
- Return explicit metric_definitions alongside the summary payload.

3. SECURITY & TESTING:
- Enforce dashboard:read RBAC and strict cross-tenant isolation.
- Provide tests verifying empty-state honesty, exact SQL aggregate accuracy against inserted records, date validation errors, cross-tenant zero-leakage, and frontend empty/loading/error handling.
```

## Türkçe Kullanım Açıklaması
Sabit/sahte örnek sayılar yerine doğrudan yetkili veritabanı sorgularıyla çalışan bir Yönetici Paneli (Executive Dashboard) geliştirmek için kullanılır. Boş durumları ve geçmiş dönem verisinin olmadığı durumları dürüstçe raporlar.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `backend/tests/test_dashboard_and_reports.py`, `backend/tests/test_stage3_e2e_integration.py`, `frontend/src/__tests__/stage3Business.test.ts`.
- **Known Limitations:** Real-time SQL aggregation without a materialized warehouse; suitable for small-to-mid tenant volumes and verified locally on SQLite.
