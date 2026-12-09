# CHANGELOG.md

Bu proje [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) ve [Semantic Versioning](https://semver.org/) standartlarını izler.

---

## [Unreleased — Product Completion & Commercial Readiness] - 2026-12-08

### Added & Hardened (Aşama 12 Sonrası Ürün Tamamlama)
- **Native Gemini Function Calling (`google-genai 1.75.0`):** `sanitize_json_schema_for_gemini`, `AutomaticFunctionCallingConfig(disable=True)`, çok turlu kayıpsız `provider_history` (`thought_signature` + `FunctionResponse`), tüm yerleşik araç argümanlarında `extra="forbid"`, yapılandırılmış çıktı + araç çağrısı uyumu, Windows sistem CA TLS doğrulaması, sınırlı `503` retry (`429` yeniden denenmez), `AgentsPage.tsx` Live Execution & Tool-Call Inspector (`LIVE-01–LIVE-07`, `gemini-3.5-flash-lite` ile 7/7 doğrulandı).
- **Modül 28 — AI Reliability Lab Canlı Gemini Kapısı & Release Gate UI:** Yerleşik `rl-gemini-live-acceptance` (`LIVE-01–LIVE-07`, `LIVE_GEMINI_ACCEPTANCE`) paketi, izole geçici in-memory SQLite + sentetik PII-free `NexoraLiveGeminiTargetBundle`, `429 RESOURCE_EXHAUSTED` kota dürüstlüğü (`NOT_TESTED`/`BLOCKED`), `/api/v1/reliability-lab/release-gate` içinde `SIMULATION` vs `LIVE` kesin ayrımı ve `ReliabilityLabPage.tsx` üzerinde Release Gate Özeti + sürüm/koşu kimliği/zaman/SHA-256 kanıt görünürlüğü.
- **Merkezi TR/EN Yerelleştirme & Sistem Tanılama (`frontend/src/shared/i18n/`):** Kalıcı (`localStorage`) Türkçe/İngilizce dil seçici (Ayarlar + üst çubuk + giriş/kayıt), tüm 28 sayfa/menü/hata/boş durum bileşenlerinde dil uyumu ve aksiyon odaklı kullanıcı yönlendirmesi; `/api/v1/system/environment` ve `SettingsPage.tsx` üzerinde NEXORA sürümü, build numarası, çalışma modu, API adresi, yerel geliştirme portu, canlı backend sağlık/DB bağlantısı ve aktif AI sağlayıcısı görünürlüğü.
- **`.env` Virgüllü Liste Düzeltmesi:** `config.py` içinde `CORS_ORIGINS` ve allowlist alanlarına `NoDecode` eklenerek `.env.example` dosyasından doğrudan kopyalanan `.env` dosyalarıyla sorunsuz başlangıç sağlandı.
- **Portföy Vitrini & Ticari Hazırlık Belgeleri:** Gerçek NEXORA arayüzünden sentetik verilerle alınmış 12 ürün ekran görüntüsü (`docs/screenshots/01..12_*.png`), `docs/screenshots/PORTFOLIO_SHOWCASE.md` (lisans seçenekleri analizi dahil, `LICENSE` proje sahibinin onayına bırakıldı), `docs/architecture/COMMERCIAL_READINESS_AND_WEBSITE_PLAN.md` (Stitch/Figma Make web sitesi ekran planı dahil) ve güncellenmiş `README.md`, `MODULE_REGISTRY.md`, `docs/testing/README.md`, `.gitignore` (`*.bak`).

## [0.12.0-stage12] - 2026-12-08

### Final Acceptance & Controlled Local Release (Aşama 12)
- **Sürüm Hizalama:** `backend/app/core/config.py` içindeki `app_version` değeri `0.12.0-stage12` olarak güncellendi.
- **Tam Kabul Doğrulaması:** 71/71 backend pytest (Aşama 2–11 + Alembic `0001`–`0008`), 28/28 frontend Vitest, `ruff`, `mypy` (168 dosya), `bandit`, `tsc`, `eslint`, `vite build`, izole geçici SQLite migrasyon + gerçek Uvicorn HTTP `/api/v1/health/live` & `/health/ready` (`200 OK`), `nexora-reliability-lab run --suite all` (`exit 0`), CI YAML ve sır taraması geçildi.
- **Sürüm Belgeleri:** `README.md`, `DEVELOPMENT_ROADMAP.md` ve `CHANGELOG.md` dürüst sınırlamalar (SQLite yerel çalışma zamanı, CI PostgreSQL kapsamı, `NOT_TESTED` harici canlı sağlayıcılar ve proje sahibine bırakılan `LICENSE` seçimi) ile güncellendi.

## [0.11.0-stage11] - 2026-12-08

### Added & Updated (Aşama 11 — Documentation & Reusable Integration Library)
- **Reusable Integration Library (`backend/app/modules/integrations/sdk.py`):** Mevcut SSRF-güvenli HTTP, `IdempotencyService`, sabit zamanlı `HMAC-SHA256` + replay penceresi webhook doğrulaması, Modül 17 `RetryPolicy`/hata sınıflandırma/backoff, PII/sır redaksiyonlu loglama, düz metin sır reddi (`IntegrationAdapterConfig`), yetenek/mod beyanı (`IntegrationCapabilityDeclaration`) ve deterministik `SimulationIntegrationFixtureAdapter` fikstürünü tek temiz SDK cephesinde birleştirdi; `backend/tests/test_integration_sdk.py` eklendi.
- **Pratik Entegrasyon Kılavuzları (`docs/integrations/INTEGRATION_GUIDES.md`, `docs/integrations/README.md`):** REST API, Signed Webhooks, MCP Gateway, n8n, Make, Zapier, WhatsApp Business ve Voice AI için çalışan yetenekler, yapılandırma, RBAC izinleri, Vault sırları, `SIMULATION`/`SANDBOX`/`LIVE` durumu ve test edilmemiş dış sınırlar açıkça belgelendi.
- **Geliştirici Deneyimi & Belge Denetimi (`docs/user-guide/DEVELOPER_GUIDE.md`, `.env.example`, `INTEGRATION_STANDARDS.md`, `docs/user-guide/README.md`, `docs/testing/README.md`, `README.md`):** `.env.example` gerçek `backend/app/core/config.py` alanlarıyla (AES-256-GCM + Aşama 4–9 bayrakları) hizalandı; eski Aşama 1/6 notları düzeltildi ve gerçek komutlara dayalı kurulum/test/sorun giderme rehberi eklendi.

## [0.10.0-stage10] - 2026-12-08

### Added (Aşama 10 — Comprehensive E2E Verification, Security Regression, RL-3 & Hardened CLI)
- **Modül 28 — NEXORA AI Reliability Lab (RL-3):** Çoklu modül uçtan uca koruma zinciri (`MULTI_MODULE_E2E`) ve çapraz tenant yalıtımı (`TENANT_ISOLATION`) değerlendiricileri, yerleşik 8 vakalı `rl3-e2e-security-and-release-gate` paketi, yapılandırılmamış canlı sağlayıcı vakaları için dürüst `NOT_TESTED` sınıflandırması ve tüm yerleşik RL-1/RL-2/RL-3 paketlerini kanıt SHA-256 bağlantılarıyla toplayan `GET /api/v1/reliability-lab/release-gate` uç noktası.
- **Sertleştirilmiş Reliability Lab CLI (`backend/app/modules/reliability_lab/cli.py`):** `argparse` tabanlı `list-suites`, `run` ve `compare` komutları; katı regex ve `..` yol geçişi doğrulaması, sıfır shell/eval yürütmesi, RBAC rol yetkisi denetimi, çevrimdışı `SIMULATION` zorunluluğu, PII/sır redaksiyonlu JSON/Markdown/SHA-256 rapor yazımı ve öngörülebilir çıkış kodları (`0`/`1`/`2`/`3`).
- **Kapsamlı E2E, Güvenlik Regresyonu & Frontend Yolculuk Testleri:** 15 senaryolu uçtan uca platform testi (`test_stage10_e2e_platform.py`), güvenlik regresyonu ve CLI kötüye kullanım testi (`test_stage10_security_and_cli.py`) ve 5 gerçek `jsdom` React kullanıcı yolculuğu testi (`stage10FrontendJourneys.test.tsx`).

## [0.9.0-stage9] - 2026-12-08

### Added (Aşama 9 — Reliability & Observability + AI Reliability Lab RL-2 + BI Entegrasyonu)
- **Modül 17 — Reliability & Error Handling Center:** Sınırlı yeniden deneme (üstel geri çekilme + jitter), `CLOSED`/`OPEN`/`HALF_OPEN` devre kesici kayıt defteri, korelasyon kimlikli kırmızı-maskeli hata olayları, idempotent olmayan işlemler için kör retry koruması (`attempts_made=1` ve DLQ manuel retry `422`), Dead-Letter Queue (DLQ) güvenli yeniden deneme/eleme ve replay koruması (`409`), Modül 20 eskalasyon bildirimleri ve yerel güvenli politika simülatörü (`/api/v1/reliability`).
- **Modül 21 — Monitoring & Observability:** Hafif bellek içi istek telemetri toplayıcısı (`RequestTelemetryCollector`, üst sınır `2000` örnek, sıfır PII), en az 5 örnek şartlı dürüst p50/p95/p99 gecikme hesabı, uç nokta sağlık durumu, iş akışı/AI/MCP/entegrasyon/DLQ/bildirim özetleri, organizasyon kapsamlı model fiyat kayıt defteri (`GET/POST /api/v1/observability/pricing`), fiyat yokken dürüst `UNKNOWN` maliyet raporlaması ve `MEASURED`/`CALCULATED`/`ESTIMATED`/`UNAVAILABLE` metrik kaynak sınıflandırması.
- **Modül 28 — NEXORA AI Reliability Lab (RL-2):** RL-1 paketleriyle tam geriye dönük uyumlu `PERFORMANCE_LATENCY`, `TOKEN_AND_COST`, `RELIABILITY_RETRY_DLQ` ve izole simülasyon `CHAOS_PROBE` değerlendiricileri; yerleşik `rl2-performance-cost-chaos` (8 vaka) paketi; `PROMOTE`/`HOLD_REVIEW`/`BLOCK_RELEASE` sürüm kapısı kararları; tarihsel trend uç noktası (`GET /api/v1/reliability-lab/trends`); `POST /compare` içinde `latency_p95_delta_ms`, `token_delta`, `cost_delta_usd` regresyon farkları ve Markdown kanıt raporunda RL-2 telemetri özeti.
- **Executive Dashboard & Business Reporting Entegrasyonu:** `GET /api/v1/dashboard/summary` içine gerçek `reliability_and_ai` bölümü + `metric_provenance` haritası; `GET /api/v1/reports/reliability-and-ai` ve denetimli CSV dışa aktarım (`/export`), sıfır uydurma ROI.
- **Alembic Migrasyonu `0008_stage9_reliability_observability_rl2`:** 4 yeni tablo (`reliability_error_events`, `dead_letter_jobs`, `circuit_breaker_states`, `reliability_lab_model_pricing`) ve `reliability_runs.metrics_json` sütunu (`0001`–`0008` round-trip doğrulandı).
- **Frontend & Kılavuz:** `/reliability` (`ReliabilityCenterPage`), `/observability` (`ObservabilityPage`), güncellenmiş `/reliability-lab`, `/dashboard` ve `/reports` ekranları, `stage9ReliabilityObservability.test.ts` ve `docs/user-guide/STAGE9_RELIABILITY_OBSERVABILITY_GUIDE.md`.

## [0.8.0-stage8] - 2026-12-08

### Added (Aşama 8 — Unified Human Approval Center, Security Testing Center & NEXORA AI Reliability Lab RL-1)
- **Modül 16 — Unified Human Approval Center:** MCP Gateway, Workflows, WhatsApp, Voice CRM ve manuel yüksek riskli işlemler için tek merkezi onay kuyruğu; `PENDING`/`APPROVED`/`REJECTED`/`EXPIRED`/`CANCELLED`/`CONSUMED` yaşam döngüsü, değişmez olay zaman çizelgesi, öz-onay engelleme (`403`), SHA-256 yük bağlama ve replay koruması (`409`), eskalasyon (Modül 20 bildirimli), süre aşımı taraması (`sweep-expired`) ve başarısız alt modül geri çağrısı için sınırlı retry.
- **Modül 22 — Internal Security Testing Center:** 10 kontrollü dahili güvenlik kategorisi (RBAC matrisi, çapraz tenant/IDOR, SSRF, prompt injection, yetkisiz araç yürütme, dosya yükleme/CSV formül, webhook HMAC/replay, PII/sır redaksiyonu, onay atlatma/replay, audit zincir bütünlüğü); harici hedef yasaklı, yürütülmeyen kontroller dürüstçe `NOT_TESTED` (`executed=false`) etiketli; `rag/chunking.py` prompt injection kuralları güçlendirildi.
- **Modül 28 — NEXORA AI Reliability Lab (RL-1):** `ReliabilityTargetBundle` protokol yalıtımlı ilk çalışan sürüm; yerleşik çevrimdışı RL-1 paketleri (`rl1-security-and-safety`, `rl1-groundedness-and-reliability`) ve özel bildirimsel paket kaydı; prompt injection, yetkisiz araç, PII sızıntısı, onay atlatma/replay, groundedness/halüsinasyon çekinmesi ve iş akışı kurtarma değerlendiricileri; SHA-256 özetli kırmızı-maskeli JSON+Markdown kanıt raporları ve baz-aday regresyon karşılaştırması.
- **Alembic Migrasyonu `0007_stage8_approvals_security_reliability`:** 8 yeni tablo (`unified_approval_requests`, `unified_approval_events`, `security_test_runs`, `security_test_results`, `reliability_suites`, `reliability_runs`, `reliability_case_results`, `reliability_reports`).
- **Frontend & Kılavuz:** `/approvals`, `/security-testing`, `/reliability-lab` React + TypeScript ekranları, `stage8GovernanceLab.test.ts` ve `docs/user-guide/STAGE8_GOVERNANCE_RELIABILITY_GUIDE.md`.

## [0.7.0-stage7] - 2026-12-08

### Added (Aşama 7 — Communication Integrations & AI Reliability Lab Blueprint)
- **Modül 11 — WhatsApp Business Communication Hub:** Sağlayıcıdan bağımsız adaptör arayüzü + resmi Meta Cloud API sözleşmesine uyumlu `MetaWhatsAppCloudAdapter` (`SIMULATION` varsayılan, `SANDBOX`/`LIVE` için `WHATSAPP_EXTERNAL_ENABLED=false` kapısı), Vault destekli `hub.challenge` GET doğrulaması ve `X-Hub-Signature-256` POST HMAC doğrulaması, replay penceresi, hız/boyut sınırları, Aşama 6 `IdempotencyService` ile eşzamanlı `wamid` tekilleştirme, 24 saatlik müşteri penceresi & onaylı şablon politikası, opt-out (`STOP`) engellemesi, CRM eşleştirme & aktivite kaydı, RAG + AI Agent entegrasyonu, insan onayı kuyruğu (`PENDING_APPROVAL`), teslimat durumu ilerlemesi (`sent`→`delivered`→`read`/`failed`) ve sınırlı yeniden deneme.
- **Modül 12 — Voice AI & Telephony Operations:** Değiştirilebilir `STTProvider`/`TTSProvider`/`TelephonyProvider` adaptörleri (`SimulationSTTAdapter`, `SimulationTTSAdapter`, `SimulationTelephonyAdapter`), zorunlu rıza kapısı (`403`), magic-byte ve boyut doğrulamalı yerel ses dosyası (`.wav`/`.mp3`/`.ogg`/`.txt`) transkripsiyonu, otomatik PII maskeleme (`[REDACTED_*]`), niyet çıkarımı, özetleme, AI yanıt taslağı, insan onaylı CRM `CALL` aktivitesi kaydı ve insan devri (`VOICE_ALERT` bildirimiyle).
- **Modül 20 — Omnichannel Notification Center:** Uygulama içi, Aşama 6 giden webhook, `SIMULATION` e-posta, WhatsApp ve ses uyarısı kanalları; okundu/okunmadı durumu, teslimat ve sınırlı yeniden deneme günlüğü, kullanıcı kanal tercihleri ve susturulmuş kategoriler; Aşama 6 `emit_notification_event` iş akışı eylemi doğrudan Modül 20'ye bağlandı.
- **Gelecek Mimari Kararı — Modül 28 (`NEXORA AI Reliability Lab`):** Birinci sınıf planlanan modül olarak `MODULE_REGISTRY.md`, `ARCHITECTURE.md`, `DEVELOPMENT_ROADMAP.md`, Capability Catalog ve `docs/architecture/NEXORA_AI_RELIABILITY_LAB_BLUEPRINT.md` belgelerine kaydedildi.
- **Alembic Migrasyonu `0006_stage7_communication_hub`:** 10 yeni tablo (`notifications`, `notification_deliveries`, `notification_preferences`, `whatsapp_accounts`, `whatsapp_templates`, `whatsapp_consents`, `whatsapp_conversations`, `whatsapp_messages`, `voice_sessions`, `voice_transcript_segments`).
- **Frontend & Kılavuz:** `/whatsapp`, `/voice`, `/notifications` React + TypeScript ekranları, `stage7Communication.test.ts` ve `docs/user-guide/STAGE7_COMMUNICATION_GUIDE.md`.

## [0.6.0-stage6] - 2026-12-08

### Added (Aşama 6 — Workflow Automation, API & Webhook Hub, Integration Marketplace)
- **Modül 10 — Workflow Automation Center:** Sürümlü ve yayınlandıktan sonra değişmez (`409`) iş akışları, 5 tetikleyici türü (`MANUAL`, `INBOUND_WEBHOOK`, `INTERNAL_EVENT`, `SCHEDULED` sözleşmesi/`PENDING_SCHEDULER`, `EXTERNAL_INTEGRATION`), 12 güvenli eylem kataloğu (keyfi Python/shell/SQL yok), `eval` içermeyen deterministik koşul değerlendiricisi (`equals`, `not_equals`, `gt`, `lt`, `contains`, `exists`, `and`, `or`, `not`), DFS döngü tespiti, ortam ayrımı (`SIMULATION`/`LOCAL`/`SANDBOX`/`LIVE`), tek kullanımlık bağlı insan onayı kapıları, adım düzeyi yürütme izleri ve iptal desteği.
- **Modül 13 — API & Webhook Integration Hub + Idempotency:** Vault destekli (`NONE`/`API_KEY_VAULT`/`BEARER_VAULT`) ve SSRF/DNS-rebinding/TLS/redirect/metot/boyut korumalı REST API bağlayıcıları; sabit zamanlı `HMAC-SHA256` imzalı gelen/giden webhook'lar, `±300s` replay penceresi, organizasyon kapsamlı eşzamanlı-güvenli `IdempotencyService` (`DUPLICATE` vs `409 Conflict`) ve yalnızca idempotent giden çağrılar için sınırlı yeniden deneme.
- **Modül 27 — Integration Marketplace & Otomasyon Adaptörleri (`n8n`, `Make`, `Zapier`):** 11 kategorili dürüst iş entegrasyon kataloğu (genel REST bağlayıcısı ile özel satıcı entegrasyonları açıkça ayrıldı), n8n SUL uyumlu dış motor adaptörü, Make Custom Webhook/Token adaptörü ve Zapier Catch Hook adaptörü (harici çağrılar varsayılan kapalı).
- **Alembic Migrasyonu `0005_stage6_workflow_automation`:** 10 yeni tablo; `0001`–`0005` `upgrade head → downgrade base → upgrade head` doğrulandı.
- **Frontend, Capability Catalog & Prompt Library:** `/workflows`, `/integrations`, `/marketplace` React + TypeScript ekranları, dürüst Capability Catalog kayıtları, `docs/prompt-library/PROMPT-018`..`PROMPT-024` ve `docs/user-guide/STAGE6_AUTOMATION_GUIDE.md`.

## [0.5.0-stage5] - 2026-12-08

### Added (Aşama 5 — MCP Gateway, Server/Client Integration & Tool Governance)
- **Modül 9 — MCP Gateway (İstemci & Güven Yaşam Döngüsü):** Resmi Python MCP SDK (`mcp==2.3.0`) üzerinde `STREAMABLE_HTTP` (HTTPS + `MCP_REMOTE_ALLOWED_HOSTS` + DNS-rebinding/SSRF koruması + `verify_tls=True` + kör redirect engeli), varsayılan kapalı `STDIO` (yalnızca mutlak izinli çalıştırılabilir dosya, shell/enjeksiyon engeli) ve yerel protokol testi için `LOCAL_IN_MEMORY_TEST` desteği; `DRAFT`→`PENDING_REVIEW`→`APPROVED`→`CONNECTED`/`DISABLED` yaşam döngüsü ve Secrets Vault referansı.
- **Araç Keşfi & Şema Kayması Koruması:** `<sunucu_slug>::<arac_adi>` ad uzayıyla çakışma engelleme, güvenilmez şema/açıklama doğrulama ve prompt-injection işaretlemesi, yeni araçların varsayılan `DISABLED` gelmesi, SHA-256 `schema_fingerprint` değişiminde otomatik kapatma ve yeniden doğrulama zorunluluğu.
- **6-Kademeli Risk Politikası & Tek Kullanımlık Bağlı Onaylar:** `READ_ONLY`, `LOW_RISK_WRITE`, `SENSITIVE_WRITE`, `DESTRUCTIVE`, `EXTERNAL_COMMUNICATION`, `FINANCIAL_OR_HIGH_IMPACT` sınıfları; `ALLOW`/`DENY`/`REQUIRE_APPROVAL` merkezi politika motoru; argüman hash (`arguments_sha256`), şema parmak izi, TTL ve tek kullanımlık tüketimle argüman değiştirme, replay, süre aşımı ve yetki geri alımı koruması.
- **NEXORA Dışa Açık MCP Sunucusu (`LOCAL_ONLY`):** Yalnızca 5 izinli salt-okunur iş yeteneği (`crm_search_companies`, `ops_list_tasks`, `dashboard_summary`, `rag_search_knowledge`, `business_report_sales_pipeline`), ayrı exposure izin listesi, çağıran RBAC + tenant izolasyonu ve Audit Trail kaydı.
- **Agent Engine Entegrasyonu:** `AgentToolExecutor` onaylı, etkin, organizasyon/çalışma alanı kapsamlı ve açıkça izin verilen `mcp::<slug>::<tool>` araçlarını merkezi politika ve onay kapıları üzerinden çalıştırır.
- **Alembic Migrasyonu `0004_stage5_mcp_gateway`:** 5 yeni tablo (`mcp_servers`, `mcp_discovered_tools`, `mcp_approval_requests`, `mcp_executions`, `mcp_exposure_policies`); `upgrade head → downgrade base → upgrade head` doğrulandı.
- **Frontend, Capability Catalog & Prompt Library:** `/mcp` ekranı (Dashboard, Servers, Tool Registry, Executions & Approvals, Outbound Exposure), dürüst Capability Catalog kayıtları, `docs/prompt-library/PROMPT-013`..`PROMPT-017` ve `docs/user-guide/STAGE5_MCP_GATEWAY_GUIDE.md`.

## [0.4.0-stage4] - 2026-12-08

### Added (Aşama 4 — AI Core, Agent Engine & Knowledge Intelligence)
- **Modül 5 — AI Agent Engine & İş Akışı 5 (Multi-Agent Operations):** Sağlayıcıdan bağımsız `LLMProvider` arayüzü, çevrimdışı deterministik `SimulationLLMProvider`, resmi `google-genai` SDK tabanlı `GeminiLLMProvider` (sessiz fallback yok, eksik `GEMINI_API_KEY` için `HTTP 422`), Pydantic yapısal çıktı doğrulaması, izin kontrollü `AgentToolExecutor` (`crm_search_companies`, `ops_list_tasks`, `rag_search_knowledge`, insan onayı kapılı `ops_create_followup_task`), `max_rounds`/`max_tool_calls`/timeout sınırları, kontrollü Koordinatör→Uzman çoklu ajan delegasyonu ve yıkıcı işlem bloklaması (`BLOCKED_APPROVAL_REQUIRED`).
- **Modül 6 — RAG Knowledge System & İş Akışı 3 (Document Intelligence):** Metin/ikili/boyut doğrulaması, sınırlı chunking, takılabilir `EmbeddingProvider` (`DeterministicHashEmbeddingProvider` + opsiyonel `GeminiEmbeddingProvider`), SQL düzeyinde tenant + workspace izole `SQLiteVectorStore` ve PostgreSQL/CI için `PgVectorStore` adaptörü, metadata filtreleme, `<UNTRUSTED_RETRIEVED_DOCUMENT>` prompt-injection karantina sınırları, dürüst `NO_RELEVANT_RESULTS` yanıtı, yeniden indeksleme ve silme yaşam döngüsü.
- **Modül 7 — Prompt Engineering Studio:** Sürümlü prompt şablonları (`DRAFT`/`PUBLISHED`/`ARCHIVED`), yayınlanan sürümlerin değişmezliği (`409 Conflict`), prompt içinde API anahtarı ve kod çalıştırma etiketi engellemesi, güvenli yalnızca-veri `{{degisken}}` şema doğrulaması ve render, `unified_diff` sürüm karşılaştırması ve kontrollü test koşusu.
- **Modül 8 — AI Evaluation & Testing:** Değerlendirme veri setleri, test senaryoları, çevrimdışı tekrarlanabilir değerlendirme koşuları (anahtar kelime, yapısal JSON, araç çağrısı, kaynak atfı, prompt-injection güvenliği), sürüm regresyon karşılaştırması ve dürüst `SIMULATION_BASED` / `REAL_PROVIDER` etiketlemesi.
- **Alembic Migrasyonu:** `0003_stage4_ai_core` (13 yeni Aşama 4 tablosu; `upgrade head` → `downgrade base` → `upgrade head` SQLite üzerinde doğrulandı).
- **Frontend & Capability Catalog:** `/agents`, `/knowledge`, `/prompts`, `/evaluations` React + TypeScript ekranları, RBAC navigasyonu ve dürüst `SIMULATION` / `works_offline` Capability Catalog kayıtları.
- **Prompt Library & Kullanıcı Kılavuzu:** `docs/prompt-library/PROMPT-007`..`PROMPT-012` ve `docs/user-guide/STAGE4_AI_CORE_GUIDE.md` eklendi.

## [0.3.0-stage3] - 2026-12-08

### Added (Aşama 3 — Business Management & Operational Intelligence)
- **Modül 2 — CRM Management:** `crm_companies`, `crm_contacts`, `crm_leads`, `crm_opportunities` (Decimal parasal alanlar), `crm_activities`; yinelenen kayıt tespiti, atomik lead→fırsat dönüşümü, kontrollü pipeline aşama geçişleri, arama/sıralama/sayfalama, arşivleme ve audit kayıtları.
- **Modül 3 — Business Operations Management:** `ops_workflows`, `ops_projects`, `ops_tasks` (alt görev / subtask destekli), `ops_task_comments`, `ops_task_activities`, `ops_notification_events` (`SIMULATION_INTERNAL`, harici teslim iddiası yok); kontrollü iş akışı durum geçişleri, vadesi geçmiş görev tespiti, yetkili görev ataması.
- **Modül 19 — Data Management:** Güvenli UTF-8 CSV önizleme, sütun eşleme, atomik transactional içe aktarma/rollback, yinelenen kayıt politikası (`SKIP`/`ERROR`), path traversal ve magic-byte doğrulaması, CSV formül enjeksiyonuna karşı korumalı (`'`) dışa aktarım ve audit kaydı.
- **Modül 1 — Executive Dashboard:** Canlı SQL agregasyonları (`GET /api/v1/dashboard/summary`), ekip iş yükü, son aktiviteler, dürüst boş durum ve tarihsel dönem karşılaştırma açıklamaları.
- **Modül 25 — Business Reporting & Analytics:** 5 standart iş raporu (`sales-pipeline`, `lead-conversion`, `accounts`, `task-performance`, `operational-summary`), 365 gün tarih filtresi doğrulaması, şeffaf metrik tanımları, kullanılamayan metrik açıklamaları ve denetimli CSV dışa aktarımı.
- **Alembic Migrasyonu:** `0002_stage3_business` (`upgrade head` ve `downgrade base` round-trip doğrulandı).
- **Capability Catalog & Frontend:** 7 Aşama 3 iş yeteneği `LIVE` olarak güncellendi; Dashboard, CRM & Pipeline, Operations, Data Import/Export ve Reports ekranları React + TypeScript SPA'ya entegre edildi.
- **Prompt Library:** Doğrulanmış Aşama 3 yetenekleri için `docs/prompt-library/` altında 6 yeniden kullanılabilir görev spesifikasyonu eklendi.

## [0.2.0-stage2] - 2026-12-08

### Added (Aşama 2 — Platform Foundation)
- İzole Python 3.12 (`uv`) + FastAPI Modüler Monolit çekirdeği, Alembic `0001_stage2_foundation`, Modül 14 (Argon2id + JWT + Refresh Rotation/Replay + RBAC + In-Memory Dev Rate Limiter), Tenant İzolasyonu, Modül 4 (Workspace Management), Modül 15 (Saf AES-256-GCM Secrets Vault), Modül 18 (Eşzamanlılık/rollback korumalı SHA-256 hash-zincirli Audit Trail), Modül 23 (CI & Dağıtım belgeleri) ve React+TypeScript+Vite SPA temeli (`c0a6dc5`).

## [0.1.0-stage1] - 2026-12-08

### Added (Aşama 1 — Architecture, Discovery & Foundation)
- Yerel Git deposu (`main` dalı) başlatıldı (uzak depo veya push yok).
- Çalışma alanı, Windows 11 donanım (8 çekirdek, 7.66 GB RAM, 85.43 GB boş disk), PowerShell (`Restricted` → `npm.cmd`) ve araç zinciri (`git`, `python 3.15.2`, `uv 0.13.7`, `node v26.13.1`, `npm.cmd 11.20.0`) keşfi tamamlandı ve [SYSTEM_DISCOVERY_REPORT.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/architecture/SYSTEM_DISCOVERY_REPORT.md) oluşturuldu.
- Lisans, gizlilik ve ücretsiz/sandbox kota sınırları (Gemini `google-genai`, n8n SUL, Make, Zapier, WhatsApp Cloud API, Google Workspace OAuth, MCP Python SDK) doğrulandı ve belgelendi.
- 12 kök yönetişim belgesi oluşturuldu: `AGENTS.md`, `PROJECT_MASTER_PLAN.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_CONTRACTS.md`, `SECURITY_STANDARDS.md`, `TESTING_STRATEGY.md`, `MODULE_REGISTRY.md`, `INTEGRATION_STANDARDS.md`, `PROMPT_ENGINEERING_STANDARDS.md`, `DEVELOPMENT_ROADMAP.md`, `CHANGELOG.md`.
- `.gitignore`, `.env.example` ve `README.md` oluşturuldu.
- Klasör iskeleti (`docs/*`, `prompts/integration-master/`, `tests/*`, `postman/`, `backend/`, `frontend/`, `infra/`) güvenli başlangıç dosyalarıyla oluşturuldu (henüz ağır bağımlılık kurulumu yapılmadı).
