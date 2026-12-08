# NEXORA Test Kanıtları ve Doğrulama Kılavuzu (`docs/testing/`)

- Genel test stratejisi ve aşama bazlı doğrulanmış sonuçlar için **[TESTING_STRATEGY.md](../../TESTING_STRATEGY.md)** belgesine bakın.
- Adım adım yerel test, statik analiz (`ruff`, `mypy`, `bandit`), frontend (`tsc`, `eslint`, `vitest`, `vite build`) ve Reliability Lab CLI komutları için **[DEVELOPER_GUIDE.md](../user-guide/DEVELOPER_GUIDE.md)** belgesine bakın.

## Doğrulanmış Test Kapsamı Özeti (Aşama 2–11)
- **Backend (`backend/tests/`):** Modül birim/entegrasyon testleri, Alembic `0001`–`0008` `upgrade -> downgrade -> upgrade` turu (`test_migrations.py`), Aşama 3–7 & Aşama 10 15-senaryolu E2E testleri (`test_stage10_e2e_platform.py`), güvenlik regresyonu ve CLI sertleştirme testleri (`test_stage10_security_and_cli.py`), Reusable Integration SDK testleri (`test_integration_sdk.py`).
- **Frontend (`frontend/src/__tests__/`):** Aşama 2–9 sözleşme testleri ve Aşama 10 gerçek `jsdom` React DOM kullanıcı yolculuğu testleri (`stage10FrontendJourneys.test.tsx`).
- **Mod Dürüstlüğü:** Tüm yerel çalışma zamanı testleri izole SQLite + `SIMULATION` modunda çalışır. Canlı dış sağlayıcılar ve PostgreSQL 16 çalışma zamanı yerel makinede `NOT_TESTED` (CI kapsamı) olarak açıkça sınıflandırılır.
