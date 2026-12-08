# NEXORA — Stage 6 Workflow Automation, API & Webhook Hub, Integration Marketplace Guide

Bu kılavuz, Aşama 6 ile eklenen **Modül 10 (Workflow Automation Center)**, **Modül 13 (API & Webhook Integration Hub)** ve **Modül 27 (Integration Marketplace & n8n/Make/Zapier Adaptörleri)** kullanımını, güvenlik sözleşmelerini ve üretim sınırlarını belgeler.

---

## 1. İş Akışı Yaşam Döngüsü (`Module 10`)

- **Sürümleme & Değişmezlik:** Her iş akışı `v1 DRAFT` olarak başlar. Yayınlanan (`PUBLISHED`) sürümler değiştirilemez (`409 Conflict`); değişiklik için yeni taslak sürüm oluşturulur.
- **Doğrulama:** Yayınlamadan önce tüm adım eylemleri güvenli katalogla karşılaştırılır (keyfi Python/shell/SQL/dosya kodu yasaktır), koşul düğümleri (`equals`, `not_equals`, `gt`, `lt`, `contains`, `exists`, `and`, `or`, `not`) doğrulanır (`eval` yok) ve DFS ile döngü (cycle) kontrolü yapılır.
- **Zamanlanmış Tetikleyiciler (`SCHEDULED`):** Sözleşme olarak kaydedilir ve doğrulanır; ancak yerel 8 GB RAM SQLite modunda kalıcı arka plan cron işçisi çalışmadığından açıkça `PENDING_SCHEDULER` olarak işaretlenir.
- **Ortam Ayrımı:** `SIMULATION` olarak tanımlanan bir iş akışı `LIVE` ortamında çalıştırılamaz (`403 Forbidden`).

---

## 2. Webhook İmzalama Formatı ve Idempotency Sözleşmesi (`Module 13`)

- **İmza Algoritması:** `HMAC-SHA256`, sabit zamanlı (`hmac.compare_digest`) karşılaştırma.
- **İmzalanan Metin:** `<X-Nexora-Timestamp>.<raw_utf8_json_body>`
- **Zorunlu Başlıklar:** `Content-Type: application/json`, `X-Nexora-Timestamp` (Unix saniye, `±300s` replay penceresi), `X-Nexora-Signature` (`sha256=<hex>`), `X-Nexora-Event`, `Idempotency-Key`.
- **Idempotency Kuralları:**
  - Aynı organizasyon + kaynak + `Idempotency-Key` + **aynı gövde** → `DUPLICATE` döner, iş akışı/görev yeniden oluşturulmaz (eşzamanlı isteklerde bile).
  - Aynı `Idempotency-Key` + **farklı gövde** → `409 Conflict`.
  - Giden webhook'larda yalnızca `is_idempotent_operation=true` için sınırlı yeniden deneme yapılır; idempotent olmayan yazma işlemleri otomatik tekrarlanmaz.

---

## 3. Otomasyon Platformu Adaptörleri & Lisans/Kota Sınırları (`Module 27`)

- **n8n:** Harici otomasyon motoru olarak bağlanır; n8n Sustainable Use License (SUL) gereği editör gömülmez/yeniden dağıtılmaz. Yerel test paketi için Docker Desktop gerekmez.
- **Make:** Resmi `Authorization: Token <key>` ve Custom Webhook tetikleme sözleşmesi uygulanmıştır; senaryo listeleme/asenkron durum sorgulama `PENDING` olarak işaretlidir.
- **Zapier:** Yalnızca yetkili Catch Hook webhook tetiklemesi desteklenir; Zapier hesaptaki tüm Zap'leri listeleyen genel bir REST API sunmadığından `supports_workflow_listing=false` olarak dürüstçe raporlanır.
- **Harici Çağrı Koruması:** `EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false` varsayılanıyla harici çağrılar kapalıdır; simülasyon sonuçları asla `LIVE` olarak raporlanmaz.
