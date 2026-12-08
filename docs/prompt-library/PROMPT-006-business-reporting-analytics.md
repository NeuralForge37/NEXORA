# PROMPT-006 — Deterministic Business Reporting & Audited Exports

- **Unique ID:** `PROMPT-006`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Business teams need standardized, repeatable sales and operational reports with clear metric formulas and safe, audited CSV exports without misleading AI/ML claims.
- **Intended Users & Scenarios:** Operations managers, auditors, and executives reviewing pipeline weighting, lead conversion by source, account value, and assignee task completion.
- **Required Technologies & Prerequisites:** Existing CRM, Operations, Data Management CSV sanitizer, Audit Trail, and RBAC foundation.
- **Required Access & Permissions:** `reports:read` (view reports), `reports:export` (export CSV).

## Standalone Model-Independent Implementation Prompt (English)

```text
You are implementing a reusable Business Reporting & Analytics module in an existing multi-tenant FastAPI + React application.

1. INSPECT FIRST: Review existing CRM/Operations models, dashboard date validators, CSV formula-injection sanitizer, RBAC permissions, and audit logger.

2. SCOPE:
- Implement five tenant- and workspace-scoped reports with validated date-range filters (max 365 days):
  1) sales-pipeline (grouped by stage: deal count, total_value, weighted_value = amount * probability / 100, avg probability),
  2) lead-conversion (totals by status and source, conversion_rate_pct = null when 0 leads),
  3) accounts (companies with aggregated contact counts and opportunity values without N+1 loops),
  4) task-performance (grouped by assignee: total, completed, overdue, completion_rate_pct),
  5) operational-summary (combined CRM + Operations metrics extensible for future AI narrative insights).
- Include explicit metric_definitions and unavailable_metrics on every report (honestly noting that predictive ML forecasting is not implemented).
- Implement GET /reports/{report_key}/export gated by reports:export, returning formula-injection-sanitized CSV and recording an immutable REPORT_EXPORTED audit event.

3. SECURITY & TESTING:
- Enforce tenant isolation, date-range bounds (422 on inverted or >365-day ranges), and RBAC separation between reports:read and reports:export.
- Add automated tests verifying mathematical accuracy (including Decimal weighted pipeline), invalid date rejection, formula-safe CSV export, audit logging, and cross-tenant isolation.
```

## Türkçe Kullanım Açıklaması
Satış pipeline, lead dönüşüm, müşteri hesapları, görev performansı ve operasyon özeti raporlarını belirgin matematiksel formüller ve güvenli/denetimli CSV dışa aktarımıyla üretmek için kullanılır. Yapılmamış tahminsel ML/AI iddialarından kaçınmayı zorunlu kılar.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `backend/tests/test_dashboard_and_reports.py` (weighted pipeline `17500.25` exact Decimal check, all 5 reports, 422 date validation, CSV export) and `backend/tests/test_stage3_e2e_integration.py`.
- **Known Limitations:** Deterministic historical reporting only (no predictive ML or AI narrative insights yet; extensible hook prepared for Stage 4). Verified locally on SQLite.
