# Stage 3 Business Management User & API Guide

## 1. CRM Management (Module 2)
- **Entities:** `crm_companies`, `crm_contacts`, `crm_leads`, `crm_opportunities` (`Decimal` amounts), `crm_activities`.
- **Duplicate Protection:** Active companies reject duplicate normalized name/domain (`409`); active contacts and open leads reject duplicate normalized emails (`409`).
- **Lead Conversion (`POST /api/v1/crm/leads/{id}/convert`):** Atomically creates or reuses Company + Contact + Opportunity (`QUALIFICATION`) + Activity + Audit event.
- **Controlled Pipeline Transitions (`POST /api/v1/crm/opportunities/{id}/stage`):**
  - `PROSPECTING` → `QUALIFICATION` | `CLOSED_LOST`
  - `QUALIFICATION` → `PROPOSAL` | `CLOSED_LOST`
  - `PROPOSAL` → `NEGOTIATION` | `CLOSED_WON` | `CLOSED_LOST`
  - `NEGOTIATION` → `CLOSED_WON` | `CLOSED_LOST`
  - Closed/archived opportunities cannot transition (`409`).

## 2. Business Operations Management (Module 3)
- **Entities:** `ops_workflows`, `ops_projects`, `ops_tasks` (with `parent_task_id` subtasks), `ops_task_comments`, `ops_task_activities`, `ops_notification_events`.
- **Default Controlled Workflow:** `TODO → IN_PROGRESS / BLOCKED / CANCELLED`, `IN_PROGRESS → IN_REVIEW / BLOCKED / DONE / CANCELLED`, `IN_REVIEW → IN_PROGRESS / DONE / BLOCKED`, `BLOCKED → IN_PROGRESS / CANCELLED`, `DONE → IN_PROGRESS`.
- **Overdue Detection:** Computed against UTC `due_at` for non-`DONE`, non-`CANCELLED` tasks.
- **Notifications:** Assignment and status changes record internal events with `delivery_mode="SIMULATION_INTERNAL"` and `external_delivered=False` until Stage 7 external messaging providers are configured.

## 3. Safe CSV Data Import & Export (Module 19)
- **Validation Limits:** UTF-8 `.csv` only, max **2 MB**, max **2,000 rows** per import; blocks path traversal (`..`, `/`, `\`), null bytes, and executable/archive/PDF magic bytes (`MZ`, `PK`, `%PDF`).
- **Transactional Rollback:** With `transactional=true`, any row validation error (or duplicate under `ERROR` strategy) aborts inserts cleanly and logs a `ROLLED_BACK` `DataImportJob`. Existing records are never silently overwritten.
- **CSV Formula Injection Defense:** Exported cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r` (even after leading spaces) are prefixed with `'`.

## 4. Dashboard Metric Definitions & Reporting Rules (Modules 1 & 25)
- **Pipeline Value:** `SUM(amount)` of non-archived `OPEN` opportunities in organization/workspace/date scope.
- **Weighted Pipeline Value:** `SUM(amount * probability / 100)` grouped by stage.
- **Win Rate (%):** `won / (won + lost) * 100`; returns `null` when zero closed deals exist (never fabricated).
- **Period Comparison:** Shown only when both `date_from` and `date_to` are supplied (span ≤ 365 days) and prior-period records exist; otherwise returns `available: false` with reason.
- **Honest Scope:** No predictive ML forecasting or AI narrative generation exists in Stage 3 (explicitly listed in `unavailable_metrics`).

## 5. RBAC Permissions Summary
- **Read-only (`VIEWER`, `AUDITOR`):** `crm:read`, `ops:read`, `dashboard:read`, `reports:read`.
- **Operators (`AGENT_OPERATOR`, `AI_ENGINEER`):** Add `ops:write` (and `crm:write` for `AGENT_OPERATOR`); denied `crm:archive`, `ops:assign`, `data:import`, `data:export`, `reports:export`.
- **Managers & Admins (`OPS_MANAGER`, `TENANT_ADMIN`, `SUPER_ADMIN`):** Full CRM, Operations, Import/Export, Dashboard, and Reporting permissions.
