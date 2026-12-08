# MODULE_REGISTRY.md — 27 Modül Kataloğu ve 30 Beceri Kanıt Matrisi

Bu belge, NEXORA'nın **27 ana modülünün** her biri için 10 zorunlu tasarım spesifikasyonunu, modül bağımlılık grafiğini ve **30 CV/iş başvurusu becerisi** izlenebilirlik matrisini içerir.

---

## Modül Bağımlılık Grafiği

```mermaid
flowchart LR
    M14["14 Auth & RBAC"] --> M4["4 Workspace"]
    M14 --> M15["15 Secrets Vault"]
    M14 --> M18["18 Audit Trail"]
    M4 --> M2["2 CRM"]
    M4 --> M3["3 Business Ops"]
    M19["19 Data Mgmt"] --> M2
    M2 --> M1["1 Exec Dashboard"]
    M3 --> M1
    M15 --> M5["5 AI Agent Engine"]
    M6["6 RAG Knowledge"] --> M5
    M7["7 Prompt Studio"] --> M5
    M8["8 AI Eval"] --> M7
    M5 --> M9["9 MCP Gateway"]
    M16["16 Human Approval"] --> M9
    M16 --> M10["10 Workflow Center"]
    M15 --> M27["27 Integration Marketplace"]
    M27 --> M10
    M13["13 API & Webhook Hub"] --> M10
    M10 --> M11["11 WhatsApp Hub"]
    M5 --> M11
    M5 --> M12["12 Voice AI"]
    M11 --> M20["20 Notification Center"]
    M17["17 Reliability/DLQ"] --> M10
    M21["21 Observability"] --> M1
    M25["25 Analytics"] --> M1
    M22["22 Security Testing"] --> M14
    M23["23 Deployment/Env"] --> M21
    M24["24 Docs & Onboarding"] --> M26["26 AI Adoption"]
```

---

## A — BUSINESS MANAGEMENT (Modüller 1–4)

### Modül 1: Executive Dashboard *(Hedef Aşama: 3, Tamamlanma: 9)*
1. **Amacı ve Kullanıcı Senaryoları:** Üst yönetici ve operasyon liderinin aktif anlaşma değerini, görev SLA'larını, bekleyen insan onaylarını, AI ajan başarı/maliyet oranlarını ve entegrasyon sağlığını tek ekranda izlemesi.
2. **Frontend Ekranları:** `ExecutiveDashboardPage` (KPI kartları, 5 iş akışı özet grafiği, aktif mod rozeti, son kritik onay/hata akışı).
3. **Backend Servisleri:** `DashboardSummaryService` (diğer modüllerden tenant-scoped salt okunur agregasyon).
4. **API Endpointleri:** `GET /api/v1/dashboard/summary`, `GET /api/v1/dashboard/kpis`.
5. **Veritabanı Tabloları:** Doğrudan tablo yok; `analytics_snapshots`, `deals`, `ops_tasks`, `approval_requests`, `agent_runs` üzerinden okuma.
6. **Yetkilendirme Kuralları:** `dashboard:read` (`TENANT_ADMIN`, `OPS_MANAGER`, `AUDITOR`, `VIEWER` kendi tenant'ı için).
7. **Bağımlı Modüller:** 2, 3, 5, 16, 18, 21, 25.
8. **Hata Yönetimi:** Bir alt modül verisi geçici olarak alınamazsa kısmi uyarı rozetiyle güvenli sıfır/önbellek değeri döner, ekran çökmez.
9. **Test Senaryoları:** Tenant izolasyonu (başka tenant KPI'ı görünmez), rol bazlı erişim, boş tenant sıfır-durum testi.
10. **Tamamlanma Kriterleri:** Gerçek veritabanı verileriyle güncellenen KPI'lar, 0 sahte statik sayı, API+UI testleri yeşil.

### Modül 2: CRM Management *(Hedef Aşama: 3)*
1. **Amacı ve Kullanıcı Senaryoları:** Müşteri kişileri, şirketler, satış fırsatları (pipeline aşamaları) ve AI/WhatsApp kaynaklı iletişim aktivitelerinin yönetilmesi.
2. **Frontend Ekranları:** `ContactsPage`, `DealsPipelinePage`, `ContactDetailDrawer` (aktivite zaman çizelgesi).
3. **Backend Servisleri:** `CRMContactService`, `CRMDealService`, `CRMActivityService`.
4. **API Endpointleri:** `GET/POST/PATCH/DELETE /api/v1/crm/contacts`, `/api/v1/crm/deals`, `POST /api/v1/crm/activities`.
5. **Veritabanı Tabloları:** `contacts`, `companies`, `deals`, `crm_activities`.
6. **Yetkilendirme Kuralları:** `crm:read`, `crm:write`, `crm:delete` (toplu silme/dışa aktarım kısıtlı).
7. **Bağımlı Modüller:** 4, 14, 18, 19.
8. **Hata Yönetimi:** Yinelenen e-posta için `409 Conflict`, geçersiz aşama geçişinde `422 Unprocessable Entity`.
9. **Test Senaryoları:** CRUD, pipeline geçişleri, çapraz tenant IDOR reddi, arama ve sayfalama.
10. **Tamamlanma Kriterleri:** Tüm CRUD + aktivite akışı, RBAC ve tenant izolasyon testleri geçmiş olmalı.

### Modül 3: Business Operations Management *(Hedef Aşama: 3)*
1. **Amacı ve Kullanıcı Senaryoları:** Şirket içi operasyon süreçlerinin tanımlanması, görev atanması, durum geçişleri (`TODO` → `IN_PROGRESS` → `WAITING_APPROVAL` → `DONE`) ve AI otomasyon tetiklemelerinin izlenmesi.
2. **Frontend Ekranları:** `OperationsBoardPage`, `ProcessTemplatesPage`.
3. **Backend Servisleri:** `ProcessService`, `TaskStateMachineService`.
4. **API Endpointleri:** `CRUD /api/v1/ops/processes`, `CRUD /api/v1/ops/tasks`, `POST /api/v1/ops/tasks/{id}/transition`.
5. **Veritabanı Tabloları:** `ops_processes`, `ops_tasks`, `task_transitions`.
6. **Yetkilendirme Kuralları:** `ops:read`, `ops:write`.
7. **Bağımlı Modüller:** 4, 14, 16, 18.
8. **Hata Yönetimi:** Geçersiz durum geçişlerinde `409 Conflict`, onay bekleyen görevin onay olmadan kapatılmasının engellenmesi.
9. **Test Senaryoları:** Durum makinesi geçerli/geçersiz geçiş testleri, görev atama, audit kaydı oluşumu.
10. **Tamamlanma Kriterleri:** Durum makinesi kuralları DB kayıtlarıyla doğrulanmış olmalı.

### Modül 4: Workspace Management *(Hedef Aşama: 2)*
1. **Amacı ve Kullanıcı Senaryoları:** Tenant (organizasyon) ve alt çalışma alanlarının (`workspaces`) oluşturulması, kullanıcı üyeliklerinin ve çalışma alanı ayarlarının yönetilmesi.
2. **Frontend Ekranları:** `WorkspaceSettingsPage`, `MembersManagementPage`.
3. **Backend Servisleri:** `TenantService`, `WorkspaceService`.
4. **API Endpointleri:** `GET/POST/PATCH /api/v1/workspaces`, `POST/DELETE /api/v1/workspaces/{id}/members`.
5. **Veritabanı Tabloları:** `tenants`, `workspaces`, `workspace_members`.
6. **Yetkilendirme Kuralları:** `workspace:manage` (`TENANT_ADMIN`, `SUPER_ADMIN`).
7. **Bağımlı Modüller:** 14, 18.
8. **Hata Yönetimi:** Tekrarlayan `slug` için `409 Conflict`, son adminin çıkarılmasını engelleyen iş kuralı.
9. **Test Senaryoları:** Workspace oluşturma, üye ekleme/çıkarma, farklı tenant workspace'ine erişim reddi.
10. **Tamamlanma Kriterleri:** Multi-tenant bağlam çözümü ve üyelik yönetimi testleri geçmiş olmalı.

---

## B — AI INTELLIGENCE (Modüller 5–9)

### Modül 5: AI Agent Engine *(Hedef Aşama: 4)*
1. **Amacı ve Kullanıcı Senaryoları:** Tekli ve çoklu uzman ajanların tanımlanması, değiştirilebilir LLM adaptörüyle (`SimulationLLMProvider` / `GeminiLLMProvider`) çalıştırılması, adım adım izlenmesi ve token/maliyet kaydı.
2. **Frontend Ekranları:** `AgentsStudioPage`, `AgentRunTracePage`, `MultiAgentOrchestratorPage`.
3. **Backend Servisleri:** `AgentRegistryService`, `AgentRuntimeService`, `MultiAgentSupervisorService`, `LLMProviderRegistry`.
4. **API Endpointleri:** `CRUD /api/v1/agents`, `POST /api/v1/agents/{id}/run`, `GET /api/v1/agents/runs/{run_id}`, `POST /api/v1/agents/multi-run`.
5. **Veritabanı Tabloları:** `ai_agents`, `agent_runs`, `agent_steps`, `multi_agent_tasks`.
6. **Yetkilendirme Kuralları:** `agents:read`, `agents:manage`, `agents:run`.
7. **Bağımlı Modüller:** 6, 7, 9, 15, 16, 17, 18.
8. **Hata Yönetimi:** Gemini `429`/timeout durumunda backoff/retry, maksimum adım sayısı aşımında (`max_steps`) güvenli sonlandırma, guardrail ihlalinde `blocked` statüsü.
9. **Test Senaryoları:** Tekli ajan koşusu, Workflow 5 Multi-Agent delegasyon ve sentez testi, `429` hata simülasyonu, prompt injection bloklama testi.
10. **Tamamlanma Kriterleri:** Hem `SIMULATION` hem `google-genai` adaptör arayüzü çalışır, Workflow 5 E2E testi geçer.

### Modül 6: RAG Knowledge System *(Hedef Aşama: 4)*
1. **Amacı ve Kullanıcı Senaryoları:** PDF/TXT/MD/DOCX/CSV dokümanlarının güvenli yüklenmesi, metin çıkarma, chunking, embedding üretimi, vektör indeksleme ve kaynak atıflı sorgulama (Workflow 3).
2. **Frontend Ekranları:** `KnowledgeBasePage`, `DocumentIngestModal`, `RAGPlaygroundPage` (kaynak chunk önizlemeli).
3. **Backend Servisleri:** `UploadSecurityService`, `DocumentParserService`, `ChunkerService`, `VectorStore` (`PgVectorStore` / `SQLiteVectorStore`), `RAGQueryService`.
4. **API Endpointleri:** `POST /api/v1/rag/documents/upload`, `GET/DELETE /api/v1/rag/documents`, `POST /api/v1/rag/query`.
5. **Veritabanı Tabloları:** `documents`, `document_chunks`, `ingestion_jobs`.
6. **Yetkilendirme Kuralları:** `rag:read`, `rag:write`.
7. **Bağımlı Modüller:** 4, 5, 14, 18.
8. **Hata Yönetimi:** Geçersiz magic-byte / aşırı boyut (`415`/`413`), bozuk dosya ayrıştırma hatası `ingestion_jobs.status = FAILED`.
9. **Test Senaryoları:** Workflow 3 E2E (yükleme → chunk → embedding → kaynaklı yanıt), sahte `.exe` uzantılı `.pdf` reddi, başka tenant dokümanının sorguda sızmaması.
10. **Tamamlanma Kriterleri:** Hem `pgvector` şeması hem `SQLiteVectorStore` fallback testleri yeşil, kaynak atıfı zorunlu.

### Modül 7: Prompt Engineering Studio *(Hedef Aşama: 4)*
1. **Amacı ve Kullanıcı Senaryoları:** Sürümlü prompt şablonları oluşturma, çıktı JSON şeması tanımlama, `draft` → `staging` → `active` terfi süreci ve değişken test etme.
2. **Frontend Ekranları:** `PromptStudioPage`, `PromptVersionDiffView`.
3. **Backend Servisleri:** `PromptRegistryService`, `PromptRendererService` (untrusted delimiter enjeksiyonuyla).
4. **API Endpointleri:** `CRUD /api/v1/prompts`, `POST /api/v1/prompts/{id}/versions`, `POST /api/v1/prompts/{id}/promote`.
5. **Veritabanı Tabloları:** `prompt_templates`, `prompt_versions`.
6. **Yetkilendirme Kuralları:** `prompts:read`, `prompts:manage` (`AI_ENGINEER`, `TENANT_ADMIN`).
7. **Bağımlı Modüller:** 8, 14, 18.
8. **Hata Yönetimi:** Eval geçmemiş sürümün `active` yapılmasını engelleyen `409 Conflict`.
9. **Test Senaryoları:** Sürüm oluşturma, değişken eksikliğinde `422`, eval kapısı olmadan promote reddi.
10. **Tamamlanma Kriterleri:** Sürümleme, delimiter izolasyonu ve eval terfi kilidi çalışır.

### Modül 8: AI Evaluation & Testing *(Hedef Aşama: 4)*
1. **Amacı ve Kullanıcı Senaryoları:** Altın veri setleri (golden datasets) ile prompt ve ajanların doğruluk, RAG sadakati, JSON şema uyumu ve prompt injection direncinin otomatik ölçülmesi.
2. **Frontend Ekranları:** `EvalDatasetsPage`, `EvalRunsReportPage`.
3. **Backend Servisleri:** `EvalRunnerService`, `EvaluatorMetricsService`.
4. **API Endpointleri:** `CRUD /api/v1/evals/datasets`, `POST /api/v1/evals/runs`, `GET /api/v1/evals/runs/{id}`.
5. **Veritabanı Tabloları:** `eval_datasets`, `eval_cases`, `eval_runs`, `eval_results`.
6. **Yetkilendirme Kuralları:** `evals:read`, `evals:run`.
7. **Bağımlı Modüller:** 5, 6, 7, 14, 18.
8. **Hata Yönetimi:** Kısmi case hatasında tüm run çökmek yerine case bazlı `FAILED` kaydedilir.
9. **Test Senaryoları:** JSON şema doğrulama testi, adversarial prompt injection seti testi, iki prompt sürümü karşılaştırma testi.
10. **Tamamlanma Kriterleri:** Ölçüm metrikleri DB'ye yazılır ve Prompt Studio terfi kapısını besler.

### Modül 9: MCP Gateway *(Hedef Aşama: 5)*
1. **Amacı ve Kullanıcı Senaryoları:** Resmi MCP Python SDK uyumlu araç sunucularının kaydı, ajan bazlı izin kontrolü, argüman doğrulama, risk derecelendirme, gerekirse HITL onayı, güvenli çalıştırma ve sonuç doğrulama (Workflow 4).
2. **Frontend Ekranları:** `MCPServersPage`, `MCPToolsCatalogPage`, `MCPExecutionLogsPage`.
3. **Backend Servisleri:** `MCPServerRegistryService`, `MCPPolicyEvaluator`, `MCPGatewayExecutor`, `NexoraBuiltinMCPServer`.
4. **API Endpointleri:** `CRUD /api/v1/mcp/servers`, `GET /api/v1/mcp/tools`, `POST /api/v1/mcp/tools/{id}/execute`.
5. **Veritabanı Tabloları:** `mcp_servers`, `mcp_tools`, `mcp_executions`.
6. **Yetkilendirme Kuralları:** `mcp:manage`, `mcp:execute` + ajan bazlı tool allowlist.
7. **Bağımlı Modüller:** 5, 14, 15, 16, 17, 18.
8. **Hata Yönetimi:** SSRF URL engelleme (`400`), yetkisiz araç (`403`), onay gereken araçta `202 Accepted` (`PENDING_APPROVAL`), araç timeout (`504`).
9. **Test Senaryoları:** Workflow 4 E2E (izinli düşük riskli araç doğrudan çalışır; yüksek riskli araç HITL bekler ve onay sonrası çalışır; izinsiz araç reddedilir).
10. **Tamamlanma Kriterleri:** MCP SDK entegrasyonu, risk/izin/HITL/audit hattı E2E doğrulanmış olmalı.

---

## C — AUTOMATION & COMMUNICATION (Modüller 10–13)

### Modül 10: Workflow Automation Center *(Hedef Aşama: 6)*
1. **Amacı ve Kullanıcı Senaryoları:** Çok adımlı iş akışlarının tasarımı, CRM/AI olaylarıyla tetiklenmesi, n8n/Make/Zapier/Google Workspace adımlarının orkestrasyonu (Workflow 2).
2. **Frontend Ekranları:** `WorkflowsListPage`, `WorkflowRunInspectorPage`.
3. **Backend Servisleri:** `WorkflowEngineService`, `OutboxDispatcherWorker`.
4. **API Endpointleri:** `CRUD /api/v1/workflows`, `POST /api/v1/workflows/{id}/trigger`, `GET /api/v1/workflows/runs/{id}`.
5. **Veritabanı Tabloları:** `workflows`, `workflow_runs`, `outbox_jobs`.
6. **Yetkilendirme Kuralları:** `workflows:read`, `workflows:manage`, `workflows:run`.
7. **Bağımlı Modüller:** 2, 5, 13, 16, 17, 18, 27.
8. **Hata Yönetimi:** İdempotency anahtarı ile çift çalıştırma önleme; adım hatasında retry ve DLQ yönlendirmesi.
9. **Test Senaryoları:** Workflow 2 E2E (CRM → AI sınıflandırma → n8n/Google adaptörü → HITL → tamamlanma).
10. **Tamamlanma Kriterleri:** Outbox worker, adım izleme ve Workflow 2 E2E testi çalışıyor.

### Modül 11: WhatsApp Business Hub *(Hedef Aşama: 7)*
1. **Amacı ve Kullanıcı Senaryoları:** WhatsApp Business Cloud API webhook'larının alınması, mesajların AI Agent + RAG ile işlenmesi, CRM'e işlenmesi, gerektiğinde insan onaylı yanıt gönderimi (Workflow 1).
2. **Frontend Ekranları:** `WhatsAppInboxPage`, `WhatsAppConfigPage`.
3. **Backend Servisleri:** `WhatsAppWebhookService`, `WhatsAppCloudAdapter` (`SIMULATION` / `SANDBOX` / `LIVE`), `WhatsAppOrchestrator`.
4. **API Endpointleri:** `GET/POST /api/v1/webhooks/whatsapp` (doğrulama + olay alımı), `GET /api/v1/whatsapp/conversations`, `POST /api/v1/whatsapp/send`.
5. **Veritabanı Tabloları:** `whatsapp_accounts`, `whatsapp_conversations`, `whatsapp_messages`.
6. **Yetkilendirme Kuralları:** Webhook endpoint `X-Hub-Signature-256` HMAC ile korunur; UI `whatsapp:read`, `whatsapp:send`.
7. **Bağımlı Modüller:** 2, 5, 6, 15, 16, 18, 20.
8. **Hata Yönetimi:** Geçersiz HMAC (`401`), yinelenen `external_message_id` sessiz deduplikasyon, 1.000 aylık ücretsiz service mesajı sayacı uyarısı.
9. **Test Senaryoları:** Workflow 1 E2E, sahte HMAC reddi, replay mesaj deduplikasyonu, HITL onaylı yanıt gönderimi.
10. **Tamamlanma Kriterleri:** Workflow 1 uçtan uca testleri `SIMULATION` modunda %100 yeşil.

### Modül 12: Voice AI System *(Hedef Aşama: 7)*
1. **Amacı ve Kullanıcı Senaryoları:** Sesli iş taleplerinin metne dönüştürülmesi (STT), AI Agent ile işlenmesi ve sesli/metin yanıt üretimi (TTS); tarayıcı Web Speech API + deterministik `SIMULATION` ses motoru desteği.
2. **Frontend Ekranları:** `VoiceConsolePage` (mikrofon/dosya/metin simülasyon turu ve transkript akışı).
3. **Backend Servisleri:** `VoiceSessionService`, `VoiceAdapter` (`SimulationVoiceAdapter` + pluggable arayüz).
4. **API Endpointleri:** `POST /api/v1/voice/sessions`, `POST /api/v1/voice/sessions/{id}/turn`, `GET /api/v1/voice/sessions/{id}`.
5. **Veritabanı Tabloları:** `voice_sessions`, `voice_turns`.
6. **Yetkilendirme Kuralları:** `voice:use`.
7. **Bağımlı Modüller:** 5, 6, 14, 18.
8. **Hata Yönetimi:** Desteklenmeyen ses formatı reddi (`415`), oturum zaman aşımı yönetimi.
9. **Test Senaryoları:** Ses oturumu başlatma, çok turlu diyalog ve ajan entegrasyonu testi.
10. **Tamamlanma Kriterleri:** Gerçek backend oturum kaydı + UI ses konsolu testleri yeşil.

### Modül 13: API & Webhook Hub *(Hedef Aşama: 6)*
1. **Amacı ve Kullanıcı Senaryoları:** Tenant API anahtarlarının oluşturulması/iptali, gelen ve giden HMAC imzalı webhook uç noktalarının ve teslimat günlüklerinin yönetilmesi.
2. **Frontend Ekranları:** `ApiKeysPage`, `WebhooksHubPage` (teslimat durumu ve imza testi).
3. **Backend Servisleri:** `ApiKeyService`, `WebhookSignatureService`, `OutboundWebhookService` (SSRF korumalı).
4. **API Endpointleri:** `CRUD /api/v1/api-keys`, `CRUD /api/v1/webhooks/endpoints`, `GET /api/v1/webhooks/deliveries`.
5. **Veritabanı Tabloları:** `api_keys`, `webhook_endpoints`, `webhook_deliveries`.
6. **Yetkilendirme Kuralları:** `webhooks:manage`, `apikeys:manage`.
7. **Bağımlı Modüller:** 14, 15, 17, 18.
8. **Hata Yönetimi:** Özel IP/localhost hedefine giden webhook SSRF engeli (`400`), başarısız teslimatlarda retry/DLQ.
9. **Test Senaryoları:** API Key doğrulama/iptal, SSRF hedef (`169.254.169.254`, `127.0.0.1`) engelleme, HMAC imza doğrulama testi.
10. **Tamamlanma Kriterleri:** SSRF, HMAC ve API Key yaşam döngüsü testleri geçmiş olmalı.

---

## D — SECURITY & PLATFORM OPERATIONS (Modüller 14–27)

### Modül 14: Authentication & RBAC *(Hedef Aşama: 2)*
1. **Amacı ve Kullanıcı Senaryoları:** Kullanıcı kaydı/girişi, JWT oturum yenileme/iptal, 7 çekirdek rol ve granüler izinlerin yönetimi.
2. **Frontend Ekranları:** `LoginPage`, `RegisterPage`, `RolesPermissionsPage`.
3. **Backend Servisleri:** `AuthService`, `TokenService`, `RBACService`.
4. **API Endpointleri:** `POST /api/v1/auth/register`, `login`, `refresh`, `logout`, `GET /me`, `CRUD /api/v1/rbac/roles`.
5. **Veritabanı Tabloları:** `users`, `roles`, `permissions`, `role_permissions`, `user_roles`, `refresh_tokens`.
6. **Yetkilendirme Kuralları:** Public auth uçları rate-limited; `/rbac/*` için `rbac:manage`.
7. **Bağımlı Modüller:** 18 (Audit).
8. **Hata Yönetimi:** Yanlış parolada genel `401` (kullanıcı varlığını sızdırmaz), refresh token replay tespitinde tüm aile iptali.
9. **Test Senaryoları:** Argon2id doğrulama, token rotation, replay reddi, 7 rol izin matrisi testi.
10. **Tamamlanma Kriterleri:** Kimlik doğrulama ve tüm RBAC koruma testleri %100 yeşil.

### Modül 15: Secrets Vault *(Hedef Aşama: 2)*
1. **Amacı ve Kullanıcı Senaryoları:** Harici API anahtarları, OAuth token'ları ve webhook sırlarının şifreli (envelope encryption) olarak saklanması ve yalnızca yetkili adaptörlere anlık çözülmesi.
2. **Frontend Ekranları:** `SecretsVaultPage` (oluşturma/rotasyon/silme; değer bir daha gösterilmez, maskeli önizleme).
3. **Backend Servisleri:** `SecretsVaultService`, `CryptoEnvelopeProvider`.
4. **API Endpointleri:** `GET/POST/DELETE /api/v1/vault/secrets`, `POST /api/v1/vault/secrets/{id}/rotate`.
5. **Veritabanı Tabloları:** `vault_secrets`, `secret_access_logs`.
6. **Yetkilendirme Kuralları:** `vault:manage` (UI/API'de düz metin okuma endpoint'i YOKTUR).
7. **Bağımlı Modüller:** 4, 14, 18.
8. **Hata Yönetimi:** Eksik veya zayıf `VAULT_MASTER_KEY` durumunda servis başlangıç/şifreleme reddi.
9. **Test Senaryoları:** Veritabanında düz metin bulunmadığı doğrulaması, API yanıtında sırrın maskelenmesi, anahtar rotasyonu testi.
10. **Tamamlanma Kriterleri:** Envelope encryption ve access audit log testleri geçmiş olmalı.

### Modül 16: Human Approval Center *(Hedef Aşama: 2 çekirdek / 8 tam)*
1. **Amacı ve Kullanıcı Senaryoları:** AI ajanları, MCP araçları veya otomasyonlar tarafından tetiklenen yüksek riskli işlemlerin insan onayına (`APPROVED` / `REJECTED`) sunulması, süre aşımı ve karar sonrası aksiyonun devam ettirilmesi.
2. **Frontend Ekranları:** `ApprovalsQueuePage` (risk rozeti, bağlam farkı, onayla/reddet gerekçesi).
3. **Backend Servisleri:** `ApprovalWorkflowService`, `ApprovalCallbackDispatcher`.
4. **API Endpointleri:** `GET /api/v1/approvals`, `POST /api/v1/approvals/{id}/decide`.
5. **Veritabanı Tabloları:** `approval_requests`, `approval_decisions`.
6. **Yetkilendirme Kuralları:** `approvals:read`, `approvals:decide` (`TENANT_ADMIN`, `OPS_MANAGER`; talebi açan ajan/kullanıcı kendi talebini onaylayamaz).
7. **Bağımlı Modüller:** 9, 10, 11, 14, 18, 20.
8. **Hata Yönetimi:** Süresi dolmuş (`EXPIRED`) veya zaten karar verilmiş talebe ikinci karar denemesinde `409 Conflict`.
9. **Test Senaryoları:** Onay, red, süre aşımı, çift onay yarışı (race condition) reddi, öz-onay engelleme testi.
10. **Tamamlanma Kriterleri:** HITL kapısı Workflow 1, 2 ve 4 içinde E2E çalışır.

### Modül 17: Reliability & Error Handling *(Hedef Aşama: 9)*
1. **Amacı ve Kullanıcı Senaryoları:** Başarısız arka plan işlerinin, entegrasyon hatalarının ve devre kesici (circuit breaker) durumlarının izlenmesi; Dead-Letter Queue (DLQ) kayıtlarının incelenip güvenli yeniden denenmesi.
2. **Frontend Ekranları:** `ReliabilityDLQPage`, `CircuitBreakersPage`.
3. **Backend Servisleri:** `RetryPolicyEngine`, `CircuitBreakerRegistry`, `DLQService`.
4. **API Endpointleri:** `GET /api/v1/reliability/errors`, `GET /api/v1/reliability/dlq`, `POST /api/v1/reliability/dlq/{id}/retry`.
5. **Veritabanı Tabloları:** `error_events`, `dead_letter_jobs`, `circuit_breaker_states`.
6. **Yetkilendirme Kuralları:** `ops:admin`, `obs:read`.
7. **Bağımlı Modüller:** 10, 13, 18, 21.
8. **Hata Yönetimi:** Zehirli mesajın (poison pill) sonsuz döngüye girmesini önleyen maksimum deneme sınırı.
9. **Test Senaryoları:** 5 ardışık hata → circuit breaker OPEN testi, DLQ kayıt oluşturma ve manuel retry kurtarma testi.
10. **Tamamlanma Kriterleri:** Hata enjeksiyonu testlerinin tamamı geçmiş olmalı.

### Modül 18: Audit Trail & Logging *(Hedef Aşama: 2 çekirdek / 9 tam)*
1. **Amacı ve Kullanıcı Senaryoları:** Tüm kimlik doğrulama, veri değişikliği, ajan çalıştırma, MCP çağrısı, onay kararı ve entegrasyon işlemlerinin değiştirilemez ve hash-zincirli kaydının tutulması ve doğrulanması.
2. **Frontend Ekranları:** `AuditLogsPage` (filtreleme + zincir bütünlüğü doğrulama butonu).
3. **Backend Servisleri:** `AuditLogService`, `AuditChainVerifier`.
4. **API Endpointleri:** `GET /api/v1/audit/logs`, `GET /api/v1/audit/verify-chain`.
5. **Veritabanı Tabloları:** `audit_logs`.
6. **Yetkilendirme Kuralları:** `audit:read` (`AUDITOR`, `TENANT_ADMIN`).
7. **Bağımlı Modüller:** 14 (tüm diğer modüller bu modüle olay yazar).
8. **Hata Yönetimi:** Log yazma başarısız olursa kritik güvenlik işlemlerinin (Vault, RBAC, HITL) geri alınması (atomik işlem).
9. **Test Senaryoları:** Hash zinciri doğrulama testi, sahte satır değişikliğinin tespit edilmesi, hassas alan redaction testi.
10. **Tamamlanma Kriterleri:** Append-only hash zinciri ve hassas veri maskeleme doğrulanmış olmalı.

### Modül 19: Data Management *(Hedef Aşama: 3)*
1. **Amacı ve Kullanıcı Senaryoları:** CRM ve operasyon verilerinin doğrulanmış CSV/JSON şablonlarıyla toplu içe aktarılması, PII maskeleme seçenekli dışa aktarımı ve veri saklama politikaları.
2. **Frontend Ekranları:** `DataImportExportPage`.
3. **Backend Servisleri:** `DataImportService`, `DataExportService`, `RetentionPolicyService`.
4. **API Endpointleri:** `POST /api/v1/data/import`, `POST /api/v1/data/export`, `GET /api/v1/data/jobs/{id}`.
5. **Veritabanı Tabloları:** `data_import_jobs`, `data_export_jobs`, `retention_policies`.
6. **Yetkilendirme Kuralları:** `data:manage` (yüksek hacimli dışa aktarım HITL/audit tetikler).
7. **Bağımlı Modüller:** 2, 3, 14, 18.
8. **Hata Yönetimi:** CSV formül enjeksiyonu (`=CMD`, `+`, `-`, `@` önek kaçışı) koruması, satır bazlı doğrulama hata raporu.
9. **Test Senaryoları:** Geçerli/hatalı CSV import, CSV injection kaçış testi, tenant bazlı export izolasyonu.
10. **Tamamlanma Kriterleri:** Şema doğrulama, CSV injection savunması ve audit kayıtları doğrulanmış olmalı.

### Modül 20: Notification Center *(Hedef Aşama: 7)*
1. **Amacı ve Kullanıcı Senaryoları:** Bekleyen insan onayları, DLQ kritik hataları, WhatsApp eskalasyonları ve kota uyarıları için kullanıcı içi bildirimlerin ve tercihlerin yönetilmesi.
2. **Frontend Ekranları:** `NotificationBellDropdown`, `NotificationsPage`.
3. **Backend Servisleri:** `NotificationService`.
4. **API Endpointleri:** `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `PUT /api/v1/notifications/preferences`.
5. **Veritabanı Tabloları:** `notifications`, `notification_preferences`.
6. **Yetkilendirme Kuralları:** `notifications:read` (yalnızca kendi kullanıcı bildirimleri).
7. **Bağımlı Modüller:** 11, 14, 16, 17.
8. **Hata Yönetimi:** Teslim edilemeyen dış kanal uyarısının dahili bildirim düşmesini engellememesi.
9. **Test Senaryoları:** Onay talebi oluşunca ilgili yöneticiye bildirim düşmesi, okundu işaretleme, başka kullanıcının bildirimine erişim reddi.
10. **Tamamlanma Kriterleri:** Gerçek olay tetiklemeli bildirim akışı doğrulanmış olmalı.

### Modül 21: Monitoring & Observability *(Hedef Aşama: 9)*
1. **Amacı ve Kullanıcı Senaryoları:** Canlılık/hazırlık kontrolleri (`/health/live`, `/health/ready`), endpoint gecikmeleri, hata oranları, LLM token tüketimi ve entegrasyon sağlık durumunun izlenmesi.
2. **Frontend Ekranları:** `ObservabilityPage`.
3. **Backend Servisleri:** `TelemetryMiddleware`, `HealthCheckService`, `MetricsCollectorService`.
4. **API Endpointleri:** `GET /api/v1/health/live`, `GET /api/v1/health/ready`, `GET /api/v1/observability/metrics`.
5. **Veritabanı Tabloları:** `telemetry_metrics`, `health_checks`.
6. **Yetkilendirme Kuralları:** Health uçları genel (detaysız), `/observability/metrics` için `obs:read`.
7. **Bağımlı Modüller:** 14, 17, 23.
8. **Hata Yönetimi:** Veritabanı erişilemezse `/health/ready` `503 Service Unavailable` döner.
9. **Test Senaryoları:** DB bağlı/kopuk hazır olma testi, `X-Request-ID` izleme testi, metrik agregasyon testi.
10. **Tamamlanma Kriterleri:** Gerçek trafik metrikleri ve bağımlılık sağlık kontrolleri çalışıyor.

### Modül 22: Security Testing Center *(Hedef Aşama: 8)*
1. **Amacı ve Kullanıcı Senaryoları:** Platform yöneticilerinin tenant izolasyonu, RBAC matrisi, SSRF, prompt injection ve dosya yükleme kontrollerini tek tıkla doğrulayıp bulgu raporu alması.
2. **Frontend Ekranları:** `SecurityCenterPage`.
3. **Backend Servisleri:** `SecuritySelfTestRunner`, `FindingRegistryService`.
4. **API Endpointleri:** `POST /api/v1/security/scans/run`, `GET /api/v1/security/findings`.
5. **Veritabanı Tabloları:** `security_scan_runs`, `security_findings`.
6. **Yetkilendirme Kuralları:** `security:test` (`SUPER_ADMIN`, `TENANT_ADMIN`, `AUDITOR`).
7. **Bağımlı Modüller:** 5, 6, 9, 13, 14, 18.
8. **Hata Yönetimi:** Tarama testlerinin gerçek üretim verisini değiştirmeden izole çalışması.
9. **Test Senaryoları:** İç güvenlik taramasının SSRF/injection/RBAC kontrollerini gerçekte çalıştırıp raporlaması.
10. **Tamamlanma Kriterleri:** Uygulama içi güvenlik doğrulama taraması ve harici `bandit`/`pip-audit` kontrolleri yeşil.

### Modül 23: Deployment & Environment Management *(Hedef Aşama: 2 çekirdek / 12 tam)*
1. **Amacı ve Kullanıcı Senaryoları:** Çalışma ortamının (`development`/`staging`/`production`), veritabanı arka ucunun, mod bayraklarının (`SIMULATION`/`SANDBOX`/`LIVE`) ve feature flag'lerin güvenli görünürlüğü ve yönetimi.
2. **Frontend Ekranları:** `EnvironmentStatusPage`.
3. **Backend Servisleri:** `EnvironmentInspectorService`, `FeatureFlagService`.
4. **API Endpointleri:** `GET /api/v1/system/environment`, `PUT /api/v1/system/feature-flags`.
5. **Veritabanı Tabloları:** `environment_configs`, `feature_flags`.
6. **Yetkilendirme Kuralları:** `system:admin` (ortam sırları asla yanıtlanmaz).
7. **Bağımlı Modüller:** 14, 18.
8. **Hata Yönetimi:** Eksik/güvensiz prod yapılandırmasında startup fail-fast.
9. **Test Senaryoları:** Gizli değişkenlerin maskeli kalması, feature flag değişiminde audit kaydı.
10. **Tamamlanma Kriterleri:** Docker Compose profilleri, CI hattı ve ortam kontrol ekranı doğrulanmış olmalı.

### Modül 24: Documentation & Onboarding *(Hedef Aşama: 11)*
1. **Amacı ve Kullanıcı Senaryoları:** Yeni tenant ve ekip üyeleri için adım adım kurulum kontrol listesi, entegrasyon rehberleri ve API/Postman dokümantasyon merkezi.
2. **Frontend Ekranları:** `OnboardingChecklistPage`, `DocsHubPage`.
3. **Backend Servisleri:** `OnboardingService`, `DocsArticleService`.
4. **API Endpointleri:** `GET /api/v1/docs-hub/articles`, `GET/PATCH /api/v1/onboarding/checklist`.
5. **Veritabanı Tabloları:** `onboarding_checklists`, `doc_articles`.
6. **Yetkilendirme Kuralları:** `docs:read`, `workspace:manage` (checklist güncelleme).
7. **Bağımlı Modüller:** 4, 14, 27.
8. **Hata Yönetimi:** Eksik dosya/makale için güvenli `404`.
9. **Test Senaryoları:** Onboarding adımı tamamlama ve durum kalıcılığı testi.
10. **Tamamlanma Kriterleri:** Tüm belgeler gerçek uygulama durumuyla tutarlı ve erişilebilir.

### Modül 25: Business Reporting & Analytics *(Hedef Aşama: 3 temel / 9 tam)*
1. **Amacı ve Kullanıcı Senaryoları:** Dönemsel satış/operasyon dönüşümleri, AI ajan tasarrufu, token maliyeti ve otomasyon ROI raporlarının üretilmesi ve dışa aktarılması.
2. **Frontend Ekranları:** `AnalyticsReportsPage`.
3. **Backend Servisleri:** `AnalyticsAggregationService`, `ReportExportService`.
4. **API Endpointleri:** `GET /api/v1/analytics/overview`, `POST /api/v1/analytics/reports/export`.
5. **Veritabanı Tabloları:** `analytics_snapshots`, `scheduled_reports`.
6. **Yetkilendirme Kuralları:** `analytics:read`.
7. **Bağımlı Modüller:** 1, 2, 3, 5, 10, 19.
8. **Hata Yönetimi:** Büyük tarih aralıklarında sayfalama/sınırlandırma (`max_days=365`).
9. **Test Senaryoları:** Tarih filtresi doğruluğu, tenant izolasyonu, CSV/JSON rapor çıktısı doğrulaması.
10. **Tamamlanma Kriterleri:** Gerçek veritabanı verilerinden türetilmiş analitik raporlar çalışıyor.

### Modül 26: AI Adoption & Training *(Hedef Aşama: 11)*
1. **Amacı ve Kullanıcı Senaryoları:** Şirket ekiplerinin AI ajanlarını güvenli kullanma, prompt yazma, HITL onay sorumlulukları ve benimseme oranlarının takibi.
2. **Frontend Ekranları:** `TrainingAcademyPage`, `AdoptionMetricsCard`.
3. **Backend Servisleri:** `TrainingProgressService`.
4. **API Endpointleri:** `GET /api/v1/training/modules`, `POST /api/v1/training/progress`.
5. **Veritabanı Tabloları:** `training_modules`, `adoption_progress`.
6. **Yetkilendirme Kuralları:** `training:read`.
7. **Bağımlı Modüller:** 14, 24, 25.
8. **Hata Yönetimi:** Geçersiz eğitim modülü ID'si için `404`.
9. **Test Senaryoları:** Eğitim tamamlama ilerlemesi ve departman bazlı benimseme yüzdesi hesabı.
10. **Tamamlanma Kriterleri:** Gerçek kullanıcı ilerleme kayıtları ve benimseme ölçümü çalışıyor.

### Modül 27: Integration Marketplace *(Hedef Aşama: 6)*
1. **Amacı ve Kullanıcı Senaryoları:** n8n, Make, Zapier, Google Workspace, WhatsApp Cloud API, Gemini ve MCP bağlayıcılarının kataloğunun görüntülenmesi, mod seçimi (`SIMULATION`/`SANDBOX`/`LIVE`), Vault referansı bağlama ve sağlık testi.
2. **Frontend Ekranları:** `MarketplaceCatalogPage`, `ConnectorConfigDrawer`.
3. **Backend Servisleri:** `MarketplaceCatalogService`, `ConnectorHealthService`.
4. **API Endpointleri:** `GET /api/v1/marketplace/connectors`, `POST /api/v1/marketplace/connectors/{id}/configure`, `POST /api/v1/marketplace/connectors/{id}/test`.
5. **Veritabanı Tabloları:** `marketplace_connectors`, `tenant_integrations`.
6. **Yetkilendirme Kuralları:** `integrations:read`, `integrations:manage`.
7. **Bağımlı Modüller:** 13, 14, 15, 18.
8. **Hata Yönetimi:** Vault anahtarı eksikse `LIVE` moda geçişi `422` ile engeller; bağlantı testinde açık kota/lisans bilgisini döner.
9. **Test Senaryoları:** Bağlayıcı yapılandırma, Vault referanssız `LIVE` mod engelleme, sağlık testi.
10. **Tamamlanma Kriterleri:** Tüm desteklenen bağlayıcılar gerçek adaptörlerle eşleşir ve modunu dürüstçe gösterir.

### Modül 28: NEXORA AI Reliability Lab *(Planlanan Birinci Sınıf Modül — Aşama 7 Mimari Kararı, Hedef Aşama: 8–10)*
1. **Amacı ve Kullanıcı Senaryoları:** NEXORA'nın AI İş Otomasyonu, Güvenlik ve Güvenilirlik Platformu vizyonu doğrultusunda; AI ajan güvenilirliği, model çıktı kalitesi, halüsinasyon/kaynak bağlılığı (groundedness), prompt injection direnci, yetkisiz araç çalıştırma engelleme, veri sızıntısı (PII/Vault/çapraz tenant), iş akışı hata/kurtarma, entegrasyon kararlılığı, gecikme/token/maliyet regresyonu ve kanıta dayalı değerlendirme raporlarının sistematik olarak üretilmesi.
2. **Frontend Ekranları *(Planlanan)*:** `ReliabilityLabPage` (Senaryo Koşucusu, Regresyon Fark Matrisi, Kanıt Raporu Görüntüleyici & Dışa Aktarım).
3. **Backend Servisleri *(Planlanan, Bağımsız Yeniden Kullanılabilir Çekirdek)*:** `ReliabilityScenarioRunner`, `ReliabilityScorerRegistry`, `EvidenceReportBuilder` (yalnızca tip güvenli `Protocol` arayüzlerine bağımlı) + `targets/` altında ince NEXORA modül adaptörleri.
4. **API Endpointleri *(Planlanan)*:** `CRUD /api/v1/reliability-lab/suites`, `POST /api/v1/reliability-lab/runs`, `GET /api/v1/reliability-lab/runs/{id}/report`, `POST /api/v1/reliability-lab/compare`.
5. **Veritabanı Tabloları *(Planlanan)*:** `reliability_suites`, `reliability_runs`, `reliability_findings`, `reliability_reports`.
6. **Yetkilendirme Kuralları:** `reliability_lab:read`, `reliability_lab:run` (`SIMULATION` varsayılan); `reliability_lab:run_external` (`SANDBOX`/`LIVE` için açık yönetici onayı gerekir).
7. **Bağımlı Modüller & Entegrasyon Noktaları:** 5 (AI Agent Engine), 6 (RAG Knowledge), 7 (Prompt Studio), 8 (AI Evaluation), 9 (MCP Gateway), 10 (Workflow Center), 11/12/20 (Communication Hub), 13 (API/Webhook Hub), 18 (Audit Trail), 22 (Security Testing), 25 (Business Intelligence).
8. **Hata Yönetimi:** Tüm test koşuları varsayılan `SIMULATION` yalıtımında çalışır, tenant iş verilerini değiştirmez; her rapor `SIMULATION`/`SANDBOX`/`LIVE` etiketi ve veri seti hash'i taşır.
9. **Test Senaryoları:** Prompt injection paketi, MCP yetkisiz araç & onay replay testi, PII/secret sızıntı taraması, iş akışı hata/idempotency fırtınası ve regresyon kapısı eşik testi.
10. **Tamamlanma Kriterleri:** Ayrıntılı mimari sınırlar, faz planı ve kabul kriterleri `docs/architecture/NEXORA_AI_RELIABILITY_LAB_BLUEPRINT.md` belgesinde tanımlanmıştır.

---

## 30 CV & İş Başvurusu Beceri Kanıtı Matrisi

> **Dürüstlük Notu:** Aşama 2 ve Aşama 3 kapsamında gerçek olarak uygulanıp test edilen beceriler `Doğrulandı (SQLite)` veya `Kısmen Doğrulandı` olarak işaretlenmiştir; henüz kodlanmayan beceriler `Planlandı` olarak kalır.

| # | Beceri | İlgili Modül(ler) | Üretilecek Uygulama Kanıtı | Doğrulama Testi | Hedef Aşama | Durum |
|---|---|---|---|---|---|---|
| 1 | n8n | 10, 27 | `n8n` webhook & REST adaptörü + örnek workflow JSON | E2E Workflow 2 + Sandbox/Sim testi | 6 | Planlandı |
| 2 | Make | 10, 27 | `MakeAdapter` + 1.000 kredi kota takibi | Integration + Contract testi | 6 | Planlandı |
| 3 | Zapier | 10, 27 | `ZapierAdapter` (2 adımlı webhook sözleşmesi) | Integration + Contract testi | 6 | Planlandı |
| 4 | REST API | Tümü (1–27) | FastAPI `/api/v1` + OpenAPI 3.1 + RFC 7807 | 24 backend pytest (Aşama 2–3) | 2–10 | Kısmen Doğrulandı (Aşama 2–3) |
| 5 | Webhooks | 11, 13 | HMAC-SHA256 gelen/giden webhook merkezi + SSRF koruması | Webhook imza & replay testleri | 6–7 | Planlandı |
| 6 | JSON Validation & Transformation | 5, 7, 10, 19 | Pydantic v2 şemaları + CSV sütun eşleme ve doğrulama | `test_health_and_validation`, `test_data_management` | 2–4 | Kısmen Doğrulandı (Aşama 2–3) |
| 7 | Postman | 13, 24 | `postman/` koleksiyonu + ortam şablonu | Postman/Contract doğrulaması | 10 | Planlandı |
| 8 | WhatsApp Business API | 11 | `WhatsAppCloudAdapter` + Meta `X-Hub-Signature-256` | E2E Workflow 1 (`SIMULATION`/Meta Sandbox) | 7 | Planlandı |
| 9 | CRM Integration | 2, 10, 11 | CRM servisleri (`crm_*`), lead dönüşümü ve pipeline | `test_crm.py`, `test_stage3_e2e_integration.py` | 3, 6, 7 | Doğrulandı — Çekirdek CRM (Aşama 3 SQLite) |
| 10 | Google Workspace API | 10, 27 | Gmail taslak + Google Sheets adaptörü (OAuth PKCE/Vault) | Integration + Workflow 2 E2E | 6 | Planlandı |
| 11 | MCP | 9 | Resmi `modelcontextprotocol/python-sdk` sunucu & Gateway | Workflow 4 E2E + izin/HITL testi | 5 | Planlandı |
| 12 | SQL | Tümü (1–27) | SQLAlchemy 2.x + Alembic (`0001`, `0002`) + SQL agregatları | `test_migrations.py`, `test_dashboard_and_reports.py` | 2–9 | Kısmen Doğrulandı (SQLite; Postgres CI'da) |
| 13 | JavaScript | Frontend (1–27) | React + TypeScript + Vite SPA (10 ekran) | `tsc`, `eslint`, `vitest` (5/5), `vite build` | 2–10 | Kısmen Doğrulandı (Aşama 2–3) |
| 14 | RAG | 6 | Chunking, embedding, pgvector/SQLite arama, kaynak atıfı | Workflow 3 E2E + Faithfulness eval | 4 | Planlandı |
| 15 | AI Agents & Orchestration | 5 | Tekli & Multi-Agent Supervisor/Specialist motoru | Workflow 5 E2E + adım izleme testi | 4 | Planlandı |
| 16 | Prompt Engineering | 7 | Sürümlü prompt kayıt defteri + delimiter şablonları | Prompt rendering + eval terfi kapısı | 4 | Planlandı |
| 17 | AI Evaluation | 8 | Golden dataset değerlendirici & regresyon skoru | Eval suite (`pytest -m evaluation`) | 4 | Planlandı |
| 18 | AI Guardrails | 5, 7, 22 | Prompt injection tarayıcı, şema & PII filtresi | Adversarial injection test seti | 4, 8 | Planlandı |
| 19 | Human-in-the-Loop | 16, 9, 10, 11 | Onay kuyruğu, öz-onay yasağı, TTL, devam ettirme | HITL yarış/onay/red E2E testleri | 2, 5, 8 | Planlandı |
| 20 | Error Handling | 17 | RFC 7807 hata yönetimi + transactional import rollback | `test_health_and_validation`, `test_data_management` | 9 | Kısmen Doğrulandı (Aşama 2–3) |
| 21 | Logging & Audit Trail | 18 | JSON logger + secret redaction + hash-zincirli audit | `test_audit.py`, `test_stage3_e2e_integration.py` | 2, 9 | Doğrulandı — Çekirdek (Aşama 2–3 SQLite) |
| 22 | Authentication & OAuth | 14, 15 | Argon2id, JWT rotation/replay, RBAC, AES-256-GCM Vault | `test_auth_and_rbac.py`, `test_vault.py` | 2, 6 | Doğrulandı — Auth/RBAC/Vault (Aşama 2–3) |
| 23 | Docker | 23 | Çok profilli `Dockerfile` & `docker-compose.yml` | Container build + sağlık testi (CI/opt-in) | 2, 12 | Planlandı |
| 24 | Cloud Deployment | 23 | GitHub Actions CI (`ci.yml`) & dağıtım rehberleri | `ci.yml` YAML doğrulaması | 2, 12 | Kısmen Doğrulandı (CI YAML) |
| 25 | Monitoring & Observability | 21 | `/health/live`, `/health/ready`, `X-Request-ID` | `test_health_and_validation.py` | 9 | Kısmen Doğrulandı (Aşama 2) |
| 26 | Voice AI | 12 | Ses oturumu backend'i + Web Speech/Simülasyon konsolu | Voice session API + UI testi | 7 | Planlandı |
| 27 | CRM/ERP Integration | 2, 3, 19 | CRM + Business Ops + güvenli CSV içe/dışa aktarım | `test_crm`, `test_operations`, `test_data_management` | 3 | Doğrulandı (Aşama 3 SQLite) |
| 28 | Business Process Mapping | 3, 10 | Kontrollü görev iş akışı + satış pipeline durum makinesi | `test_crm`, `test_operations` | 3, 6 | Doğrulandı — Aşama 3 Akışları (SQLite) |
| 29 | Technical Documentation | 24 + Kök Belgeler | 12 kök belge, dağıtım rehberleri, `docs/prompt-library/` | Doğrulandı (Aşama 1–3) | 1, 11 | Kısmen Doğrulandı (Aşama 1–3) |
| 30 | AI Adoption & Training | 26 | Uygulama içi eğitim modülleri & benimseme ölçümü | Training progress & metrik testleri | 11 | Planlandı |
