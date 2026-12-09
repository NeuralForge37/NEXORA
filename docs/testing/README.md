# NEXORA Test Kanıtları ve Doğrulama Kılavuzu (`docs/testing/`)

- Genel test stratejisi ve aşama bazlı doğrulanmış sonuçlar için **[TESTING_STRATEGY.md](../../TESTING_STRATEGY.md)** belgesine bakın.
- Adım adım yerel test, statik analiz (`ruff`, `mypy`, `bandit`), frontend (`tsc`, `eslint`, `vitest`, `vite build`) ve Reliability Lab CLI komutları için **[DEVELOPER_GUIDE.md](../user-guide/DEVELOPER_GUIDE.md)** belgesine bakın.

## Doğrulanmış Test Kapsamı Özeti

- **Backend (`backend/tests/`):** 76 test fonksiyonu — tüm 12 aşama birim/entegrasyon testleri, Alembic `0001`–`0008` `upgrade -> downgrade -> upgrade` turu (`test_migrations.py`), 15-senaryolu platform E2E (`test_stage10_e2e_platform.py`), güvenlik regresyonu ve CLI sertleştirme (`test_stage10_security_and_cli.py`), Reusable Integration SDK (`test_integration_sdk.py`), yerel Gemini Function Calling (`test_gemini_function_calling.py`), ve Modül 28 Canlı Kabul Paketi ayrımı + Sistem Tanılama (`test_reliability_lab_live_and_system.py`).
- **Statik & Güvenlik Analizi:** `ruff check app tests` (0 hata), `mypy app` (168 dosya, 0 hata), `bandit -r app -q` (0 bulgu).
- **Frontend (`frontend/src/__tests__/`):** 10 test dosyası / 32 Vitest testi — Aşama 2–9 sözleşme testleri, Aşama 10 gerçek `jsdom` React DOM yolculukları (`stage10FrontendJourneys.test.tsx`), ve Ürün Hazırlık testleri (`productReadiness.test.tsx`: kalıcı TR/EN yerelleştirme, Sistem Bilgisi, Reliability Lab Release Gate ayrımı ve aksiyon odaklı hata/boş durum yönlendirmesi).
- **Canlı Gemini API Doğrulaması:** `LIVE-01–LIVE-07` senaryoları izole SQLite + sentetik (PII içermeyen) veri üzerinde gerçek `gemini-3.5-flash-lite` modeli ile 7/7 PASS olarak doğrulanmıştır; Modül 28 içinde `rl-gemini-live-acceptance` paketi olarak çevrimdışı `SIMULATION` kapısından kesin biçimde ayrılmıştır.
- **Mod Dürüstlüğü:** PostgreSQL 16 + `pgvector` yerel çalışma zamanı (CI kapsamı), canlı Meta WhatsApp Cloud API, canlı PSTN/SIP telefon & bulut STT/TTS, uzak canlı MCP sunucuları ve canlı n8n/Make/Zapier hesapları yerel ortamda açıkça `NOT_TESTED` olarak sınıflandırılır.
