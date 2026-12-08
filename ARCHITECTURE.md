# ARCHITECTURE.md — NEXORA Sistem Mimarisi

## 1. Mimari Yaklaşım: Modüler Monolit

NEXORA, başlangıç aşamasında gereksiz mikroservis ağ karmaşası, dağıtık işlem (distributed transaction) yükü ve 8 GB RAM darboğazı yaratmamak için **Modüler Monolit (Modular Monolith)** mimarisiyle tasarlanmıştır.

- **Katı Modül Sınırları:** Her modül kendi `router.py`, `service.py`, `repository.py`, `schemas.py` ve `models.py` dosyalarına sahiptir; diğer modüllerin veritabanı tablolarına doğrudan sorgu atmaz, yalnızca tanımlı servis arayüzlerini veya dahili olayları (domain events) kullanır.
- **İleride Ayrıştırılabilirlik:** Modüller arası bağımlılıklar arayüzler üzerinden kurulduğundan, yüksek yük altındaki bileşenler (ör. AI Worker veya MCP Gateway) gerektiğinde bağımsız servislere bölünebilir.

---

## 2. Yüksek Seviyeli Sistem Mimarisi

```mermaid
flowchart TD
    UI["React + TypeScript + Vite Frontend"] -->|HTTPS / REST + SSE| API["FastAPI API Gateway (/api/v1)"]
    EXT["External Webhooks (WhatsApp, n8n, Make, Zapier)"] -->|HMAC Verified| API

    subgraph CORE["Core Middleware & Cross-Cutting"]
        AUTH["AuthN JWT & API Key"]
        RBAC["RBAC & Tenant Guard"]
        RL["Rate Limiter & Request ID"]
        AUDIT["Immutable Audit Logger"]
    end

    API --> CORE

    subgraph MODULES["4 Domain Module Groups (27 Modules)"]
        BIZ["A: Business Management (1-4, 19, 25)"]
        AI["B: AI Intelligence (5-9)"]
        AUTO["C: Automation & Comms (10-13, 20, 27)"]
        OPS["D: Security & Platform Ops (14-18, 21-24, 26)"]
    end

    CORE --> MODULES

    subgraph ENGINES["Core Execution Engines"]
        LLM["LLM Provider Adapter (Simulation / Gemini google-genai)"]
        RAG["RAG Pipeline & VectorStore (pgvector / SQLite Fallback)"]
        MCP["MCP Gateway (AuthZ + Risk + HITL + Timeout)"]
        HITL["Human Approval Engine"]
        OUTBOX["Transactional Outbox & Async Worker"]
    end

    MODULES --> ENGINES

    DB[("PostgreSQL 16 + pgvector (Primary/CI) / SQLite Dev Fallback")]
    VAULT[("Secrets Vault (Envelope Encrypted)")]

    ENGINES --> DB
    ENGINES --> VAULT
```

---

## 3. Backend Paket Mimarisi (`backend/app/`)

```text
backend/
├── alembic/                      # Forward-only şema migrasyonları
├── app/
│   ├── main.py                   # FastAPI app factory, lifespan, middleware
│   ├── core/
│   │   ├── config.py             # Pydantic Settings (fail-fast prod doğrulama)
│   │   ├── database.py           # Async SQLAlchemy engine + dual-dialect desteği
│   │   ├── security.py           # Argon2id, JWT, HMAC, SSRF validator, redaction
│   │   ├── rbac.py               # Roller, izin matrisi ve tenant bağımlılıkları
│   │   ├── exceptions.py         # RFC 7807 ProblemDetails hata işleyicisi
│   │   ├── logging.py            # JSON yapısal loglama + PII/secret redaction
│   │   └── execution_mode.py     # SIMULATION | SANDBOX | LIVE bağlamı
│   ├── modules/                  # 27 iş modülü (domain paketleri)
│   ├── integrations/             # BaseIntegrationAdapter + dış servis adaptörleri
│   └── workers/                  # Transactional Outbox & zamanlanmış işler
└── pyproject.toml
```

---

## 4. Frontend Modüler Mimarisi (`frontend/src/`)

```text
frontend/src/
├── app/                          # Router, AuthProvider, Theme, Layout Shell
├── shared/
│   ├── api/                      # Tipli HTTP istemcisi, interceptor, ProblemDetails
│   ├── components/               # Design System, ModeBadge (SIM/SANDBOX/LIVE), Tablolar
│   └── hooks/                    # RBAC permission hook, polling/SSE hooks
└── modules/                      # Her iş alanı için modül sayfaları ve bileşenleri
```

- **Sahte UI Yasağı:** Her frontend modülü gerçek FastAPI endpoint'lerine bağlanır ve aktif çalışma modunu (`SIMULATION` / `SANDBOX` / `LIVE`) kullanıcıya rozet ile gösterir.

---

## 5. Değiştirilebilir LLM ve Vektör Soyutlaması

### 5.1 LLM Provider Mimarisi (`LLMProvider` Protocol)
- Ortak arayüz: `generate_text()`, `generate_structured()`, `embed_text()`, `health_check()`.
- İlk uygulamalar:
  1. `SimulationLLMProvider`: Deterministik, maliyetsiz, çevrimdışı test edilebilir yanıt/embedding üretir.
  2. `GeminiLLMProvider`: Resmi `google-genai` SDK (`from google import genai; client = genai.Client(...)`) kullanır; `429 RESOURCE_EXHAUSTED` durumunu kontrollü retry/backoff ile yönetir.
- Genişletilebilirlik: Yeni sağlayıcılar (ör. OpenAI, Anthropic, yerel Ollama) iş mantığına dokunmadan kayıt defterine eklenir.

### 5.2 Vektör Depolama Soyutlaması (`VectorStore` Protocol)
- **Birincil (PostgreSQL 16 + `pgvector`):** `vector(768)` sütunu + HNSW kosinüs indeksi.
- **Yerel Geliştirme / Düşük RAM Yedeği (`SQLiteVectorStore`):** 8 GB RAM sınırında Docker/PostgreSQL olmadan çalışmak için embedding vektörlerini JSON olarak saklar ve Python/NumPy benzeri saf kosinüs benzerliği hesaplar. Veri sözleşmesi aynıdır.

---

## 6. MCP Gateway Güvenlik ve Çalıştırma Hattı

```mermaid
sequenceDiagram
    participant Agent as AI Agent Engine
    participant GW as MCP Gateway (Modül 9)
    participant Auth as RBAC & Policy
    participant HITL as Human Approval (Modül 16)
    participant Tool as MCP Tool Server
    participant Audit as Audit Log (Modül 18)

    Agent->>GW: execute_tool(tool_name, args, agent_id, tenant_id)
    GW->>Auth: Ajan izinleri & araç risk seviyesi kontrolü
    Auth-->>GW: İzin OK / Risk = HIGH
    GW->>GW: JSON Schema & SSRF argüman doğrulama
    alt Risk >= MEDIUM (Politikaya göre) veya HIGH/CRITICAL
        GW->>HITL: Onay talebi oluştur (PENDING)
        HITL-->>Agent: 202 Accepted (approval_id ile bekliyor)
        Note over HITL: Yetkili kullanıcı onaylar (APPROVED)
    end
    GW->>Tool: Zaman aşımlı güvenli araç çağrısı
    Tool-->>GW: Ham araç çıktısı
    GW->>GW: Çıktı doğrulama & hassas veri maskeleme
    GW->>Audit: Değiştirilemez audit kaydı yaz
    GW-->>Agent: Doğrulanmış araç sonucu
```

---

## 7. Transactional Outbox ve Kaynak Profilleri

8 GB RAM'li geliştirme makinesini korumak için arka plan işleri ayrı bir mesaj kuyruğu sunucusu yerine veritabanındaki `outbox_jobs` tablosuyla yürütülür. İsteğe bağlı Docker profilleri:
- **Profil 1 (`local-lite`, 0 konteyner):** FastAPI + Vite dev server + SQLite fallback (~350 MB RAM).
- **Profil 2 (`core`, Docker):** PostgreSQL 16 + pgvector + Backend + Frontend.
- **Profil 3 (`automation`, Docker opt-in):** `core` + n8n Community Edition (sadece gerektiğinde açılır).
- **Profil 4 (`observability`, Docker opt-in):** Ağır harici yığın yerine uygulama içi metrik/izleme ekranları (Modül 21) önceliklidir; harici collector yalnızca prod/CI'da etkinleştirilir.

---

## Aşama 7 İletişim Katmanı ve Gelecek Modüler Sınır: NEXORA AI Reliability Lab

- **Modül 11 (`whatsapp`), Modül 12 (`voice`) ve Modül 20 (`notifications`):** Mevcut Modüler Monolit çekirdeği, AES-256-GCM Secrets Vault, Aşama 6 `IdempotencyService`, SSRF korumalı `execute_safe_http_request`, CRM, RAG, AI Agent Engine ve SHA-256 hash-zincirli `AuditService` üzerinde tekilleştirilmeden bütünleşir. Aşama 6 `emit_notification_event` eylemi doğrudan Modül 20 `NotificationService`'i çağırır.
- **Gelecek Mimari Kararı — Modül 28 (`NEXORA AI Reliability Lab`):** NEXORA, ayrı depo açılmadan veya proje adı değiştirilmeden bir **AI İş Otomasyonu, Güvenlik ve Güvenilirlik Platformu** olarak evrilecektir. `NEXORA AI Reliability Lab` çekirdeği yalnızca tip güvenli Python `Protocol` arayüzlerine bağımlı tutularak hem NEXORA içi birinci sınıf modül hem de ileride bağımsız yeniden kullanılabilir değerlendirme motoru olarak konumlandırılmıştır (ayrıntı: `docs/architecture/NEXORA_AI_RELIABILITY_LAB_BLUEPRINT.md`).
