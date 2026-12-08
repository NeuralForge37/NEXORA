# PROMPT-023 — Honest Integration Marketplace & Provider Adapter Architecture

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_marketplace_and_adapters.py`, `stage6Automation.test.ts`)
- **Business Problem Solved:** Give business leaders a clear catalog of implemented integrations, generic connectors, and planned vendor adapters without misleading "connected" badges or false vendor claims.
- **When to Use It:** When designing a multi-tenant integration marketplace that must honestly separate generic REST/webhook support from vendor-specific OAuth integrations.
- **Required Environment & Permissions:** `marketplace:read`, `integrations:register`, `integrations:approve`, `integrations:disable`.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect existing platform connectors, webhooks, MCP servers, and capability catalogs before adding a marketplace layer. Build a searchable, category-filterable Integration Marketplace API (`GET /api/v1/marketplace/catalog`) covering CRM, ERP, Automation platforms, Email, Messaging, Documents and storage, Productivity, Databases, AI providers, MCP tools, and Custom REST APIs. Every catalog entry must disclose business problem, `integration_kind` (`BUILT_IN_MODULE`, `GENERIC_REST_API`, `WEBHOOK_INTEGRATION`, `AUTOMATION_PLATFORM_ADAPTER`, `PROTOCOL_GATEWAY`, or `VENDOR_SPECIFIC_PLANNED`), authentication method, required RBAC permissions, risk class, supported environments, real tenant-scoped connection status derived from DB counts, limitations, and pricing caveats. Never mark Salesforce, HubSpot, Microsoft 365, Google Workspace, Slack, or WhatsApp as connected merely because a generic REST connector exists. Verify catalog completeness and honest `PLANNED`/`NOT_IMPLEMENTED` labels in backend and frontend tests.

## Security, Privacy, Backup & Rollback
- **Rollback:** Catalog is read-only metadata derived from live tenant counts; provider connections can be disabled individually without data loss.
- **Verification Evidence:** `test_marketplace_and_adapters.py`, `stage6Automation.test.ts`.
- **Known Limitations:** Vendor-specific OAuth 2.0 integrations (Google Workspace, Microsoft 365, WhatsApp Cloud API, Slack) are scheduled for Stage 7.

## Türkçe Kullanım Rehberi
1. `/marketplace` ekranından kategori veya arama kutusuyla iş ihtiyacınıza uygun entegrasyonları inceleyin.
2. `IMPLEMENTED` / `IMPLEMENTED_ADAPTER` ile `PLANNED` (`NOT_IMPLEMENTED`) etiketleri arasındaki farkı takip edin; sahte bağlı hesap gösterilmez.
3. Genel REST API bağlayıcısı, özel bir SAP/Salesforce OAuth entegrasyonu olarak sunulmaz.
