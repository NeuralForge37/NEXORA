# DEVELOPMENT_ROADMAP.md — 12 Aşamalı Geliştirme Yol Haritası

Her aşama, giriş ve çıkış kabul kriterleri doğrulanmadan bir sonraki aşamaya geçmez.

---

## Aşama 1 — Architecture, Discovery & Foundation *(Tamamlandı — `081e600`)*
- **Kapsam:** Çalışma alanı, donanım, araç zinciri, lisans/kota keşfi; 12 kök yönetişim belgesi; klasör yapısı; `.gitignore`, `.env.example`, güvenli başlangıç iskeleti.
- **Giriş Kriteri:** Temiz proje klasörü.
- **Doğrulama:** Tüm 12 belge, 27 modül kaydı, 30 beceri matrisi ve gizli bilgi taraması doğrulaması.
- **Çıkış Kriteri:** Tüm belgeler tutarlı, yerel Git reposu hazır, sıfır sızıntı.

## Aşama 2 — Platform Foundation *(Tamamlandı — `c0a6dc5`)*
- **Modüller:** 14 (Authentication & RBAC), 4 (Workspace Management), 15 (Secrets Vault — saf AES-256-GCM), 18 (Audit Trail & Logging çekirdeği), 23 (Deployment & Environment çekirdeği).
- **Kapsam:** `uv` ile Python 3.12 sanal ortamı, FastAPI + SQLAlchemy 2.x + Alembic çekirdeği (PostgreSQL+pgvector uyumlu & SQLite fallback), Argon2id + JWT + RBAC + Tenant izolasyonu, AES-256-GCM Secrets Vault, React+TS+Vite arayüz iskeleti + Login/Workspace/Users/Vault ekranları, GitHub Actions CI.
- **Doğrulama:** 16/16 SQLite pytest, ruff, mypy, bandit, Alembic upgrade/downgrade, frontend tsc/lint/vitest/build yeşil.

## Aşama 3 — Business Management Modules *(Tamamlandı)*
- **Modüller:** 1 (Executive Dashboard), 2 (CRM Management), 3 (Business Operations Management), 19 (Data Management), 25 (Business Reporting & Analytics).
- **Kapsam:** CRM şirket/kişi/lead/fırsat/pipeline/aktivite CRUD & lead dönüşümü, operasyon iş akışı/proje/görev/alt görev/yorum/dahili bildirim, güvenli CSV önizleme/transactional içe aktarım/formül-korumalı dışa aktarım, canlı SQL Executive Dashboard, 5 iş raporu ve `docs/prompt-library/`.
- **Doğrulama:** 24/24 SQLite pytest (Aşama 2 + Aşama 3 + E2E + Alembic `0002`), ruff, mypy, bandit, frontend tsc/lint/vitest/build yeşil.

## Aşama 4 — AI Core & Agent Engine
- **Modüller:** 5 (AI Agent Engine), 6 (RAG Knowledge System), 7 (Prompt Engineering Studio), 8 (AI Evaluation & Testing).
- **İş Akışları:** Workflow 3 (Document Intelligence) ve Workflow 5 (Multi-Agent Operations).
- **Kapsam:** `LLMProvider` (`SimulationLLMProvider` + `google-genai` `GeminiLLMProvider`), güvenli dosya yükleme (magic-byte), chunking + embedding + `VectorStore` (`pgvector` / `SQLiteVectorStore`), prompt sürümleme ve eval regresyon çalıştırıcısı, supervisor→specialist çoklu ajan orkestrasyonu.
- **Doğrulama:** Document RAG E2E testi, Multi-Agent E2E testi, Eval & Injection direnci testleri.

## Aşama 5 — MCP Gateway
- **Modüller:** 9 (MCP Gateway) + 16 (Human Approval Center entegrasyonu).
- **İş Akışları:** Workflow 4 (MCP Tool Execution).
- **Kapsam:** Resmi `modelcontextprotocol/python-sdk` tabanlı sunucu/istemci köprüsü, araç kayıt defteri, ajan allowlist, JSON Schema & SSRF argüman doğrulama, risk sınıflandırma (`LOW`–`CRITICAL`), HITL kapısı, çıktı maskeleme ve Audit Log.
- **Doğrulama:** Düşük ve yüksek riskli araçların E2E MCP Gateway testleri (onay bekleme + onay sonrası çalışma + yetkisiz araç reddi).

## Aşama 6 — Workflow Automation Integrations
- **Modüller:** 10 (Workflow Automation Center), 13 (API & Webhook Hub), 27 (Integration Marketplace).
- **İş Akışları:** Workflow 2 (AI Business Operations).
- **Kapsam:** Transactional Outbox işçisi, API Key yönetimi, HMAC imzalı webhook merkezi, n8n / Make / Zapier / Google Workspace (Gmail taslağı & Sheets) adaptörleri (`SIMULATION` + opsiyonel `SANDBOX`), Integration Marketplace UI.
- **Doğrulama:** CRM → AI Sınıflandırma → Otomasyon → Google taslak/Sheets → İnsan Onayı → Audit Log E2E testi.

## Aşama 7 — Communication Integrations
- **Modüller:** 11 (WhatsApp Business Hub), 12 (Voice AI System), 20 (Notification Center).
- **İş Akışları:** Workflow 1 (WhatsApp AI Business Agent).
- **Kapsam:** Meta `X-Hub-Signature-256` webhook doğrulama, WhatsApp konuşma/mesaj motoru (`SIMULATION` + Meta Test Number uyumlu `SANDBOX`), tarayıcı Web Speech + adaptör tabanlı Voice AI oturumları, uygulama içi bildirim merkezi.
- **Doğrulama:** WhatsApp → Webhook → AI Agent → RAG → CRM → İnsan Onayı → Yanıt → Audit Log E2E testi.

## Aşama 8 — Security & Human Approval
- **Modüller:** 16 (Human Approval Center tam sürüm), 22 (Security Testing Center).
- **Kapsam:** Süre aşımı/eskalasyonlu HITL onay kuyruğu, Security Testing Center UI & tarayıcı motoru (RBAC matrisi, çapraz tenant izolasyonu, SSRF, prompt injection, dosya yükleme, webhook HMAC, log redaction taramaları).
- **Doğrulama:** Tam OWASP/güvenlik test paketi + `bandit` + `pip-audit` + `npm.cmd audit`.

## Aşama 9 — Reliability & Observability
- **Modüller:** 17 (Reliability & Error Handling), 21 (Monitoring & Observability), 25 (Business Reporting & Analytics tam sürüm), 1 & 18 (tam metrik ve hash-zinciri doğrulama).
- **Kapsam:** Retry/exponential backoff, Circuit Breaker, Dead-Letter Queue (DLQ) yeniden deneme ekranı, gecikme/hata/AI maliyet metrik panoları, Audit hash-chain doğrulama aracı.
- **Doğrulama:** Hata enjeksiyonu (429/timeout/webhook çöküşü) ve DLQ kurtarma testleri.

## Aşama 10 — Comprehensive Testing
- **Kapsam:** 10 katmanlı test paketinin tamamlanması, Postman koleksiyonu (`postman/`) ve sözleşme testleri, Playwright E2E tarayıcı doğrulaması, 5 çekirdek iş akışının regresyon koşusu, varsa kullanıcı onaylı `SANDBOX`/`LIVE` doğrulamaları.
- **Doğrulama:** `docs/testing/` altında tarihli ve komut çıktılı tam test raporu.

## Aşama 11 — Documentation & Reusable Integration Library
- **Modüller:** 24 (Documentation & Onboarding), 26 (AI Adoption & Training).
- **Kapsam:** Uygulama içi dokümantasyon/onboarding ve AI eğitim modülleri; yalnızca kurulan ve test edilen entegrasyonlar için `docs/integrations/` ve `prompts/integration-master/` belgeleri; 30 becerinin kanıt dosyasının tamamlanması.
- **Doğrulama:** Tüm dokümantasyon linklerinin, kılavuzların ve 30 beceri referansının doğrulaması.

## Aşama 12 — Final Acceptance & Release
- **Modüller:** 23 (Deployment & Environment nihai doğrulama).
- **Kapsam:** Temiz kurulum ve çalıştırma provası, Bölüm 15 Nihai Tamamlanma Kriterleri denetimi, portföy sunumuna hazır `README.md` ve mimari özet, `CHANGELOG.md` sürüm kesimi.
- **Doğrulama:** Nihai kabul kontrol listesinin %100 doğrulanması.


---

## Aşama 4 Tamamlanma Notu (2026-12-08)

- Modül 5 (AI Agent Engine), İş Akışı 5 (Multi-Agent Operations), Modül 6 (RAG Knowledge System & İş Akışı 3), Modül 7 (Prompt Engineering Studio) ve Modül 8 (AI Evaluation & Testing) çevrimdışı `SIMULATION` varsayılanı ve isteğe bağlı `google-genai` adaptörüyle tamamlandı, 35/35 backend ve 8/8 frontend testiyle doğrulandı.
- **Sonraki Aşama:** Aşama 5 — MCP Gateway (Modül 9).


---

## Aşama 5 Tamamlanma Notu (2026-12-08)

- Modül 9 (MCP Gateway, İstemci Keşfi, 6-Kademeli Risk Politika Motoru, Bağlı Tek Kullanımlık Onaylar, Agent Engine Entegrasyonu ve `LOCAL_ONLY` NEXORA Dışa Açık MCP Sunucusu) resmi `mcp==2.3.0` SDK'sı ile tamamlandı ve 43/43 backend + 11/11 frontend testiyle doğrulandı.
- **Sonraki Aşama:** Aşama 6 — Workflow Automation Integrations (Modül 10 & 13 & 27).


---

## Aşama 6 Tamamlanma Notu (2026-12-08)

- Modül 10 (Workflow Automation Center), Modül 13 (API & Signed Webhook Hub + Idempotency) ve Modül 27 (Integration Marketplace & n8n/Make/Zapier Adaptörleri) tamamlandı; 50/50 backend ve 14/14 frontend testiyle doğrulandı.
- **Sonraki Aşama:** Aşama 7 — Communication Integrations (Modül 11: WhatsApp Business Hub, Modül 12: Voice AI, Modül 20: Notification Center).


---

## Aşama 7 Tamamlanma Notu & Gelecek Mimari Kararı (2026-12-08)

- **Tamamlanan Kapsam:** Modül 11 (WhatsApp Business Communication Hub + Meta Cloud API adaptörü), Modül 12 (Voice AI & Telephony Operations — rıza/PII/yerel ses/onaylı CRM) ve Modül 20 (Omnichannel Notification Center + Aşama 6 `emit_notification_event` bağlantısı) `SIMULATION` varsayılanıyla tamamlandı; **56/56** SQLite backend pytest, **17/17** frontend Vitest, Alembic `0001`–`0006` round-trip, `ruff`, `mypy` (133 dosya) ve `bandit` ile doğrulandı.
- **Gelecek Birinci Sınıf Modül Kararı — Modül 28 (`NEXORA AI Reliability Lab`):** NEXORA'yı bir AI İş Otomasyonu, Güvenlik ve Güvenilirlik Platformuna dönüştürmek üzere modüler ve ileride bağımsız yeniden kullanılabilir `NEXORA AI Reliability Lab` mimari planı (`docs/architecture/NEXORA_AI_RELIABILITY_LAB_BLUEPRINT.md`) kaydedildi. Uygulama fazları Aşama 8 (adversarial/güvenlik/MCP/injection/sızıntı kapısı), Aşama 9 (iş akışı hata/kurtarma, groundedness, gecikme/token/maliyet regresyonu) ve Aşama 10 (UI + bağımsız CLI doğrulaması) içine kademeli olarak yerleştirilmiştir.
- **Sonraki Aşama:** Aşama 8 — Security Testing Center, Full Human Approval Center & AI Reliability Lab Phase RL-1 (Modül 16 tam sürüm, Modül 22, Modül 28 Faz RL-1).


---

## Aşama 8 Tamamlanma Notu (2026-12-08)

- **Tamamlanan Kapsam:** Modül 16 (Unified Human Approval Center — MCP/Workflows/WhatsApp/Voice köprüleri, öz-onay engelleme, SHA-256 yük bağlama, eskalasyon, replay koruması ve süre aşımı taraması), Modül 22 (Internal Security Testing Center — 10 kontrollü dahili kategori ve dürüst `NOT_TESTED` raporlaması) ve Modül 28 (NEXORA AI Reliability Lab RL-1 — `Protocol` yalıtımlı koşucu, 6 değerlendirme boyutu, SHA-256 kanıt raporları ve regresyon karşılaştırması) tamamlandı.
- **Doğrulama:** **60/60** SQLite backend pytest (Aşama 2–8 + Alembic `0001`–`0007` round-trip), **20/20** frontend Vitest, `ruff`, `mypy` (154 dosya), `bandit`, `tsc`, `eslint` ve `vite build` yeşil.
- **Sonraki Aşama:** Aşama 9 — Reliability & Observability + AI Reliability Lab Phase RL-2 (Modül 17: DLQ/Circuit Breaker/Retry, Modül 21: Monitoring & Observability, Modül 25 & 1 tam metrikler, Modül 28 RL-2 gecikme/token/maliyet regresyonu).


---

## Aşama 9 Tamamlanma Notu (2026-12-08)

- **Tamamlanan Kapsam:** Modül 17 (Reliability & Error Handling Center — sınırlı üstel geri çekilme, `CLOSED`/`OPEN`/`HALF_OPEN` devre kesiciler, non-idempotent koruma, DLQ inceleme/güvenli retry/replay engeli ve bildirim eskalasyonu), Modül 21 (Monitoring & Observability — sıfır-PII bellek içi istek telemetrisi, `≥5` örnekli dürüst p50/p95/p99 gecikme, ölçülen AI tokenları, kayıtlı model fiyat tablosu ve `MEASURED`/`CALCULATED`/`ESTIMATED`/`UNAVAILABLE` kaynak etiketleri), Modül 28 RL-2 (gecikme, token/maliyet, retry/DLQ, izole simülasyon chaos probları, `PROMOTE`/`HOLD_REVIEW`/`BLOCK_RELEASE` kararları, tarihsel trendler ve regresyon delta karşılaştırmaları) ile Executive Dashboard (`reliability_and_ai`) ve Business Reporting (`reliability-and-ai` JSON/CSV) entegrasyonu tamamlandı.
- **Doğrulama:** **65/65** SQLite backend pytest (Aşama 2–9 + Alembic `0001`–`0008` round-trip), **23/23** frontend Vitest, `ruff`, `mypy` (166 dosya), `bandit`, `tsc`, `eslint`, `vite build`, CI YAML, sır taraması ve ASGI smoke yeşil.
- **Sonraki Aşama:** Aşama 10 — Comprehensive Testing, AI Reliability Lab RL-3/CLI & End-to-End Verification.


---

## Aşama 10 Tamamlanma Notu (2026-12-08)

- **Tamamlanan Kapsam:** 15 senaryolu uçtan uca platform entegrasyon testi (`test_stage10_e2e_platform.py`), güvenlik regresyonu ve yol geçişi/SSRF/RL-3 `NOT_TESTED` dürüstlük doğrulaması (`test_stage10_security_and_cli.py`), Modül 28 RL-3 (`TENANT_ISOLATION`, `MULTI_MODULE_E2E`, `rl3-e2e-security-and-release-gate` ve `GET /api/v1/reliability-lab/release-gate`), sertleştirilmiş çevrimdışı Reliability Lab CLI (`app.modules.reliability_lab.cli`) ve gerçek `jsdom` DOM kullanıcı yolculuğu testleri (`stage10FrontendJourneys.test.tsx`) tamamlandı.
- **Doğrulama:** **68/68** SQLite backend pytest (Aşama 2–10 + Alembic `0001`–`0008` round-trip), **28/28** frontend Vitest, `ruff`, `mypy` (167 dosya), `bandit`, `tsc`, `eslint`, `vite build`, CLI smoke, CI YAML, sır taraması ve ASGI smoke yeşil.
- **Sonraki Aşama:** Aşama 11 — Documentation & Reusable Integration Library.


---

## Aşama 11 Tamamlanma Notu (2026-12-08)

- **Tamamlanan Kapsam:** Mevcut güvenlik, dayanıklılık, idempotency, SSRF-güvenli HTTP, HMAC webhook doğrulama ve redaksiyon bileşenlerini kopyalamadan tek arayüzde birleştiren Yeniden Kullanılabilir Entegrasyon SDK'sı (`backend/app/modules/integrations/sdk.py` + `test_integration_sdk.py`), 8 desteklenen entegrasyonun dürüst mod/izin/sınır kılavuzu (`docs/integrations/INTEGRATION_GUIDES.md` + `docs/integrations/README.md`), geliştirici başlangıç ve sorun giderme rehberi (`docs/user-guide/DEVELOPER_GUIDE.md`), `config.py` ile %100 hizalı `.env.example` ve güncellenmiş belge dizinleri tamamlandı.
- **Sonraki Aşama:** Aşama 12 — Final Acceptance & Release.


---

## Aşama 12 Nihai Kabul Notu (2026-12-08)

- **Durum:** **ACCEPTED WITH LIMITATIONS** (`0.12.0-stage12`, yerel `main` dalı, `git push` yapılmadı).
- **Nihai Doğrulama Kanıtları:** **71/71** backend pytest (Aşama 2–11 + Alembic `0001`–`0008` round-trip, 537.05s, SQLite `SIMULATION`), **28/28** frontend Vitest (9 dosya, `jsdom` DOM kullanıcı yolculukları dahil), `ruff` (0 hata), `mypy` (168 dosya, 0 hata), `bandit` (0 bulgu), `tsc --noEmit`, `eslint`, `vite build` (`484.26 kB`), izole geçici SQLite `alembic upgrade head` + gerçek Uvicorn HTTP `GET /api/v1/health/live` & `/health/ready` (`200 OK`), `nexora-reliability-lab run --suite all` (`exit 0`), CI YAML ve 0 gerçek sır sızıntısı taraması.
- **Dürüst Sınırlar:** PostgreSQL 16 + `pgvector` yerel çalışma zamanı ile canlı harici sağlayıcılar (Gemini API, Meta WhatsApp Cloud, canlı telefon/STT/TTS, uzak MCP, canlı n8n/Make/Zapier) yerelde `NOT_TESTED` olarak açıkça sınıflandırılmıştır; depo lisansı proje sahibinin kararına bırakılmıştır.
- **Kapanış:** Planlanan tüm 12 aşama tamamlandı.
