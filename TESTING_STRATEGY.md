# TESTING_STRATEGY.md — NEXORA Test ve Kalite Stratejisi

## 1. Temel Kalite İlkesi

- Test edilmemiş hiçbir özellik "tamamlandı" olarak işaretlenmez.
- Her test çalıştırması, hangi modda yapıldığını açıkça etiketler (`SIMULATION`, `SANDBOX`, `LIVE`). Simülasyon testi asla canlı entegrasyon testi gibi raporlanmaz.

---

## 2. 10 Katmanlı Test Mimarisi

| # | Test Katmanı | Araçlar | Kapsam |
|---|---|---|---|
| 1 | **Unit Tests** | `pytest`, `vitest` | Domain servisleri, şema doğrulama, prompt builder, chunker, HMAC/SSRF yardımcıları |
| 2 | **Integration Tests** | `pytest` + PostgreSQL(CI) / SQLite(local) | Repository sorguları, Alembic migration upgrade/downgrade, Outbox, Vault şifreleme |
| 3 | **API Contract Tests** | `httpx` ASGI client + OpenAPI schema validation | Durum kodları, RFC 7807 hatalar, yanıt zarfı, Postman/OpenAPI uyumu |
| 4 | **End-to-End (E2E) Tests** | `pytest` E2E + `Playwright` (UI+API) | 5 temel iş akışı (WhatsApp Agent, AI Ops, Document RAG, MCP Execution, Multi-Agent) |
| 5 | **Security Tests** | `pytest` security suite + `bandit` + `pip-audit` | SQLi, XSS başlıkları, SSRF engelleme, Webhook sahte imza reddi, dosya magic-byte reddi, log redaction |
| 6 | **Failure & Resilience Tests** | `pytest` fault-injection | Gemini `429`/timeout, bozuk JSON yanıtı, webhook çökmesi → retry/backoff & DLQ kaydı |
| 7 | **AI Evaluation Tests** | Modül 8 Eval Runner (`pytest -m evaluation`) | RAG kaynak doğruluğu (faithfulness), JSON şema uyumu, prompt injection direnci |
| 8 | **Permission (RBAC & Tenant) Tests** | `pytest` auth matrix | 7 rol × kritik uç noktalar; çapraz tenant IDOR denemelerinin %100 reddi |
| 9 | **Regression Tests** | CI otomatik suite | Önceki aşama testlerinin yeni aşamada kırılmadığının doğrulanması |
| 10 | **Live / Sandbox API Tests** | `@pytest.mark.sandbox` / `@pytest.mark.live` | Yalnızca kullanıcı tarafından geçerli kimlik bilgisi sağlandığında manuel/opt-in çalıştırılır |

---

## 3. Zorunlu Mod Etiketleme Kuralı (`pytest` markers)

- `@pytest.mark.simulation` — Ağ erişimi yok, deterministik yerel adaptörler (CI'da her commit'te çalışır).
- `@pytest.mark.sandbox` — Sağlayıcı sandbox'ı veya yerel Docker n8n (kimlik bilgisi varsa çalışır).
- `@pytest.mark.live` — Gerçek üretim API'si (yalnızca proje sahibinin açık onayıyla).

---

## 4. Aşama Geçiş Kapısı (Stage Gate)

Bir aşamanın tamamlanması için:
1. Aşama kapsamındaki tüm birim, entegrasyon, RBAC ve güvenlik testleri hatasız geçmelidir.
2. Frontend build (`npm.cmd run build`) ve tip kontrolü (`tsc --noEmit`) temiz geçmelidir.
3. Çalıştırılan komutlar, geçen/kalan sayılar ve test edilmemiş alanlar aşama raporunda dürüstçe raporlanmalıdır.


---

## Aşama 4 Doğrulanmış Test Kapsamı

- **Backend (`pytest` — 35/35 Geçti, SQLite):** `test_agents.py`, `test_rag.py`, `test_prompts.py`, `test_evaluations.py`, `test_stage4_e2e_acceptance.py` (16 adımlı uçtan uca kabul testi, `google.genai.Client` monkeypatch ile sıfır dış ağ garantisi), `test_migrations.py` (`0001`–`0003` tam round-trip) ve tüm Aşama 2–3 regresyon testleri.
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (86 dosya, 0 hata), `bandit -r app -q` (0 bulgu), gizli anahtar taraması (0 gerçek gizli kalıp).
- **Frontend:** `tsc --noEmit` (0 hata), `eslint .` (0 hata), `vitest run` (8/8 test), `vite build` başarılı.
- **Dürüstlük Sınırı:** PostgreSQL 16 + `pgvector` ve gerçek harici Gemini API çağrıları yerel makinede çalıştırılmamıştır; yalnızca SQLite + çevrimdışı simülasyon doğrulanmıştır.


---

## Aşama 5 Doğrulanmış Test Kapsamı

- **Backend (`pytest` — 43/43 Geçti, SQLite):** `test_mcp_security_and_policy.py`, `test_mcp_outbound_server.py`, `test_stage5_e2e_acceptance.py` (18 adımlı E2E kabul testi), `test_migrations.py` (`0001`–`0004` tam round-trip) ve tüm Aşama 2–4 regresyon testleri.
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (95 dosya, 0 hata), `bandit -r app -q` (0 bulgu), CI YAML ve gizli anahtar taraması temiz.
- **Frontend:** `tsc --noEmit` (0 hata), `eslint .` (0 hata), `vitest run` (11/11 test / 4 dosya), `vite build` başarılı.
- **Dürüstlük Sınırı:** Yerel `mcp==2.3.0` protokol testleri `LOCAL_IN_MEMORY_TEST` ile yapılmıştır; uzak canlı SaaS MCP sunucusu veya PostgreSQL 16 sunucusu üzerinde çalışma zamanı doğrulaması yapılmamıştır.


---

## Aşama 6 Doğrulanmış Test Kapsamı

- **Backend (`pytest` — 50/50 Geçti, SQLite):** `test_workflows.py`, `test_integrations_and_webhooks.py` (eşzamanlı `asyncio.gather` webhook kopya testi dahil), `test_marketplace_and_adapters.py`, `test_stage6_e2e_acceptance.py` (23 adımlı E2E kabul testi), `test_migrations.py` (`0001`–`0005` round-trip) ve tüm Aşama 2–5 regresyon testleri.
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (115 dosya, 0 hata), `bandit -r app -q` (0 bulgu), CI YAML & gizli anahtar taraması temiz.
- **Frontend:** `tsc --noEmit` (0 hata), `eslint .` (0 hata), `vitest run` (14/14 test / 5 dosya), `vite build` başarılı.
- **Dürüstlük Sınırı:** Harici n8n/Make/Zapier hesaplarına, ücretli API'lere veya PostgreSQL 16 sunucusuna yerel ortamda bağlantı kurulmamıştır; tüm dış sağlayıcı testleri açıkça etiketli `SIMULATION` veya `httpx.MockTransport` ile yürütülmüştür.


---

## Aşama 7 Doğrulanmış Test Kapsamı

- **Backend (`pytest` — 56/56 Geçti, SQLite `sqlite+aiosqlite`, tümü `SIMULATION` sınıflı):** `test_whatsapp_hub.py` (Meta `hub.challenge`, `X-Hub-Signature-256` HMAC, replay koruması, eşzamanlı `asyncio.gather` `wamid` tekilleştirme, 24 saat penceresi, şablonlar, pazarlama rızası, `STOP` opt-out, retry), `test_voice_ops.py` (rıza kapısı, magic-byte `.wav` güvenlik denetimi, otomatik PII maskeleme, niyet/özet, onaylı CRM aktivitesi, insan devri, çapraz tenant izolasyonu), `test_notifications.py` (tercihler, susturulmuş kategoriler, PII maskeleme, retry, çapraz kullanıcı/tenant izolasyonu ve Aşama 6 `emit_notification_event` köprüsü), `test_stage7_e2e_communication.py` (`genai.Client` kapalı tam iletişim akışı + hash-zinciri doğrulaması), `test_migrations.py` (`0001`–`0006` round-trip) ve tüm Aşama 2–6 regresyon testleri.
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (133 dosya, 0 hata), `bandit -r app -q` (0 bulgu), gizli anahtar taraması ve ASGI `/api/v1/health/live` duman testi temiz.
- **Frontend:** `tsc --noEmit` (0 hata), `eslint .` (0 hata), `vitest run` (17/17 test / 6 dosya), `vite build` başarılı.
- **Dürüstlük Sınırı:** Yerel ortamda gerçek Meta WABA/telefon numarası, canlı PSTN/SIP telefon hizmeti, canlı SMTP veya PostgreSQL 16 çalışma zamanı doğrulanmamıştır; `SANDBOX` ve `LIVE` testleri harici hesaplar onaylanana kadar çalıştırılmamıştır.


---

## Aşama 8 Doğrulanmış Test Kapsamı

- **Backend (`pytest` — 60/60 Geçti, SQLite `sqlite+aiosqlite`, tümü `SIMULATION` sınıflı):** `test_unified_approvals.py` (merkezi onay yaşam döngüsü, öz-onay engelleme `403`, SHA-256 yük bağlama & replay koruması `409`, eskalasyon, iptal, çapraz tenant izolasyonu ve Voice CRM onay köprüsü), `test_security_testing.py` (10/10 kontrollü dahili güvenlik kategorisi, seçilmeyen kategoriler için dürüst `NOT_TESTED`/`executed=false` doğrulaması, AUDITOR salt-okunur RBAC, çapraz tenant izolasyonu), `test_reliability_lab.py` (yerleşik RL-1 paketleri, `SIMULATION_BASED` etiketi, `LIVE` engeli, SHA-256 kanıt raporu ve sıfır PII/sır sızıntısı, özel paket + regresyon fark tespiti `has_regression=True`, audit zincir doğrulaması), `test_migrations.py` (`0001`–`0007` round-trip) ve tüm Aşama 2–7 regresyon testleri.
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (154 dosya, 0 hata), `bandit -r app -q` (0 bulgu), CI YAML & gizli anahtar taraması + ASGI `/api/v1/health/live` duman testi temiz.
- **Frontend:** `tsc --noEmit` (0 hata), `eslint .` (0 hata), `vitest run` (20/20 test / 7 dosya), `vite build` başarılı.
- **Dürüstlük Sınırı:** Tüm dahili güvenlik testleri ve RL-1 değerlendirmeleri izole yerel `SIMULATION` hedefleri üzerinde SQLite ile çalıştırılmıştır; harici canlı LLM sağlayıcıları, harici penetrasyon testleri ve yerel PostgreSQL 16 çalışma zamanı doğrulanmamıştır.

### Aşama 9 Doğrulama Özeti (2026-12-08)
- **Backend Pytest (SQLite `sqlite+aiosqlite`):** **65/65** geçti (Aşama 2–9 tam regresyon + Alembic `0001`–`0008` round-trip, `test_reliability_and_dlq.py`, `test_observability_and_bi.py`, `test_reliability_lab_rl2.py`).
- **Frontend Vitest & Build:** **23/23** test (8 dosya, `stage9ReliabilityObservability.test.ts` dahil), `tsc --noEmit`, `eslint` ve `vite build` yeşil.
- **Statik & Güvenlik Kapıları:** `ruff` (0 hata), `mypy` (166 dosya, 0 hata), `bandit` (0 bulgu), CI YAML geçerli, 0 gerçek sır sızıntısı, ASGI `/api/v1/health/live` smoke doğrulandı.
- **Dürüstlük Sınırı:** Tüm Aşama 9 testleri ve RL-2 chaos/gecikme/maliyet senaryoları izole yerel `SIMULATION` + SQLite üzerinde yürütülmüştür; PostgreSQL 16 çalışma zamanı yalnızca CI/PostgreSQL ortamına aittir.

### Aşama 10 Doğrulama Özeti (2026-12-08)
- **Backend Pytest (SQLite `sqlite+aiosqlite`):** **68/68** geçti (Aşama 2–10 tam regresyon, Alembic `0001`–`0008` round-trip, `test_stage10_e2e_platform.py` 15-senaryo uçtan uca doğrulama, `test_stage10_security_and_cli.py` güvenlik regresyonu + RL-3 `NOT_TESTED` dürüstlüğü + CLI sertleştirme).
- **Frontend Vitest & Build:** **28/28** test (9 dosya, `stage10FrontendJourneys.test.tsx` gerçek `jsdom` DOM kullanıcı yolculukları dahil), `tsc --noEmit`, `eslint` ve `vite build` yeşil.
- **Statik & Güvenlik Kapıları:** `ruff` (0 hata), `mypy` (167 dosya, 0 hata), `bandit` (0 bulgu), `python -m app.modules.reliability_lab.cli` smoke doğrulandı, CI YAML geçerli, 0 gerçek sır sızıntısı, ASGI `/api/v1/health/live` smoke yeşil.
- **Dürüstlük Sınırı:** Tüm testler izole yerel `SIMULATION` + SQLite üzerinde çalıştırılmıştır; canlı harici sağlayıcılar ve PostgreSQL 16 çalışma zamanı `NOT_TESTED` (CI kapsamı) olarak açıkça sınıflandırılmıştır.
