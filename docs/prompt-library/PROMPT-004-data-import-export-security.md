# PROMPT-004 — Safe Transactional CSV Import & Formula-Safe Export

- **Unique ID:** `PROMPT-004`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Unvalidated CSV imports corrupt business tables or silently overwrite data, while naive CSV exports expose users to spreadsheet formula injection (CSV/DDE attacks).
- **Intended Users & Scenarios:** Operations managers and tenant administrators importing customer/task lists and exporting tenant data safely.
- **Required Technologies & Prerequisites:** Python stdlib `csv`, FastAPI `UploadFile` (`python-multipart`), SQLAlchemy transactional sessions, RBAC, Audit Trail.
- **Required Access & Permissions:** `data:import`, `data:export`.

## Standalone Model-Independent Implementation Prompt (English)

```text
You are implementing a secure CSV Data Import & Export module for an existing multi-tenant business platform without introducing heavy data-processing frameworks.

1. INSPECT FIRST: Review existing CRM/Operations models, RBAC permissions, audit logger, and file upload limits before making changes.

2. SECURITY & VALIDATION REQUIREMENTS:
- Reject path traversal filenames (.., /, \, null bytes) and non-.csv files.
- Never trust filenames or MIME headers alone: inspect raw upload bytes to block null bytes and binary magic headers (MZ, PK\x03\x04, %PDF, ELF, PNG/JPEG), enforce UTF-8 decoding, and apply configurable size (e.g., 2 MB) and row (e.g., 2,000) caps.
- Provide a read-only preview endpoint supporting optional JSON column mapping and duplicate detection (SKIP vs ERROR) before committing.
- Support transactional import commit: when transactional=true and any row fails validation or duplicate rules, roll back all business writes atomically and persist a ROLLED_BACK import job record with row-level error summaries. Never silently overwrite existing business records.
- Neutralize CSV formula injection on export by prefixing any cell beginning with =, +, -, @, \t, or \r (ignoring leading spaces) with a single quote (').
- Enforce data:import / data:export RBAC, strict tenant isolation, capped export row limits, and audit events for every import/export.

3. ROLLBACK & APPROVAL:
- Require explicit preview confirmation in UI before commit; never perform silent bulk overwrites or cross-tenant exports.

4. TESTING & DELIVERABLES:
- Deliver csv_security validators, preview/commit/export endpoints, import/export job history UI, and security tests for path traversal, fake EXE uploads, transactional rollback, duplicate SKIP/ERROR, formula-injection export neutralization, and RBAC denial.
```

## Türkçe Kullanım Açıklaması
CRM veya operasyon verilerini güvenli biçimde CSV ile içe ve dışa aktarmak için kullanılır. Dosya içeriğini magic-byte düzeyinde denetler, hatalı satırda tüm işlemi geri alır (transactional rollback) ve dışa aktarılan dosyalarda Excel formül enjeksiyonunu (`=`, `+`, `-`, `@`) etkisiz hale getirir.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `backend/tests/test_data_management.py` (`test_csv_formula_injection_sanitizer_neutralizes_dangerous_prefixes`, `test_csv_upload_security_preview_transactional_rollback_and_formula_safe_export`) and `test_stage3_e2e_integration.py`.
- **Known Limitations:** Supports UTF-8 `.csv` up to 2 MB / 2,000 rows per batch; `.xlsx` spreadsheets are intentionally excluded. Verified locally on SQLite.
