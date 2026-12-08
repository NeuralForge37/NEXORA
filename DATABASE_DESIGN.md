# DATABASE_DESIGN.md — NEXORA Veritabanı Tasarımı

## 1. Temel Tasarım Kuralları

1. **Çok Kiracılı (Multi-Tenant) İzolasyon:** Sistem düzeyi tablolar hariç tüm iş tablolarında `tenant_id` (UUID, NOT NULL, FK → `tenants.id`) zorunludur.
2. **Birincil Anahtarlar:** Dağıtık çakışmayı ve tahmin edilebilir ID sızıntısını (IDOR) önlemek için tüm varlıklarda **UUID** kullanılır.
3. **Zaman Damgaları:** Tüm tablolarda UTC tabanlı `created_at` ve `updated_at` bulunur.
4. **Değiştirilemezlik:** `audit_logs` tablosu append-only (yalnızca eklenebilir) olarak tasarlanır; `UPDATE` ve `DELETE` uygulama katmanında engellenir ve her kayıt `prev_hash` / `record_hash` zinciri taşır.
5. **Çift Diyalekt Desteği (PostgreSQL + SQLite Fallback):** Modeller SQLAlchemy 2.x uyumlu tiplerle yazılır; `pgvector` yalnızca PostgreSQL diyalektinde HNSW indeksi kurar, SQLite geliştirme modunda JSON float dizisi adaptörüne düşer.

---

## 2. Çekirdek Varlık İlişki Diyagramı (ERD)

```mermaid
erDiagram
    TENANTS ||--o{ WORKSPACES : contains
    TENANTS ||--o{ USERS : owns
    TENANTS ||--o{ CONTACTS : isolates
    TENANTS ||--o{ AI_AGENTS : owns
    TENANTS ||--o{ DOCUMENTS : owns
    TENANTS ||--o{ APPROVAL_REQUESTS : governs
    TENANTS ||--o{ AUDIT_LOGS : records

    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : grants
    WORKSPACES ||--o{ OPS_TASKS : organizes

    CONTACTS ||--o{ DEALS : participates
    CONTACTS ||--o{ WHATSAPP_CONVERSATIONS : chats

    AI_AGENTS ||--o{ AGENT_RUNS : executes
    PROMPT_VERSIONS ||--o{ AI_AGENTS : configures
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : splits

    MCP_SERVERS ||--o{ MCP_TOOLS : exposes
    MCP_TOOLS ||--o{ MCP_EXECUTIONS : logs
    APPROVAL_REQUESTS ||--o| MCP_EXECUTIONS : gates

    WORKFLOWS ||--o{ WORKFLOW_RUNS : triggers
    WHATSAPP_CONVERSATIONS ||--o{ WHATSAPP_MESSAGES : contains
```

---

## 3. 27 Modül için Tablo Kataloğu

| Modül # | Modül Adı | Ana Tablolar | Kritik İndeksler ve Güvenlik Notları |
|---|---|---|---|
| 1 | Executive Dashboard | *(Okuma görünümü / canlı SQL agregasyonu)* | Tenant + workspace + tarih aralığı indeksli sorgular *(Aşama 3 uygulandı)* |
| 2 | CRM Management | `crm_companies`, `crm_contacts`, `crm_leads`, `crm_opportunities`, `crm_activities` | `(organization_id, status/email/stage)`, `Numeric(14,2)` Decimal *(Aşama 3 uygulandı — `0002`)* |
| 3 | Business Operations | `ops_workflows`, `ops_projects`, `ops_tasks`, `ops_task_comments`, `ops_task_activities`, `ops_notification_events` | `(organization_id, status/assignee/due_at)` *(Aşama 3 uygulandı — `0002`)* |
| 4 | Workspace Management | `organizations`, `organization_memberships`, `workspaces`, `workspace_members`, `workspace_activities` | `(organization_id, slug)` UNIQUE *(Aşama 2 uygulandı — `0001`)* |
| 5 | AI Agent Engine | `ai_agents`, `agent_runs`, `agent_steps`, `multi_agent_tasks` | `(tenant_id, status)`, maliyet/token takibi |
| 6 | RAG Knowledge System | `documents`, `document_chunks`, `ingestion_jobs` | `pgvector` HNSW `(embedding vector_cosine_ops)`, SHA-256 dosya hash |
| 7 | Prompt Engineering Studio | `prompt_templates`, `prompt_versions` | `(tenant_id, name, version)` UNIQUE; üretim onayı durumu |
| 8 | AI Evaluation & Testing | `eval_datasets`, `eval_cases`, `eval_runs`, `eval_results` | Prompt versiyonu regresyon karşılaştırma indeksi |
| 9 | MCP Gateway | `mcp_servers`, `mcp_tools`, `mcp_executions` | Araç risk seviyesi, süre, `approval_id`, argüman/sonuç özeti |
| 10 | Workflow Automation Center | `workflows`, `workflow_runs`, `outbox_jobs` | `idempotency_key` UNIQUE, retry/backoff sayısı |
| 11 | WhatsApp Business Hub | `whatsapp_accounts`, `whatsapp_conversations`, `whatsapp_messages` | `external_message_id` UNIQUE (tekrar önleme) |
| 12 | Voice AI System | `voice_sessions`, `voice_turns` | Transkript ve duygu/niyet meta verisi |
| 13 | API & Webhook Hub | `api_keys`, `webhook_endpoints`, `webhook_deliveries` | API key yalnızca SHA-256 hash; HMAC gizli anahtarı Vault referanslı |
| 14 | Authentication & RBAC | `users`, `roles`, `permissions`, `role_permissions`, `user_roles`, `refresh_tokens` | Argon2id `password_hash`; refresh token hash + revocation |
| 15 | Secrets Vault | `vault_secrets`, `secret_access_logs` | `ciphertext`, `encrypted_dek`, `key_version` (düz metin YASAK) |
| 16 | Human Approval Center | `approval_requests`, `approval_decisions` | `(tenant_id, status, expires_at)`, çift onay önleme kilidi |
| 17 | Reliability & Error Handling | `error_events`, `dead_letter_jobs`, `circuit_breaker_states` | `correlation_id`, retry durumu |
| 18 | Audit Trail & Logging | `audit_logs` | `(tenant_id, created_at)`, `prev_hash`, `record_hash` |
| 19 | Data Management | `data_import_jobs`, `data_export_jobs` | Path traversal, magic-byte & CSV formül koruması *(Aşama 3 uygulandı — `0002`)* |
| 20 | Notification Center | `notifications`, `notification_preferences` | `(tenant_id, user_id, is_read)` |
| 21 | Monitoring & Observability | `telemetry_metrics`, `health_checks` | Servis bazlı gecikme (p95), hata oranı, mod etiketi |
| 22 | Security Testing Center | `security_scan_runs`, `security_findings` | Ajan/prompt injection ve RBAC test kayıtları |
| 23 | Deployment & Environment | `environment_configs`, `feature_flags` | Aktif ortam, versiyon ve mod bayrakları |
| 24 | Documentation & Onboarding | `onboarding_checklists`, `doc_articles` | Tenant kurulum ilerlemesi |
| 25 | Business Reporting & Analytics | `analytics_snapshots`, `scheduled_reports` | Dönemsel KPI ve AI maliyet agregatları |
| 26 | AI Adoption & Training | `training_modules`, `adoption_progress` | Kullanıcı eğitim ve benimseme metrikleri |
| 27 | Integration Marketplace | `marketplace_connectors`, `tenant_integrations` | Mod (`SIMULATION`/`SANDBOX`/`LIVE`), sağlık ve kota bilgisi |

---

## 4. Alembic Migration Yönetişimi

- Her şema değişikliği `alembic revision --autogenerate` sonrası manuel incelenir.
- Yıkıcı değişiklikler (sütun silme/yeniden adlandırma) doğrudan uygulanmaz; önce geriye dönük uyumlu geçiş planlanır.
- Her migration dosyasının hem `upgrade()` hem `downgrade()` yolu test edilir.
- Çekirdek roller (`SUPER_ADMIN` vb.) ve yerleşik marketplace kataloğu idempotent seed mekanizmasıyla yüklenir.


---

## Aşama 4 Eklenen Tablolar (`0003_stage4_ai_core`)

- **Modül 5 (AI Agent Engine & Multi-Agent):** `ai_agents`, `agent_executions`, `agent_execution_steps`, `multi_agent_runs`.
- **Modül 6 (RAG Knowledge System):** `rag_documents`, `rag_document_chunks`, `rag_query_logs`.
- **Modül 7 (Prompt Engineering Studio):** `prompt_templates`, `prompt_versions`.
- **Modül 8 (AI Evaluation & Testing):** `eval_datasets`, `eval_cases`, `eval_runs`, `eval_case_results`.
- **İzolasyon ve Bütünlük:** Tüm tablolar `organization_id` (ve uygun yerlerde `workspace_id`) ile indekslenmiş olup `upgrade head -> downgrade base -> upgrade head` döngüsü yerel SQLite üzerinde doğrulanmıştır. PostgreSQL 16 + `pgvector` çalışma zamanı doğrulaması CI/PostgreSQL ortamında yapılır.


---

## Aşama 5 Eklenen Tablolar (`0004_stage5_mcp_gateway`)

- **Modül 9 (MCP Gateway):** `mcp_servers`, `mcp_discovered_tools`, `mcp_approval_requests`, `mcp_executions`, `mcp_exposure_policies`.
- **İzolasyon & Doğrulama:** Tüm tablolar `organization_id` (+ isteğe bağlı `workspace_id`) ve benzersiz ad uzayı kısıtlarıyla indekslenmiştir. `0001`→`0004` `upgrade head -> downgrade base -> upgrade head` yerel SQLite üzerinde doğrulanmıştır; PostgreSQL 16 çalışma zamanı doğrulaması CI/PostgreSQL ortamına aittir.


---

## Aşama 6 Eklenen Tablolar (`0005_stage6_workflow_automation`)

- **Modül 10 (Workflow Automation Center):** `automation_workflows`, `automation_workflow_versions`, `automation_workflow_runs`, `automation_workflow_step_runs`, `automation_workflow_approvals`.
- **Modül 13 (API & Webhook Hub + Idempotency):** `api_connectors`, `webhook_endpoints`, `webhook_deliveries`, `idempotency_records`.
- **Modül 27 (Automation Providers):** `automation_provider_connections`.
- **Doğrulama:** `0001`–`0005` `upgrade head -> downgrade base -> upgrade head` yerel SQLite üzerinde doğrulandı; PostgreSQL 16 çalışma zamanı CI/PostgreSQL ortamına aittir.

---

## Aşama 7 Şema Eklentisi (`0006_stage7_communication_hub`)

- **Modül 20 (Notification Center):** `notifications`, `notification_deliveries`, `notification_preferences`.
- **Modül 11 (WhatsApp Business Hub):** `whatsapp_accounts`, `whatsapp_templates`, `whatsapp_consents`, `whatsapp_conversations`, `whatsapp_messages`.
- **Modül 12 (Voice AI & Telephony):** `voice_sessions`, `voice_transcript_segments`.
- **Doğrulama:** `0001`–`0006` `upgrade head -> downgrade base -> upgrade head` yerel SQLite (`sqlite+aiosqlite`) üzerinde doğrulandı; PostgreSQL 16 + `pgvector` uyumluluğu korunmuştur (yerel PostgreSQL çalışma zamanı kurulmamıştır).

---

## Aşama 8 Şema Eklentisi (`0007_stage8_approvals_security_reliability`)

- **Modül 16 (Unified Human Approval Center):** `unified_approval_requests`, `unified_approval_events`.
- **Modül 22 (Security Testing Center):** `security_test_runs`, `security_test_results`.
- **Modül 28 (NEXORA AI Reliability Lab RL-1):** `reliability_suites`, `reliability_runs`, `reliability_case_results`, `reliability_reports`.
- **Doğrulama:** `0001`–`0007` `upgrade head -> downgrade base -> upgrade head` yerel SQLite (`sqlite+aiosqlite`) üzerinde doğrulandı; PostgreSQL 16 çalışma zamanı CI/PostgreSQL ortamına aittir.

### Aşama 9 Tabloları (`0008_stage9_reliability_observability_rl2`)
- **Modül 17 (Reliability & Error Handling):** `reliability_error_events`, `dead_letter_jobs`, `circuit_breaker_states`.
- **Modül 21 (Observability Pricing Registry):** `reliability_lab_model_pricing` (organizasyon kapsamlı, sürümlü aktif model fiyat tablosu).
- **Modül 28 (RL-2 Uzantısı):** `reliability_runs` tablosuna `metrics_json` sütunu (`batch_alter_table` ile SQLite ve PostgreSQL uyumlu).
- **Doğrulama:** `0001`–`0008` `upgrade head -> downgrade base -> upgrade head` yerel SQLite (`sqlite+aiosqlite`) üzerinde doğrulandı; PostgreSQL 16 çalışma zamanı CI/PostgreSQL ortamına aittir.
