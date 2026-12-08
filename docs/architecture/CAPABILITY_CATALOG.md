# Capability Catalog Architecture (`docs/architecture/CAPABILITY_CATALOG.md`)

## 1. Product Principle

Non-technical business users should never have to learn internal plumbing (`n8n`, `MCP`, `pgvector`, `RAG`, `OAuth PKCE`, or webhook HMAC rules) before understanding what NEXORA can automate for their business.

The **Capability Catalog** (`GET /api/v1/capabilities` + `CapabilitiesPage.tsx`) provides a unified business-facing discovery layer over NEXORA's 27 technical modules.

---

## 2. Capability Contract

Every capability exposes:
- `key`, `title`, `category`: Plain-language business identity.
- `business_problem` & `expected_outcome`: Clear value description.
- `prerequisites`: Live tenant-scoped database checks (active workspace, recorded accounts/opportunities/tasks, vault credentials).
- `required_permissions` & `configuration_requirements`: RBAC and setup needs.
- `availability_state` & `supported_modes`: Honest `LIVE`, `SANDBOX`, or `SIMULATION` badge.
- `limitations`: Transparent disclosure of scope boundaries.
- `route_path`: Direct navigation button when `LIVE`.
- `technical_details`: Collapsed by default behind an opt-in admin toggle.

---

## 3. Current Availability Matrix (Stage 3)

| Capability | State | Underlying Module(s) | Route |
|---|---|---|---|
| **CRM Management** | `LIVE` | Module 2, Module 18 | `/crm` |
| **Sales Pipeline & Lead Conversion** | `LIVE` | Module 2 | `/crm` |
| **Business Operations & Workflows** | `LIVE` | Module 3 | `/operations` |
| **Task, Subtask & Workload Management** | `LIVE` | Module 3 | `/operations` |
| **Safe CSV Data Import & Export** | `LIVE` | Module 19 | `/data` |
| **Executive Dashboard** | `LIVE` | Module 1, Module 18 | `/dashboard` |
| **Business Reporting & Analytics** | `LIVE` | Module 25 | `/reports` |
| **AI Customer Support Assistant** | `SIMULATION` (Planned Stage 4/7) | Module 5, Module 16 | — |
| **Company Document Intelligence** | `SIMULATION` (Planned Stage 4) | Module 6 | — |
| **WhatsApp Business AI Channel** | `SIMULATION` (Planned Stage 7) | Module 11, Module 18 | — |
