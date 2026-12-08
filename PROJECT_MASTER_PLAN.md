# PROJECT_MASTER_PLAN.md — NEXORA Ana Proje Planı

## 1. Projenin Kimliği ve Vizyonu

- **Proje Adı:** NEXORA
- **Tam Adı:** AI Business Automation & Agent Operations Platform
- **Amaç:** Şirketlerin iş süreçlerini, yapay zekâ ajanlarını, çok adımlı otomasyonlarını, CRM/operasyon verilerini, RAG bilgi tabanını, MCP araç bağlantılarını ve insan onaylı (HITL) kritik kararlarını tek bir güvenli ve ölçülebilir platformdan yönetmesini sağlamak.
- **Hedef Çıktı:** Sıradan bir arayüz prototipi değil; uçtan uca çalışan, güvenlik testlerinden geçmiş, 27 modülü kapsayan ve 30 mühendislik becerisini doğrulanabilir kanıtlarla ortaya koyan profesyonel bir yazılım platformu.

---

## 2. Doğrulanmış Keşif Özeti ve Mimari Kararlar

Aşama 1 ortam incelemesinde tespit edilen gerçek sistem koşulları ve buna göre alınan mimari kararlar:

1. **Çalışma Alanı:** `C:\Users\Duygunur Çaycı\Desktop\NEXORA` tamamen temizdir; başka portföy projesiyle çakışma yoktur.
2. **Donanım Sınırı:** 8 çekirdekli AMD64 Windows 11 makinede toplam RAM **7.66 GB** (keşif anında **1.21 GB boş**). Bu nedenle Redis/RabbitMQ/Kafka gibi ek bellek tüketen aracı servisler eklenmemiştir. Arka plan işleri PostgreSQL tabanlı **Transactional Outbox** ve hafif asyncio worker ile yürütülür.
3. **Eksik Altyapı Araçları:** Yerelde Docker Desktop ve PostgreSQL (`psql`) kurulu değildir. Bu nedenle:
   - Birincil üretim ve CI veritabanı **PostgreSQL 16 + pgvector** olarak tasarlanmıştır.
   - 8 GB RAM'li yerel geliştirmede ve hızlı birim/entegrasyon testlerinde sıfır ek RAM ile çalışabilmek için **SQLite + JSON vektör/kosinüs adaptörü (`sqlite_dev_fallback`)** desteklenir; raporlarda hangi arka ucun kullanıldığı açıkça belirtilir.
4. **Python Sürüm Yönetimi:** Sistemde Python `3.15.2` ve `uv 0.13.7` vardır. `pydantic-core`, `cryptography`, `psycopg` ve `argon2-cffi` gibi derlenmiş paketlerde wheel sorunu yaşamamak için Aşama 2'de `uv` üzerinden **Python 3.12** sanal ortamı kullanılacaktır.
5. **PowerShell Politikası:** `ExecutionPolicy = Restricted` olduğundan tüm Node komutları `npm.cmd` / `npx.cmd` üzerinden çalıştırılır.

---

## 3. 27 Modül Haritası (4 Ana Alan)

| Alan | Modül # | Modül Adı | Hedef Aşama |
|---|---|---|---|
| **A — Business Management** | 1 | Executive Dashboard | Aşama 3 (gelişim: 9) |
| **A — Business Management** | 2 | CRM Management | Aşama 3 |
| **A — Business Management** | 3 | Business Operations Management | Aşama 3 |
| **A — Business Management** | 4 | Workspace Management | Aşama 2 |
| **B — AI Intelligence** | 5 | AI Agent Engine | Aşama 4 |
| **B — AI Intelligence** | 6 | RAG Knowledge System | Aşama 4 |
| **B — AI Intelligence** | 7 | Prompt Engineering Studio | Aşama 4 |
| **B — AI Intelligence** | 8 | AI Evaluation & Testing | Aşama 4 |
| **B — AI Intelligence** | 9 | MCP Gateway | Aşama 5 |
| **C — Automation & Communication** | 10 | Workflow Automation Center | Aşama 6 |
| **C — Automation & Communication** | 11 | WhatsApp Business Hub | Aşama 7 |
| **C — Automation & Communication** | 12 | Voice AI System | Aşama 7 |
| **C — Automation & Communication** | 13 | API & Webhook Hub | Aşama 6 |
| **D — Security & Platform Operations** | 14 | Authentication & RBAC | Aşama 2 |
| **D — Security & Platform Operations** | 15 | Secrets Vault | Aşama 2 |
| **D — Security & Platform Operations** | 16 | Human Approval Center | Aşama 2 çekirdek / Aşama 8 tam |
| **D — Security & Platform Operations** | 17 | Reliability & Error Handling | Aşama 9 |
| **D — Security & Platform Operations** | 18 | Audit Trail & Logging | Aşama 2 çekirdek / Aşama 9 tam |
| **D — Security & Platform Operations** | 19 | Data Management | Aşama 3 |
| **D — Security & Platform Operations** | 20 | Notification Center | Aşama 7 |
| **D — Security & Platform Operations** | 21 | Monitoring & Observability | Aşama 9 |
| **D — Security & Platform Operations** | 22 | Security Testing Center | Aşama 8 |
| **D — Security & Platform Operations** | 23 | Deployment & Environment Management | Aşama 2 çekirdek / Aşama 12 tam |
| **D — Security & Platform Operations** | 24 | Documentation & Onboarding | Aşama 11 |
| **D — Security & Platform Operations** | 25 | Business Reporting & Analytics | Aşama 3 temel / Aşama 9 tam |
| **D — Security & Platform Operations** | 26 | AI Adoption & Training | Aşama 11 |
| **D — Security & Platform Operations** | 27 | Integration Marketplace | Aşama 6 |

Ayrıntılı 10 maddelik spesifikasyonlar ve 30 beceri kanıt matrisi [MODULE_REGISTRY.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/MODULE_REGISTRY.md) belgesindedir.

---

## 4. 5 Temel Uçtan Uca Kabul İş Akışı

1. **Workflow 1 — WhatsApp AI Business Agent (Aşama 7):**
   `WhatsApp Mesajı → HMAC İmzalı Webhook → Prompt Injection Kontrolü → AI Agent + RAG Bilgi Getirme → CRM Kaydı/Güncelleme → Riskli İşlemde İnsan Onayı (HITL) → Yanıt Gönderimi → Audit Log`
2. **Workflow 2 — AI Business Operations (Aşama 6):**
   `CRM Kaydı → AI Sınıflandırma (LLM) → n8n / Make / Zapier Otomasyonu → Google Sheets Satırı veya Gmail Taslağı → İnsan Onayı → İşlem Kaydı + Audit Log`
3. **Workflow 3 — Document Intelligence (Aşama 4):**
   `Güvenli Doküman Yükleme (Magic-Byte + Boyut Doğrulama) → Metin Çıkarma → Parçalama (Chunking) → Embedding → Vektör İndeksleme (pgvector / SQLite) → Kaynak Atıflı RAG Yanıtı`
4. **Workflow 4 — MCP Tool Execution (Aşama 5):**
   `AI Agent → MCP Gateway → Kimlik & RBAC Yetki Kontrolü → Argüman Şema & SSRF Kontrolü → Risk Sınıflandırma → (Medium+/High/Critical ise) İnsan Onayı → Araç Çalıştırma → Çıktı Doğrulama & Maskeleme → Audit Log`
5. **Workflow 5 — Multi-Agent Operations (Aşama 4):**
   `İş Talebi → Görev Analizi (Supervisor Agent) → Uzman Ajanlara Dağıtım (Research / Ops / Compliance) → Sonuç Birleştirme → AI Kalite Kontrol (Eval) → İnsan Onayı → Raporlama & Audit Log`

---

## 5. Ücretsiz, Sandbox ve Ücretli Servis Sınırları (Doğrulanmış)

| Teknoloji / Servis | Lisans / Plan | Doğrulanmış Ücretsiz Sınırlar ve Riskler | NEXORA Stratejisi |
|---|---|---|---|
| **PostgreSQL + pgvector** | PostgreSQL License (FOSS) | %100 ücretsiz, ticari kullanıma tam açık | Birincil DB; yerelde Docker yoksa `sqlite_dev_fallback` |
| **FastAPI, SQLAlchemy, Alembic, Pydantic, React, Vite, MCP Python SDK** | MIT License (FOSS) | %100 ücretsiz, ticari kullanıma tam açık | Çekirdek uygulama yığını |
| **Google `google-genai` SDK** | Apache-2.0 | Eski `google-generativeai` EOL olmuştur; `google-genai` kullanılmalı | Resmi tek Gemini adaptörü |
| **Gemini API (AI Studio)** | Ücretsiz Katman ($0) / Tier 1 (Ücretli) | Kredi kartı gerekmez; model bazlı RPM/TPM/RPD limitleri (gece yarısı PT sıfırlanır, aşım `429 RESOURCE_EXHAUSTED`). **Risk:** Ücretsiz katman verileri Google tarafından incelenebilir/eğitimde kullanılabilir. | `SIMULATION` varsayılan; Free Tier testlerinde yalnızca sentetik veri, gerçek PII yasak |
| **n8n Community Edition** | **Sustainable Use License (SUL)** (Fair-code, OSI FOSS değil) | İç iş otomasyonunda ücretsiz. Müşterilerin doğrudan n8n arayüzünü düzenlemesi/white-label yasak. Prod için ~4 GB RAM önerilir, `N8N_ENCRYPTION_KEY` şart. | Yalnızca arka uç webhook/API işçisi olarak bağlanır, UI gömülmez |
| **Make.com** | Free Plan ($0) | Ayda **1.000 kredi**, en fazla **2 aktif senaryo**, çok adımlı akış serbest, 15 dk minimum polling | Webhook adaptörü + kota sayacı; gerçek hesap yoksa `SIMULATION` |
| **Zapier** | Free Plan ($0) | Ayda **100 task**, yalnızca **2 adımlı Zap** (1 tetik + 1 aksiyon, çok adımlı yasak), 15 dk polling | Tek adımlı webhook hedefi; çok adımlı işler n8n/NEXORA'da |
| **WhatsApp Business Cloud API** | Meta Per-Message | Gelen mesaj ücretsiz; numara başına ayda **1.000 ücretsiz service mesajı**; CTWA reklamlarında 72 saat ücretsiz pencere. Utility/Auth/Marketing ücretli; kesintisiz kullanım için ödeme yöntemi gerekir. | Meta Sandbox test numarası (`SANDBOX`) ve yerel `SIMULATION` adaptörü |
| **Google Workspace API (Gmail / Sheets)** | Google Cloud OAuth | **Testing Mode** ücretsiz ama en fazla **100 benzersiz test kullanıcısı** ve hassas/kısıtlı scope refresh token'ları **7 günde bir düşer**. Prod için doğrulama + CASA Tier 2 gerekir. | Geliştirmede `SIMULATION` / Testing Mode; kurumsal dağıtım için Internal/Service Account opsiyonu |
| **Voice AI** | Web Speech API / Pluggable | Tarayıcı Web Speech API ücretsiz; harici telefon/TTS API'leri ücretlidir. | Tarayıcı + `SIMULATION` deterministik ses motoru; ücretli sağlayıcılar opsiyonel |

---

## 6. Nihai Tamamlanma Kriterleri (Bölüm 15)

NEXORA ancak şu ölçütlerin tamamı doğrulandığında tamamlanmış kabul edilir:
- [ ] 27 modülün tamamı gerçek backend + DB + UI işlevselliğiyle çalışıyor.
- [ ] 30 becerinin her biri için kod, test ve doğrulama kanıtı üretildi.
- [ ] 5 temel uçtan uca iş akışı testlerle doğrulandı.
- [ ] AI Agent Engine, RAG ve MCP Gateway tam çalışıyor.
- [ ] Otomasyon ve iletişim entegrasyonları `SIMULATION` (ve varsa `SANDBOX`/`LIVE`) etiketleriyle test edildi.
- [ ] Güvenlik testleri (RBAC, tenant izolasyonu, SSRF, prompt injection, vault, webhook HMAC) geçti.
- [ ] İnsan onayı (HITL) ve değiştirilemez Audit Trail doğrulandı.
- [ ] 12 kök belge, entegrasyon kılavuzları ve portföy README güncel ve tutarlı.
