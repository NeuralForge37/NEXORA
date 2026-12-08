# PROMPT-001 — Tenant-Isolated CRM Management

- **Unique ID:** `PROMPT-001`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Customer companies, contacts, leads, and follow-up notes are fragmented across unstructured tools without tenant isolation, duplicate protection, or auditability.
- **Intended Users & Scenarios:** Sales managers, account executives, operations teams managing multi-tenant B2B customer directories.
- **Required Technologies & Prerequisites:** FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, React + TypeScript SPA, existing Auth/RBAC, Organization/Workspace context, and Audit Trail foundation.
- **Required Access & Permissions:** `crm:read`, `crm:write`, `crm:archive`; organization membership verified via JWT/session.

## Standalone Model-Independent Implementation Prompt (English)

```text
You are implementing a production-grade, tenant-isolated CRM Management module inside an existing modular monolith (FastAPI + SQLAlchemy 2.x + React/TypeScript).

1. INSPECT FIRST: Before creating or modifying any file, inspect the existing repository structure, database base classes, Alembic migrations, authentication/RBAC layer, organization/workspace tenancy rules, audit logger, and frontend API client. Reuse all existing conventions; never duplicate infrastructure or overwrite working modules.

2. SCOPE: Implement organization- and workspace-scoped Companies, Contacts, Leads, and Activity timelines/notes with search, filtering, sorting, bounded pagination (max 100/page), duplicate detection (company name/domain, contact email, open lead email -> 409 Conflict), and archival (no hard-delete of customer history by default).

3. SECURITY & DATA PROTECTION:
- Enforce organization_id filtering on every SQL query and validate all referenced workspace_id, company_id, contact_id, and owner_user_id records belong to the caller's active organization.
- Enforce centralized RBAC permissions (crm:read, crm:write, crm:archive) on every endpoint.
- Write append-only audit events for create, update, and archive mutations without logging sensitive credentials or unnecessary PII.
- Use parameterized ORM queries only; return RFC 7807 error responses without stack traces.

4. ROLLBACK & APPROVAL REQUIREMENTS:
- Do not run destructive schema drops, live production migrations, or external customer messaging without explicit owner approval.
- Provide reversible Alembic upgrade() and downgrade() migrations and wrap multi-record writes in atomic database transactions.

5. TESTING & DELIVERABLES:
- Deliver models, Alembic migration, service/router layers, React UI tabs (Companies, Contacts, Leads, Activities), and automated tests covering CRUD, duplicates, RBAC denial, cross-tenant IDOR isolation, audit logging, and frontend typecheck/build.
- Run all tests on isolated temporary databases and report exact results honestly.
```

## Türkçe Kullanım Açıklaması
Bu görev prompt'u, mevcut çok kiracılı (multi-tenant) bir uygulamaya şirket, kişi, müşteri adayı (lead) ve aktivite zaman çizelgesi yönetimi eklemek için kullanılır. Prompt'u herhangi bir kodlama ajanına vermeden önce mevcut kimlik doğrulama ve RBAC katmanının hazır olduğundan emin olun; ajan önce mevcut kodu inceleyecek, ardından yalnızca ilgili CRM tablolarını, izin kontrollerini, arayüzü ve testleri ekleyecektir.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `backend/tests/test_crm.py` (CRUD, duplicate 409, RBAC VIEWER 403, cross-tenant IDOR 404), `backend/tests/test_stage3_e2e_integration.py`, `backend/tests/test_migrations.py` (`0002_stage3_business` round-trip), `frontend` `tsc`/`eslint`/`vitest`/`vite build`.
- **Known Limitations:** Verified locally on SQLite (`sqlite+aiosqlite`); PostgreSQL 16 runtime execution is configured in CI only. External email/WhatsApp CRM synchronization is deferred to Stages 6–7.
