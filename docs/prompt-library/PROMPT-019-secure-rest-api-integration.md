# PROMPT-019 — Secure REST API Connector & Outbound HTTP Hardening

- **Verification Status:** `PARTIAL` — Vault-backed API Key/Bearer auth, SSRF/DNS-rebinding/private-IP/metadata blocking, unsafe scheme & query-secret rejection, redirect blocking, TLS verification, method/path allowlists, size/timeout caps, and local mock endpoint execution are **VERIFIED** (`test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`). Live external SaaS vendor endpoints and OAuth 2.0 remain **PENDING** owner credentials.
- **Business Problem Solved:** Connect workflows to existing company REST APIs safely without introducing SSRF vulnerabilities, credential leaks, or uncontrolled outbound proxy abuse.
- **When to Use It:** Whenever integrating an application with external or internal enterprise REST APIs.
- **Required Environment & Permissions:** `connectors:read`, `connectors:write`, `connectors:disable`; AES-256-GCM Secrets Vault for credentials; explicit `CONNECTOR_ALLOWED_HOSTS`.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect the company's existing Secrets Vault, RBAC, HTTP client libraries, and network policy before implementing. Build a tenant-isolated REST API Connector Registry (`api_connectors`) supporting `NONE`, `API_KEY_VAULT`, and `BEARER_VAULT` authentication (do not invent partial OAuth 2.0 placeholders). Never store credentials in plaintext configuration, never return secrets in API responses, and reject secrets in URL query strings. Enforce HTTPS for LIVE endpoints, explicit hostname allowlists, request-time DNS resolution blocking loopback/private/link-local/cloud-metadata IPs (`127.0.0.0/8`, `10/8`, `172.16/12`, `192.168/16`, `169.254.169.254`, `::1`), `verify=True` TLS, disabled blind redirects with destination re-validation, HTTP method allowlists, endpoint glob patterns without `..` traversal, connect/read timeouts, and hard response byte limits. Redact sensitive keys in logged responses and record every outbound call in AuditService. Test SSRF, DNS rebinding, redirect blocking, oversized responses, timeouts, disallowed methods, and Vault auth injection deterministically with controlled local mock transports.

## Security, Privacy, Backup & Rollback
- **Rollback:** Disable any connector immediately via `POST /api/v1/integrations/connectors/{id}/disable` or remove host from `CONNECTOR_ALLOWED_HOSTS`.
- **Verification Evidence:** `test_integrations_and_webhooks.py`, `test_stage6_e2e_acceptance.py`.
- **Known Limitations:** Generic REST connector is NOT equivalent to a vendor-specific Salesforce, HubSpot, or Microsoft 365 OAuth integration.

## Türkçe Kullanım Rehberi
1. Önce hedef API anahtarını Secrets Vault'a kaydedin; düz metin anahtarı asla URL veya bağlantı ayarlarına yazmayın.
2. `/integrations` ekranında izinli HTTP metotlarını (`GET`, `POST`) ve yol desenlerini (`/orders/*`) dar tutarak bağlayıcıyı kaydedin.
3. Uzak canlı bağlantılar için `HTTPS` ve `CONNECTOR_ALLOWED_HOSTS` izin listesi zorunludur.
