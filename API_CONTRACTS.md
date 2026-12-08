# API_CONTRACTS.md — NEXORA API Sözleşmeleri

## 1. Genel Kurallar ve Sürümleme

- **Temel Önek (Base Path):** `/api/v1`
- **İçerik Türü:** `application/json; charset=utf-8` (dosya yüklemede `multipart/form-data`).
- **Zaman Formatı:** ISO 8601 UTC (`2026-12-08T08:30:00Z`).
- **Kimlik Doğrulama Şemaları:**
  - `Authorization: Bearer <access_jwt>` (kullanıcı oturumları)
  - `X-API-Key: nxr_live_...` (servis-servis entegrasyonları; sunucuda SHA-256 hash olarak saklanır)
  - `X-Nexora-Signature-256` / `X-Hub-Signature-256` (gelen webhook HMAC-SHA256 doğrulaması)
- **Tenant İzolasyonu:** `tenant_id` JWT token içindeki doğrulanmış talepten çözülür. Çoklu tenant üyeliği olan kullanıcılar için opsiyonel `X-Tenant-ID` başlığı yalnızca kullanıcının gerçekten üye olduğu tenant ile eşleşirse kabul edilir.

---

## 2. Standart Yanıt Zarfı ve RFC 7807 Hata Formatı

### Başarılı Yanıt Zarfı
```json
{
  "data": {},
  "meta": {
    "request_id": "req_01J...",
    "execution_mode": "SIMULATION",
    "timestamp": "2026-12-08T08:30:00Z"
  }
}
```
Liste uç noktalarında `meta.pagination` (`page`, `page_size`, `total_items`, `total_pages`) eklenir.

### Hata Yanıtı (`application/problem+json` — RFC 7807)
```json
{
  "type": "https://nexora.local/errors/forbidden",
  "title": "Insufficient permissions",
  "status": 403,
  "detail": "Role 'VIEWER' does not hold permission 'mcp:execute'.",
  "instance": "/api/v1/mcp/tools/execute",
  "correlation_id": "req_01J..."
}
```
> **Güvenlik Kuralı:** Üretim ve test yanıtlarında Python stack trace, SQL sorgusu, dosya yolu veya sır bilgisi asla döndürülmez.

---

## 3. Ortak Başlıklar ve İdempotency

- **İstek İzleme:** Her yanıtta `X-Request-ID` döndürülür.
- **Rate Limiting:** `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` ve 429 durumunda `Retry-After`.
- **İdempotency:** Durum değiştiren kritik uç noktalarda (`POST /workflows/{id}/runs`, `POST /approvals/{id}/decide`, `POST /webhooks/...`) `Idempotency-Key` başlığı desteklenir.

---

## 4. 27 Modül API Uç Nokta Kataloğu (`/api/v1`)

| Modül # | Modül | Temel Endpointler | Minimum İzin |
|---|---|---|---|
| 1 | Executive Dashboard | `GET /dashboard/summary` *(Aşama 3 canlı)* | `dashboard:read` |
| 2 | CRM Management | `CRUD /crm/companies`, `/crm/contacts`, `/crm/leads` + `/convert`, `/crm/opportunities` + `/stage`, `/crm/pipeline`, `/crm/activities` *(Aşama 3 canlı)* | `crm:read` / `crm:write` / `crm:archive` |
| 3 | Business Operations | `GET/POST /ops/workflows`, `/ops/projects`, `CRUD /ops/tasks`, `POST /ops/tasks/{id}/transition`, `/assign`, `/comments`, `GET /notifications` *(Aşama 3 canlı)* | `ops:read` / `ops:write` / `ops:assign` / `ops:manage` |
| 4 | Workspace Management | `GET/POST /workspaces`, `PATCH /workspaces/{id}`, `GET/POST/DELETE /workspaces/{id}/members`, `GET /activities` *(Aşama 2 canlı)* | `workspaces:read` / `workspaces:write` / `workspaces:manage` |
| 5 | AI Agent Engine | `CRUD /agents`, `POST /agents/{id}/run`, `GET /agents/runs/{run_id}`, `POST /agents/multi-run` | `agents:run` |
| 6 | RAG Knowledge System | `POST /rag/documents/upload`, `GET /rag/documents`, `POST /rag/query` | `rag:read` / `rag:write` |
| 7 | Prompt Engineering Studio | `CRUD /prompts`, `POST /prompts/{id}/versions`, `POST /prompts/{id}/promote` | `prompts:manage` |
| 8 | AI Evaluation & Testing | `CRUD /evals/datasets`, `POST /evals/runs`, `GET /evals/runs/{id}` | `evals:run` |
| 9 | MCP Gateway | `CRUD /mcp/servers`, `GET /mcp/tools`, `POST /mcp/tools/{id}/execute` | `mcp:execute` |
| 10 | Workflow Automation | `CRUD /workflows`, `POST /workflows/{id}/trigger`, `GET /workflows/runs/{id}` | `workflows:run` |
| 11 | WhatsApp Business Hub | `POST /webhooks/whatsapp`, `GET /whatsapp/conversations`, `POST /whatsapp/send` | `whatsapp:send` |
| 12 | Voice AI System | `POST /voice/sessions`, `POST /voice/sessions/{id}/turn`, `GET /voice/sessions/{id}` | `voice:use` |
| 13 | API & Webhook Hub | `CRUD /api-keys`, `CRUD /webhooks/endpoints`, `GET /webhooks/deliveries` | `webhooks:manage` |
| 14 | Auth & RBAC | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `CRUD /rbac/roles` | Açık / `rbac:manage` |
| 15 | Secrets Vault | `GET /vault/secrets`, `POST /vault/secrets`, `DELETE /vault/secrets/{id}` (değer asla GET ile dönmez) | `vault:manage` |
| 16 | Human Approval Center | `GET /approvals`, `POST /approvals/{id}/decide` | `approvals:decide` |
| 17 | Reliability & Error Handling | `GET /reliability/errors`, `GET /reliability/dlq`, `POST /reliability/dlq/{id}/retry` | `ops:admin` |
| 18 | Audit Trail & Logging | `GET /audit/logs`, `GET /audit/verify-chain` | `audit:read` |
| 19 | Data Management | `POST /data/import/preview`, `POST /data/import/commit`, `GET /data/export/{entity_type}`, `GET /data/jobs` *(Aşama 3 canlı)* | `data:import` / `data:export` |
| 20 | Notification Center | `GET /notifications`, `POST /notifications/{id}/read`, `PUT /notifications/preferences` | `notifications:read` |
| 21 | Monitoring & Observability | `GET /health/live`, `GET /health/ready`, `GET /observability/metrics` | Açık (health) / `obs:read` |
| 22 | Security Testing Center | `POST /security/scans/run`, `GET /security/findings` | `security:test` |
| 23 | Deployment & Environment | `GET /system/environment`, `PUT /system/feature-flags` | `system:admin` |
| 24 | Documentation & Onboarding | `GET /docs-hub/articles`, `GET/PATCH /onboarding/checklist` | `docs:read` |
| 25 | Business Reporting & Analytics | `GET /reports/{report_key}`, `GET /reports/{report_key}/export` (`sales-pipeline`, `lead-conversion`, `accounts`, `task-performance`, `operational-summary`) *(Aşama 3 canlı)* | `reports:read` / `reports:export` |
| 26 | AI Adoption & Training | `GET /training/modules`, `POST /training/progress` | `training:read` |
| 27 | Integration Marketplace | `GET /marketplace/connectors`, `POST /marketplace/connectors/{id}/configure`, `POST /marketplace/connectors/{id}/test` | `integrations:manage` |

---

## 5. OpenAPI & Postman Senkronizasyonu

- FastAPI otomatik **OpenAPI 3.1** şeması (`/openapi.json`) tek doğruluk kaynağıdır.
- Aşama 2'den itibaren her yeni endpoint grubu eklendiğinde `postman/` altındaki Postman koleksiyonu ve ortam dosyaları güncellenir; API Contract testleri şemayla uyumu doğrular.


---

## Aşama 4 AI Core API Endpointleri (`/api/v1`)

- **AI Agent Engine & Multi-Agent (`/api/v1/agents`):** `GET /tools/catalog`, `GET/POST /agents`, `GET /agents/{id}`, `POST /agents/{id}/run`, `GET /agents/executions`, `POST /agents/multi-run`, `GET /agents/multi-runs`.
- **RAG Knowledge System (`/api/v1/rag`):** `GET/POST /rag/documents`, `GET/DELETE /rag/documents/{id}`, `POST /rag/documents/{id}/reindex`, `POST /rag/query`, `POST /rag/answer`.
- **Prompt Engineering Studio (`/api/v1/prompts`):** `GET/POST /prompts`, `GET /prompts/{id}`, `POST /prompts/{id}/versions`, `PATCH /prompts/{id}/versions/{v}`, `POST /prompts/{id}/versions/{v}/publish`, `POST /prompts/{id}/render`, `GET /prompts/{id}/compare`, `POST /prompts/{id}/test`.
- **AI Evaluation & Testing (`/api/v1/evals`):** `GET/POST /evals/datasets`, `POST /evals/datasets/{id}/cases`, `GET/POST /evals/runs`, `GET /evals/runs/{id}`, `GET /evals/compare`.
- **Hata & Dürüstlük Sözleşmesi:** Eksik `GEMINI_API_KEY` ile `gemini` çağrısı `HTTP 422` (`ProviderConfigurationError`) döner; asla sessizce `simulation` moduna düşmez.


---

## Aşama 5 MCP Gateway API Endpointleri (`/api/v1/mcp`)

- **Sunucu Yaşam Döngüsü:** `GET/POST /mcp/servers`, `GET/PATCH /mcp/servers/{id}`, `POST /mcp/servers/{id}/submit-review`, `POST /mcp/servers/{id}/approve`, `POST /mcp/servers/{id}/reject`, `POST /mcp/servers/{id}/disable`, `POST /mcp/servers/{id}/discover`.
- **Araç & Politika Yönetimi:** `GET /mcp/tools`, `PATCH /mcp/tools/{tool_id}/policy`, `POST /mcp/tools/{tool_id}/execute`.
- **Bağlı Onaylar & Geçmiş:** `GET /mcp/approvals`, `POST /mcp/approvals/{approval_id}/decide`, `GET /mcp/executions`.
- **Dışa Açık MCP Sunucusu (`LOCAL_ONLY`):** `GET /mcp/exposures`, `PUT /mcp/exposures/{capability_key}`.


---

## Aşama 6 Workflow, API/Webhook Hub & Marketplace Endpointleri (`/api/v1`)

- **Workflow Automation (`/api/v1/workflows`):** `GET /actions/catalog`, `GET/POST /workflows`, `GET /workflows/{id}`, `POST /workflows/{id}/versions`, `PATCH /workflows/{id}/versions/{v}`, `GET /workflows/{id}/versions/{v}/validate`, `POST /workflows/{id}/versions/{v}/publish`, `POST /workflows/{id}/disable`, `POST /workflows/{id}/execute`, `GET /workflows/runs`, `POST /workflows/runs/{run_id}/cancel`, `GET /workflows/approvals`, `POST /workflows/approvals/{id}/decide`.
- **API & Webhook Hub (`/api/v1/integrations`):** `GET/POST /connectors`, `POST /connectors/{id}/disable`, `POST /connectors/{id}/execute`, `GET/POST /webhooks`, `GET /webhooks/deliveries`, `POST /webhooks/{id}/dispatch`, `POST /webhooks/in/{webhook_id}` (HMAC-SHA256 + `Idempotency-Key`).
- **Marketplace & Providers (`/api/v1/marketplace`):** `GET /catalog`, `GET/POST /providers`, `POST /providers/{id}/approve`, `POST /providers/{id}/disable`, `POST /providers/{id}/health`, `POST /providers/{id}/trigger`.

---

## Aşama 7 Uç Noktaları (`/api/v1/whatsapp`, `/api/v1/voice`, `/api/v1/notifications`)

- **WhatsApp Business Hub (`/api/v1/whatsapp`):** `GET/POST /accounts`, `GET/POST /templates`, `GET/POST /consents`, `GET /conversations`, `POST /conversations/{id}/handoff`, `GET /messages`, `POST /messages/send`, `POST /messages/{id}/approve`, `POST /messages/{id}/reject`, `POST /messages/{id}/retry`, `POST /simulate/inbound`, `GET /webhooks/{account_id}` (Meta `hub.challenge` doğrulama), `POST /webhooks/{account_id}` (Meta `X-Hub-Signature-256` HMAC olay alımı).
- **Voice AI & Telephony (`/api/v1/voice`):** `GET/POST /sessions`, `GET /sessions/{id}`, `POST /sessions/{id}/consent`, `POST /sessions/{id}/transcribe-audio` (multipart yerel ses yükleme), `POST /sessions/{id}/turn`, `POST /sessions/{id}/approve-crm-activity`, `POST /sessions/{id}/handoff`, `POST /sessions/{id}/complete`.
- **Notification Center (`/api/v1/notifications`):** `GET ""`, `POST /dispatch`, `POST /{id}/read`, `POST /read-all`, `GET/PUT /preferences`, `GET /deliveries`, `POST /deliveries/{id}/retry`.

---

## Aşama 8 Uç Noktaları (`/api/v1/approvals`, `/api/v1/security-testing`, `/api/v1/reliability-lab`)

- **Unified Human Approval Center (`/api/v1/approvals`):** `GET ""` (kuyruk & durum sayıları), `POST ""`, `POST /sweep-expired`, `GET /{id}`, `POST /{id}/decide`, `POST /{id}/consume`, `POST /{id}/cancel`, `POST /{id}/escalate`, `POST /{id}/retry-execution`.
- **Security Testing Center (`/api/v1/security-testing`):** `GET /categories`, `GET /runs`, `POST /runs`, `GET /runs/{id}`.
- **NEXORA AI Reliability Lab RL-1 (`/api/v1/reliability-lab`):** `GET/POST /suites`, `GET/POST /runs`, `GET /runs/{id}`, `GET /runs/{id}/report`, `POST /compare`.

### Aşama 9 Uç Noktaları
- **Reliability & Error Handling Center (`/api/v1/reliability`):** `GET /overview`, `GET /errors`, `GET /circuit-breakers`, `POST /circuit-breakers/{dependency_key}/reset`, `GET /dlq`, `POST /dlq/{job_id}/retry`, `POST /dlq/{job_id}/discard`, `POST /simulate-policy`.
- **Monitoring & Observability (`/api/v1/observability`):** `GET /summary`, `GET /endpoints`, `GET /ai-usage`, `GET/POST /pricing`.
- **NEXORA AI Reliability Lab RL-2 (`/api/v1/reliability-lab`):** `GET /trends`, `metrics_json` + `release_recommendation` (`PROMOTE`/`HOLD_REVIEW`/`BLOCK_RELEASE`) ve `POST /compare` içinde `latency_p95_delta_ms`, `token_delta`, `cost_delta_usd`.
- **Dashboard & Business Reporting Entegrasyonu:** `GET /api/v1/dashboard/summary` (`reliability_and_ai` + `metric_provenance`), `GET /api/v1/reports/reliability-and-ai` ve `GET /api/v1/reports/reliability-and-ai/export`.

### Aşama 10 Uç Noktaları & CLI
- **NEXORA AI Reliability Lab RL-3 (`/api/v1/reliability-lab`):** `GET /release-gate` (tüm yerleşik RL-1/RL-2/RL-3 paketlerinin birleşik sürüm kapısı özeti, çalıştırılmayan paketler için dürüst `NOT_TESTED` / `INCOMPLETE_NOT_TESTED` kararı ve SHA-256 kanıt bağlantıları), `TENANT_ISOLATION` ve `MULTI_MODULE_E2E` kategorileri ile yerleşik `rl3-e2e-security-and-release-gate` paketi.
- **Hardened CLI (`nexora-reliability-lab` / `python -m app.modules.reliability_lab.cli`):** `list-suites`, `run`, `compare` alt komutları; katı argüman ve yol geçişi (`..`) doğrulaması, RBAC rol kapısı, yalnızca çevrimdışı `SIMULATION` izni ve öngörülebilir çıkış kodları (`0=OK/PROMOTE`, `1=GATE_FAILED`, `2=USAGE_ERROR`, `3=UNAUTHORIZED`).
