# NEXORA Reusable Prompt Library (`docs/prompt-library/`)

This directory holds reusable, model-independent engineering task-prompt specifications backed **only** by capabilities actually implemented and verified in NEXORA.

> **Verification Policy:** No prompt specification is marked `Verified` unless its underlying backend/frontend implementation and automated tests have actually executed and passed. All Stage 3 specifications below are **Verified on SQLite (`sqlite+aiosqlite`) + Vitest/Vite build**; live PostgreSQL 16 runtime verification remains CI-configured and pending execution on a PostgreSQL host.

| ID | Title | Verification Status | Primary Evidence |
|---|---|---|---|
| [PROMPT-001](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-001-crm-management.md) | Tenant-Isolated CRM Management | **Verified (SQLite + Frontend Build)** | `test_crm.py`, `test_stage3_e2e_integration.py` |
| [PROMPT-002](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-002-sales-pipeline.md) | Controlled Sales Pipeline & Lead Conversion | **Verified (SQLite + Frontend Build)** | `test_crm.py`, `test_stage3_e2e_integration.py` |
| [PROMPT-003](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-003-business-operations-workflows.md) | Business Operations & Task Workflows | **Verified (SQLite + Frontend Build)** | `test_operations.py`, `test_stage3_e2e_integration.py` |
| [PROMPT-004](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-004-data-import-export-security.md) | Safe Transactional CSV Import & Formula-Safe Export | **Verified (SQLite + Frontend Build)** | `test_data_management.py`, `test_stage3_e2e_integration.py` |
| [PROMPT-005](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-005-executive-dashboard.md) | Real-Data Executive Dashboard | **Verified (SQLite + Frontend Build)** | `test_dashboard_and_reports.py`, `stage3Business.test.ts` |
| [PROMPT-006](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/prompt-library/PROMPT-006-business-reporting-analytics.md) | Deterministic Business Reporting & Audited Exports | **Verified (SQLite + Frontend Build)** | `test_dashboard_and_reports.py`, `test_stage3_e2e_integration.py` |
