# NEXORA — AI Business Automation & Agent Operations Platform

**NEXORA**, şirketlerin iş süreçlerini, yapay zekâ ajanlarını, otomasyon iş akışlarını, iletişim kanallarını, doküman bilgisini (RAG), MCP araç erişimlerini ve insan onaylı (Human-in-the-Loop) operasyonlarını tek bir modüler mimariden yönetmesini sağlayan kurumsal AI operasyon platformudur.

> **Dürüstlük İlkesi:** NEXORA'da hiçbir sahte entegrasyon "gerçek canlı bağlantı" gibi gösterilmez. Tüm harici entegrasyonlar açıkça `SIMULATION`, `SANDBOX` veya `LIVE` modunda çalışır ve etiketlenir.

---

## Temel Mimari Özellikler

- **Modüler Monolit Mimari:** 8 GB RAM donanım kısıtı gözetilerek mikroservis karmaşası yerine net sınırları olan Modüler Monolit (`FastAPI + SQLAlchemy 2.x + PostgreSQL/pgvector` ve `React + TypeScript + Vite`).
- **28 Entegre Modül:** Business Management (4), AI Intelligence (5), Automation & Communication (4), Security & Platform Operations (14) ve Modül 28 (`NEXORA AI Reliability Lab` RL-1/RL-2/RL-3 + CLI).
- **Güvenlik Tasarımda (Security by Design):** Tenant izolasyonu, RBAC, Argon2id kimlik doğrulama, Secrets Vault (envelope encryption), SSRF koruması, Prompt Injection savunması, Tool Risk Matrisi, İnsan Onayı (HITL) kapıları ve değiştirilemez (append-only) Audit Trail.
- **Değiştirilebilir AI & Vektör Katmanı:** Resmi `google-genai` SDK adaptörü (eski `google-generativeai` yerine), `LLMProvider` soyutlaması ve `PgVectorStore` + `SQLiteVectorStore` (sıfır ek RAM gerektiren yerel geliştirme/test yedeği).
- **30 Beceriyi Doğrulayan Kanıt Mimarisi:** Her beceri kod, test ve doğrulama kanıtıyla [MODULE_REGISTRY.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/MODULE_REGISTRY.md) içinde izlenir.

---

## Doğrulanmış Yerel Ortam Özeti (Aşama 1 Keşfi)

- **İşletim Sistemi / Shell:** Windows 11 AMD64, PowerShell 5.1 (`ExecutionPolicy = Restricted` → `npm.cmd` / `npx.cmd` ve `.venv\Scripts\python.exe` kullanılır).
- **Donanım:** 8 mantıksal çekirdek, 7.66 GB toplam RAM (~1.21 GB boş), 85.43 GB boş disk alanı.
- **Araçlar:** Git `2.56.1`, Python `3.15.2` (sistem) + `uv` ile izole Python `3.12.16` backend venv, `uv 0.13.7`, Node.js `v26.13.1`, `npm.cmd 11.20.0`.
- **Yerelde Kurulu Olmayanlar:** Docker Desktop, PostgreSQL (`psql`), `pnpm`, `gh`. Bu nedenle `core` / `automation` / `observability` kaynak profilleri ve SQLite geliştirme yedeği tasarlanmıştır.

Ayrıntılar için [SYSTEM_DISCOVERY_REPORT.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/architecture/SYSTEM_DISCOVERY_REPORT.md) dosyasına bakın.

---

## 12 Aşamalı Geliştirme Durumu

| Aşama | Başlık | Durum |
|---|---|---|
| 1 | Architecture, Discovery & Foundation | Tamamlandı (`081e600`) |
| 2 | Platform Foundation | Tamamlandı (`c0a6dc5`) |
| 3 | Business Management Modules | Tamamlandı (`1127bde`) |
| 4 | AI Core & Agent Engine | Tamamlandı (`ff79aa4`) |
| 5 | MCP Gateway | Tamamlandı (`ede925b`) |
| 6 | Workflow Automation Integrations | Tamamlandı (`9003b5b`) |
| 7 | Communication Integrations (+ AI Reliability Lab Blueprint) | Tamamlandı (`4e71043`) |
| 8 | Security Testing Center, Unified Approvals & AI Reliability Lab (RL-1) | Tamamlandı (`041bef9`) |
| 9 | Reliability & Observability + AI Reliability Lab (RL-2) | Tamamlandı (`7861a2e`) |
| 10 | Comprehensive E2E Verification, Security Regression & RL-3 | Tamamlandı (`1aa69f7`) |
| 11 | Documentation & Reusable Integration Library | Tamamlandı (`5c5f4e5`) |
| 12 | Final Acceptance & Release | Tamamlandı (`0.12.0-stage12` — Yerel Kabul) |

> **Sürüm, Lisans ve Dürüstlük Notu:** Tüm 12 aşama yerel Windows 11 + SQLite (`sqlite_dev_fallback`) + `SIMULATION` ortamında 71/71 backend ve 28/28 frontend testiyle doğrulanmıştır. PostgreSQL 16 + `pgvector` (CI kapsamı) ile harici canlı sağlayıcılar (Gemini API, Meta WhatsApp Cloud, canlı telefon/STT/TTS, uzak MCP sunucuları, canlı n8n/Make/Zapier) yerelde `NOT_TESTED` durumundadır. Depo kökünde proje sahibi tarafından seçilmeden lisans dosyası (`LICENSE`) oluşturulmamıştır; üçüncü parti lisans koşulları (n8n SUL, Meta, MIT, Apache-2.0) [INTEGRATION_STANDARDS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/INTEGRATION_STANDARDS.md) içinde belgelenmiştir.

---

## Ana Proje Belgeleri

1. [AGENTS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/AGENTS.md) — Mühendislik kuralları, onay sınırları ve ortam yönetimi
2. [PROJECT_MASTER_PLAN.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/PROJECT_MASTER_PLAN.md) — Vizyon, kapsam, ücretsiz/ücretli sınırlar ve kabul ölçütleri
3. [ARCHITECTURE.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/ARCHITECTURE.md) — Modüler monolit mimarisi, veri akışı ve MCP hattı
4. [DATABASE_DESIGN.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/DATABASE_DESIGN.md) — Multi-tenant ERD, tablolar, pgvector ve migration kuralları
5. [API_CONTRACTS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/API_CONTRACTS.md) — REST sözleşmeleri, RFC 7807 hatalar, RBAC ve imzalı webhooklar
6. [SECURITY_STANDARDS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/SECURITY_STANDARDS.md) — 20 zorunlu güvenlik kontrolü ve araç risk matrisi
7. [TESTING_STRATEGY.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/TESTING_STRATEGY.md) — 10 katmanlı test stratejisi ve mod etiketleme kuralları
8. [MODULE_REGISTRY.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/MODULE_REGISTRY.md) — 27 modülün tam spesifikasyonu ve 30 beceri kanıt matrisi
9. [INTEGRATION_STANDARDS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/INTEGRATION_STANDARDS.md) — Adaptör sözleşmesi, lisans/kota analizi ve master prompt kuralları
10. [PROMPT_ENGINEERING_STANDARDS.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/PROMPT_ENGINEERING_STANDARDS.md) — Prompt kayıt defteri, injection savunması ve değerlendirme
11. [DEVELOPMENT_ROADMAP.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/DEVELOPMENT_ROADMAP.md) — 12 aşamalı ayrıntılı uygulama yol haritası
12. [CHANGELOG.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/CHANGELOG.md) — Sürüm ve aşama değişiklik geçmişi
13. [DEVELOPER_GUIDE.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/user-guide/DEVELOPER_GUIDE.md) — Kurulum, yerel çalıştırma, test/CLI ve geliştirici rehberi
14. [INTEGRATION_GUIDES.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/integrations/INTEGRATION_GUIDES.md) — 8 desteklenen entegrasyon kılavuzu ve Yeniden Kullanılabilir SDK (`app.modules.integrations.sdk`)
