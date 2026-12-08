# Capability Catalog Architecture (`docs/architecture/CAPABILITY_CATALOG.md`)

## 1. Product Principle

Non-technical business users should never have to learn internal plumbing (`n8n`, `MCP`, `pgvector`, `RAG`, `OAuth PKCE`, or webhook HMAC rules) before understanding what NEXORA can automate for their business.

The **Capability Catalog** (`GET /api/v1/capabilities` + `CapabilitiesPage.tsx`) acts as the unified business-facing layer over NEXORA's 27 technical modules.

---

## 2. Capability Contract

Every capability entry exposes:
- `key` & `title`: Business-outcome name (e.g., *AI Customer Support Assistant*, *Company Document Intelligence*).
- `category`: Business domain (*Customer Experience*, *Knowledge & Research*, *Revenue Operations*, *Messaging*, *Operations*, *Analytics & Compliance*).
- `business_problem`: Plain-language explanation of the business problem solved.
- `prerequisites`: Live organization-scoped checks (e.g., active workspace present, required credential configured in Secrets Vault).
- `required_permissions`: RBAC permissions needed to operate the capability.
- `required_integrations`: Human-readable service names.
- `supported_modes` & `active_mode`: Explicit `SIMULATION` / `SANDBOX` / `LIVE` badge so the user always knows whether real external actions are active.
- `technical_details`: Collapsed by default behind an opt-in disclosure for engineers/administrators (lists underlying NEXORA modules, adapters, and protocols).

---

## 3. How Later Stages Plug Into the Catalog

- **Stage 3 (CRM & Ops):** Transitions *CRM & Lead Follow-Up Automation* prerequisites to active CRM pipeline checks.
- **Stage 4 (AI Core & RAG):** Activates *AI Customer Support* and *Company Document Intelligence* actions directly from capability cards.
- **Stage 5–7 (MCP, Automations, WhatsApp, Voice):** Connects live workflow triggers, WhatsApp sandbox/live onboarding, and HITL approval policies without changing the user-facing navigation model.
