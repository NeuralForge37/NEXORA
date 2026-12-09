# NEXORA — AI Business Automation, Security & Reliability Platform

**NEXORA**, şirketlerin CRM, iş operasyonları, yapay zekâ ajanları, doküman bilgisi (RAG), MCP araç yönetişimi, iş akışı otomasyonu, iletişim kanalları (WhatsApp/Voice/Bildirim), merkezi insan onayı (Human-in-the-Loop), dahili güvenlik testleri, dayanıklılık/DLQ, gözlemlenebilirlik ve **AI Reliability Lab (Modül 28)** değerlendirmelerini tek bir modüler monolit mimaride yönetmesini sağlayan kurumsal AI operasyon platformudur.

> **Dürüstlük İlkesi:** NEXORA'da hiçbir sahte entegrasyon "gerçek canlı bağlantı" gibi gösterilmez. Tüm harici entegrasyonlar ve AI değerlendirme kapıları açıkça `SIMULATION`, `LOCAL`, `SANDBOX`, `LIVE` veya `NOT_TESTED` olarak etiketlenir ve birbirinden ayrılır.

---

## Temel Mimari & Ürün Özellikleri

- **Modüler Monolit Mimari:** 8 GB RAM donanım kısıtı gözetilerek mikroservis karmaşası yerine net sınırları olan Modüler Monolit (`FastAPI + SQLAlchemy 2.x + Alembic 0001–0013 + PostgreSQL/pgvector` ve `React 19 + TypeScript + Vite 7`).
- **28 Entegre Modül & Omnichannel Operasyonlar:** Business Management (Modül 1–4), AI Intelligence (Modül 5–9, kalıcı oturum hafızası & OpenTelemetry W3C/gen_ai.*), Automation & Communication (Modül 10–13, Birleşik Gelen Kutusu, 10 hazır iş akışı şablonu, başarısız adım replay, idempotent zamanlayıcı işçisi), Security & Platform Operations (Modül 14–27, BYOK: Gemini/OpenAI/Anthropic/NVIDIA NIM) ve **Modül 28 (`NEXORA AI Reliability Lab`)**.
- **Doğrulanmış Canlı Gemini Function Calling (`google-genai 1.75.0`):** Ajan izin listesi kapsamlı fonksiyon bildirimi, `AutomaticFunctionCallingConfig(disable=True)`, `extra="forbid"` argüman doğrulaması, yapılandırılmış çıktı (`generic_answer` / `specialist_report`), insan onay kapısı (`BLOCKED_APPROVAL_REQUIRED`), çapraz çalışma alanı izolasyonu ve hash-zincirli Audit doğrulaması (`LIVE-01–LIVE-07`, `gemini-3.5-flash-lite` ile doğrulandı).
- **Tam TR / EN Dil Desteği, 5 Tema & Sistem Tanılama:** Kalıcı Türkçe/İngilizce arayüz + backend yerelleştirmesi (`Accept-Language` / `?lang=`), 5 eksiksiz tema (`Premium Dark`, `Neon Future`, `Light Professional`, `Graphite Executive`, `Aurora`), `390x844` mobil uyumluluk ve `/settings` üzerinde canlı Sistem Bilgisi tanılama ekranı.
- **Güvenlik Tasarımda (Security by Design):** Tenant & çalışma alanı izolasyonu, 7 rollü RBAC, Argon2id + **HttpOnly çerez-zorunlu refresh token** (bellek içi access token, CSRF/Origin koruması, rotation & replay iptali), tek kullanımlık SHA-256 hash'li şifre sıfırlama, AES-256-GCM Secrets Vault, SSRF/DNS-rebinding koruması, CSV formül nötralizasyonu, Prompt Injection sınırları, 6 kademeli MCP Araç Risk Matrisi, öz-onaysız SHA-256 bağlı HITL onayları ve SHA-256 hash-zincirli Audit Trail.

---

## Ürün Ekran Görüntüleri (Portföy Vitrini)

Tamamı gerçek NEXORA arayüzünden, %100 sentetik ve PII içermeyen demo verisiyle alınmış 12 ürün ekran görüntüsü ve modül açıklamaları için **[docs/screenshots/PORTFOLIO_SHOWCASE.md](docs/screenshots/PORTFOLIO_SHOWCASE.md)** belgesine bakın.

- [Executive Dashboard](docs/screenshots/01_executive_dashboard.png) · [CRM & Pipeline](docs/screenshots/02_crm_sales_pipeline.png) · [AI Agents & Inspector](docs/screenshots/03_ai_agents_inspector.png) · [Workflows](docs/screenshots/04_workflow_automation.png)
- [RAG Knowledge Base](docs/screenshots/05_rag_knowledge_base.png) · [MCP Gateway](docs/screenshots/06_mcp_gateway_governance.png) · [AI Reliability Lab Release Gate](docs/screenshots/07_ai_reliability_lab_release_gate.png) · [Security Testing Center](docs/screenshots/08_security_testing_center.png)
- [Audit Trail Hash Chain](docs/screenshots/09_audit_trail_hash_chain.png) · [Human Approval Center](docs/screenshots/10_human_approval_center.png) · [System Settings (EN)](docs/screenshots/11_system_settings_en.png) · [Sistem Ayarları (TR)](docs/screenshots/12_system_settings_tr.png)

---

## Hızlı Kurulum ve Yerel Çalıştırma (Windows 11 / 8 GB RAM)

Ayrıntılı adımlar için **[docs/user-guide/DEVELOPER_GUIDE.md](docs/user-guide/DEVELOPER_GUIDE.md)** belgesine bakın.

- **Yerel Varsayılanlar:** Backend `http://127.0.0.1:8000` (`sqlite_dev_fallback`, `SIMULATION`), Frontend `http://localhost:5173`.
- **Veritabanı Migration (İlk Kurulum / Güncelleme):** `backend/` içinde `.\.venv\Scripts\python.exe -m alembic upgrade head` (`0001 → 0013_password_reset_tokens`).
- **PowerShell (`ExecutionPolicy = Restricted`):** `npm.cmd`, `npx.cmd` ve `backend\.venv\Scripts\python.exe` kullanılır; politika gevşetilmez.
- **Doğrulanmış Ortam:** Windows 11 AMD64, Python `3.12.16` (`uv` izole venv), Node.js, `npm.cmd`.

---

## 12 Aşamalı Geliştirme ve Kabul Durumu

Tüm 12 planlı aşama yerel `main` dalında tamamlanmış (`081e600` → `0d87d13`, `0.12.0-stage12`) ve ardından Gemini Function Calling, Modül 28 Canlı Kabul Paketi (`LIVE-01–LIVE-07`) + Release Gate UI, TR/EN yerelleştirme ve Sistem Bilgisi tanılama ekranı eklenmiştir.

| Alan | Doğrulanmış Durum |
|---|---|
| **Backend & Güvenlik Kapıları (SQLite + Alembic `0001–0013`)** | `TESTED` — `ruff` 0, `mypy` 0 (`201` dosya), `bandit` 0, `pip-audit` 0 CVE, auth/hardening/migration/E2E pytest paketleri PASS |
| **Frontend Testleri & Production Build (React 19 / Vite 7)** | `TESTED` — 17 dosya / 57/57 Vitest PASS, `tsc --noEmit` 0, `eslint` 0, `npm audit --omit=dev` 0 CVE, `vite build` PASS (`342.45 kB` ana paket) |
| **Auth, Kayıt, Giriş & Şifre Sıfırlama** | `TESTED` — Normal e-posta/parola kaydı/girişi, HttpOnly cookie refresh/rotation, CSRF/Origin koruması ve tek kullanımlık SHA-256 reset token akışı gerçek tarayıcıda doğrulandı. Gerçek SMTP e-posta gönderimi `SMTP_NOT_CONFIGURED` (`NOT_TESTED`) |
| **Canlı Gemini API (`gemini-3.5-flash-lite`)** | `LIVE_VERIFIED` (`LIVE-01–LIVE-07` sentetik PII-free verilerle doğrulandı) |
| **Google OAuth 2.0 + PKCE** | PKCE/state/nonce/anti-ATO sözleşme testleri `TESTED`; canlı Google Cloud Client ID/Secret yapılandırılmadığı için canlı callback `NOT_TESTED` |
| **PostgreSQL 16 + `pgvector` & Redis 7** | Şema (`0001–0013`), Redis Lua rate limiter (`MOCK_TESTED`) ve CI (`.github/workflows/ci.yml`) hazır; yerel Windows'ta canlı PostgreSQL/Redis `NOT_TESTED` |
| **WhatsApp / Telegram / Gmail / Voice / n8n / Make / Zapier / Remote MCP** | `SIMULATION` / `MOCK_TESTED` / `LOCAL` doğrulandı; gerçek dış sağlayıcılar `NOT_TESTED` (varsayılan kapalı) |
| **Depo Lisansı (`LICENSE`)** | Proje sahibi onayı bekleniyor — henüz `LICENSE` dosyası oluşturulmadı |

---

## Ana Proje Belgeleri

1. [AGENTS.md](AGENTS.md) — Mühendislik kuralları, onay sınırları ve ortam yönetimi
2. [PROJECT_MASTER_PLAN.md](PROJECT_MASTER_PLAN.md) — Vizyon, kapsam, ücretsiz/ücretli sınırlar ve kabul ölçütleri
3. [ARCHITECTURE.md](ARCHITECTURE.md) — Modüler monolit mimarisi, veri akışı ve MCP hattı
4. [DATABASE_DESIGN.md](DATABASE_DESIGN.md) — Multi-tenant ERD, tablolar, pgvector ve migration kuralları
5. [API_CONTRACTS.md](API_CONTRACTS.md) — REST sözleşmeleri, RFC 7807 hatalar, RBAC ve imzalı webhooklar
6. [SECURITY_STANDARDS.md](SECURITY_STANDARDS.md) — 20 zorunlu güvenlik kontrolü ve araç risk matrisi
7. [TESTING_STRATEGY.md](TESTING_STRATEGY.md) — 10 katmanlı test stratejisi ve mod etiketleme kuralları
8. [MODULE_REGISTRY.md](MODULE_REGISTRY.md) — 27+1 modül spesifikasyonu ve 30 beceri kanıt matrisi
9. [INTEGRATION_STANDARDS.md](INTEGRATION_STANDARDS.md) — Adaptör sözleşmesi, lisans/kota analizi ve master prompt kuralları
10. [PROMPT_ENGINEERING_STANDARDS.md](PROMPT_ENGINEERING_STANDARDS.md) — Prompt kayıt defteri, injection savunması ve değerlendirme
11. [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) — 12 aşamalı ayrıntılı uygulama yol haritası
12. [CHANGELOG.md](CHANGELOG.md) — Sürüm ve aşama değişiklik geçmişi
13. [DEVELOPER_GUIDE.md](docs/user-guide/DEVELOPER_GUIDE.md) — Kurulum, yerel çalıştırma, test/CLI ve sorun giderme rehberi
14. [INTEGRATION_GUIDES.md](docs/integrations/INTEGRATION_GUIDES.md) — 8 desteklenen entegrasyon kılavuzu ve Yeniden Kullanılabilir SDK (`app.modules.integrations.sdk`)
15. [PORTFOLIO_SHOWCASE.md](docs/screenshots/PORTFOLIO_SHOWCASE.md) — 12 gerçek ürün ekran görüntüsü ve lisans stratejisi analizi
16. [COMMERCIAL_READINESS_AND_WEBSITE_PLAN.md](docs/architecture/COMMERCIAL_READINESS_AND_WEBSITE_PLAN.md) — Ticari pilot hazırlık değerlendirmesi ve Stitch/Figma Make web sitesi ekran planı
