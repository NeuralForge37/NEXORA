# CHANGELOG.md

Bu proje [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) ve [Semantic Versioning](https://semver.org/) standartlarını izler.

---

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
