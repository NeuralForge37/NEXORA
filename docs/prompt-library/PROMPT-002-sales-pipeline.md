# PROMPT-002 — Controlled Sales Pipeline & Atomic Lead Conversion

- **Unique ID:** `PROMPT-002`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Uncontrolled deal stage edits, floating-point currency rounding bugs, and manual copy-paste during lead-to-deal handoff distort sales revenue reporting.
- **Intended Users & Scenarios:** Sales representatives and revenue leaders tracking deal value, probability, close dates, and converting qualified leads into opportunities.
- **Required Technologies & Prerequisites:** Existing CRM entities (`crm_companies`, `crm_contacts`, `crm_leads`), `Decimal` / `Numeric(14,2)` database storage, transactional SQLAlchemy sessions, Audit Trail.
- **Required Access & Permissions:** `crm:read`, `crm:write`, `crm:archive`.

## Standalone Model-Independent Implementation Prompt (English)

```text
You are adding a Controlled Sales Pipeline and Atomic Lead Conversion workflow to an existing multi-tenant CRM module.

1. INSPECT FIRST: Read the existing CRM models, schemas, RBAC permissions, audit service, and frontend CRM screens before making changes. Preserve existing tables and contracts.

2. BUSINESS LOGIC:
- Model sales opportunities with Decimal monetary amounts (Numeric(14, 2)), ISO 4217 3-letter currency code, win probability (0-100), expected_close_date, owner_user_id, and explicit stage/status enums.
- Enforce an explicit pipeline transition state machine (e.g., PROSPECTING -> QUALIFICATION/CLOSED_LOST, QUALIFICATION -> PROPOSAL/CLOSED_LOST, PROPOSAL -> NEGOTIATION/CLOSED_WON/CLOSED_LOST, NEGOTIATION -> CLOSED_WON/CLOSED_LOST). Reject invalid jumps or edits to archived/closed deals with 409 Conflict.
- Implement POST /leads/{id}/convert inside one atomic DB transaction that creates or reuses the Company and Contact, creates the initial Opportunity, logs an activity entry, marks the Lead CONVERTED, and writes an audit event.

3. SECURITY & DATA PROTECTION:
- Enforce tenant isolation on all opportunity and linked company/contact references.
- Enforce RBAC (crm:read/write/archive) and record stage changes and conversions in the immutable audit log.

4. ROLLBACK & APPROVAL REQUIREMENTS:
- Wrap multi-entity lead conversion in a single transaction so any failure rolls back completely. Require explicit owner approval before any live billing or external CRM sync.

5. TESTING & DELIVERABLES:
- Provide pipeline summary aggregation API, stage transition endpoint, UI pipeline board with valid next-stage actions, and tests verifying valid/invalid transitions, Decimal accuracy, atomic conversion, re-conversion rejection (409), RBAC, and cross-tenant denial.
```

## Türkçe Kullanım Açıklaması
Satış fırsatlarını kontrollü aşama geçişleriyle yönetmek ve bir müşteri adayını (lead) tek atomik işlemde şirket + kişi + fırsata dönüştürmek için kullanılır. Parasal değerlerde `float` yerine `Decimal` kullanılmasını ve geçersiz aşama atlamalarının engellenmesini zorunlu kılar.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `test_crm_crud_duplicates_lead_conversion_pipeline_and_audit` (QUALIFICATION→CLOSED_WON direct jump rejected 409; full valid transition path to CLOSED_WON; re-conversion rejected 409; Decimal `24500.50` exact formatting) and `test_stage3_e2e_integration.py`.
- **Known Limitations:** Multi-currency FX conversion is not included; amounts are stored with explicit 3-letter currency codes. Verified locally on SQLite.
