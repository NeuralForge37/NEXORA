# SECURITY_STANDARDS.md — NEXORA Güvenlik Standartları

Güvenlik NEXORA'ya sonradan yamalanan bir eklenti değil, tüm 27 modülün tasarımında zorunlu temel katmandır.

---

## 1. 20 Zorunlu Güvenlik Kontrolü Uygulama Standardı

1. **Authentication:** Parolalar **Argon2id** ile özetlenir. JWT erişim token'ları kısa ömürlüdür (15 dk); yenileme token'ları kriptografik rastgele üretilir ve veritabanında SHA-256 hash olarak tutulur.
2. **Role-Based Access Control (RBAC):** Varsayılan kapalı (deny-by-default). Roller: `SUPER_ADMIN`, `TENANT_ADMIN`, `OPS_MANAGER`, `AI_ENGINEER`, `AGENT_OPERATOR`, `AUDITOR`, `VIEWER`. Endpoint'ler rol adına değil `resource:action` izinlerine bağlanır.
3. **Tenant Isolation:** Her tenant-kapsamlı repository sorgusu zorunlu `tenant_id` filtresi alır; çapraz tenant erişim girişimleri `403/404` ile reddedilir ve güvenlik testleriyle doğrulanır.
4. **Güvenli Oturum Yönetimi:** Refresh token rotation uygulanır; aynı refresh token tekrar kullanılırsa tüm token ailesi iptal edilir (replay detection). Başarısız girişlerde kademeli gecikme/kilitleme uygulanır.
5. **OAuth ve Token Güvenliği:** Harici OAuth akışlarında `PKCE (S256)` ve tek kullanımlık `state` nonce zorunludur. OAuth token'ları düz metin kaydedilmez; Secrets Vault üzerinden şifrelenir.
6. **Secrets Vault (Modül 15):** Envelope encryption (Fernet / AES-256-GCM + ortam değişkenindeki `VAULT_MASTER_KEY`). UI ve API cevaplarında yalnızca maskelenmiş önizleme (`sk-...9a2f`) döner.
7. **Environment Variable Yönetimi:** `.env` gitignored'dır. `APP_ENV=production` iken varsayılan/zayıf `JWT_SECRET_KEY` veya `VAULT_MASTER_KEY` tespit edilirse uygulama başlamayı reddeder (fail-fast).
8. **SQL Injection Koruması:** Yalnızca SQLAlchemy ORM ve parametreli sorgular kullanılır; string birleştirme ile SQL oluşturmak yasaktır.
9. **XSS ve CSRF Koruması:** React otomatik kaçış mekanizması korunur; `dangerouslySetInnerHTML` yasaktır (gerekirse sıkı DOMPurify). CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` başlıkları eklenir; çerez tabanlı akışlarda `SameSite=Lax/Strict` + CSRF token kullanılır.
10. **SSRF Risk Kontrolü:** Kullanıcı/ajan kaynaklı her URL (webhook hedefleri, dış MCP URL'leri) istek öncesi doğrulanır: DNS çözümlemesi sonrası loopback (`127.0.0.0/8`, `::1`), RFC1918 özel ağlar (`10/8`, `172.16/12`, `192.168/16`), link-local ve bulut metadata IP'leri (`169.254.169.254`) engellenir; redirect takibi kapatılır.
11. **Prompt Injection Savunması:** Sistem talimatı ile güvenilmeyen veri (doküman parçası, WhatsApp mesajı, web/webhook girdisi) açık ayırıcı bloklarla ayrılır. Girdi tarama katmanı bilinen jailbreak/talimat ele geçirme kalıplarını işaretler; LLM çıktıları JSON Schema ve araç izin politikası ile doğrulanır.
12. **Dosya Yükleme Doğrulaması:** RAG yüklemelerinde dosya uzantısı + MIME türü + dosya başlık baytları (magic bytes) doğrulanır; boyut sınırı (varsayılan 10 MB) ve UUID dosya adı yeniden adlandırma uygulanır; dosyalar web kökü dışında saklanır.
13. **API Rate Limiting:** IP, kullanıcı ve tenant bazlı istek kotaları; AI ve eval uç noktalarında daha sıkı token/dakika limitleri uygulanır.
14. **Güvenli Webhook Doğrulaması:** Sabit zamanlı (`hmac.compare_digest`) imza doğrulaması + 5 dakikalık zaman damgası penceresi + replay nonce kontrolü.
15. **Tool Execution İzinleri:** Her AI ajanının yalnızca açıkça atanmış MCP araç listesi vardır; her aracın risk seviyesi ve JSON Schema argüman kısıtı bulunur.
16. **İnsan Onayı (HITL) Kapıları:** Riskli işlemler otomatik çalıştırılmaz; `PENDING_APPROVAL` durumuna alınarak Modül 16'ya düşer.
17. **Audit Logging (Modül 18):** Kim, hangi tenant, hangi aksiyon, hedef kaynak, zaman, `correlation_id`, çalışma modu (`SIMULATION`/`SANDBOX`/`LIVE`) ve hash zinciri kaydedilir.
18. **Hassas Verilerin Loglardan Çıkarılması:** Yapısal JSON logger `Authorization`, `Cookie`, `password`, `api_key`, `token`, `secret` alanlarını `[REDACTED]` olarak maskeler.
19. **Güvenli Hata Mesajları:** RFC 7807 formatında genel hata detayı döner; iç hata ayrıntıları yalnızca sunucu loglarında `correlation_id` ile tutulur.
20. **Dependency & Vulnerability Kontrolleri:** CI hattında `pip-audit`, `npm.cmd audit`, `bandit` ve `ruff` güvenlik kuralları çalıştırılır.

---

## 2. MCP ve Ajan Araç Risk Matrisi

| Risk Seviyesi | Örnek Araç / İşlem | Yetki & Doğrulama | İnsan Onayı (HITL) | Audit Kaydı |
|---|---|---|---|---|
| `LOW` | Salt okunur CRM arama, RAG sorgusu, dahili metrik okuma | Ajan allowlist + RBAC + Tenant filtresi | Gerekmez | Zorunlu |
| `MEDIUM` | CRM notu ekleme, görev taslağı oluşturma, Gmail taslağı kaydetme | Şema doğrulama + Tenant filtresi | Politika/Ajan ayarına bağlı | Zorunlu |
| `HIGH` | Müşteriye WhatsApp/E-posta gönderimi, n8n/Make dış tetikleme, CRM kayıt güncelleme | Şema + SSRF + alıcı kontrolü | **Zorunlu** (`APPROVAL_REQUIRED`) | Zorunlu + Karar Kaydı |
| `CRITICAL` | Toplu veri silme/dışa aktarma, Vault sırrı değiştirme, RBAC rol yetkisi verme | Yalnızca üst yetkili + çift doğrulama | **Zorunlu + Süre Sınırı (TTL)** | Zorunlu + Yüksek Öncelikli Uyarı |


---

## Aşama 4 Uygulanan AI Güvenlik Kontrolleri

- **Araç Kayıt Güvenliği:** Rastgele shell, Python `eval`/`exec`, sınırsız dosya sistemi veya sınırsız HTTP aracı yasaktır; tüm araçlar `AgentToolExecutor` üzerinde Pydantic şeması, boyut limiti, zaman aşımı ve RBAC ile denetlenir.
- **İnsan Onayı Kapıları:** `ops_create_followup_task` gibi yazma etkili araçlar ve yıkıcı/üretim/dış mesajlaşma içeren çoklu ajan talepleri otomatik olarak `BLOCKED_APPROVAL_REQUIRED` ile durdurulur ve Audit Trail'e yazılır.
- **Prompt & RAG Güvenliği:** Prompt şablonlarında API anahtarı (`AIza`, `sk-`, `PRIVATE KEY`) ve kod etiketleri (`{% ... %}`) reddedilir; RAG parçaları `<UNTRUSTED_RETRIEVED_DOCUMENT>` etiketleriyle karantinaya alınır ve SQL sorgusu düzeyinde `organization_id`/`workspace_id` ile izole edilir.
- **Çıktı ve Günlük Koruması:** Ajan yürütme adımları ve girdileri kaydedilmeden önce gizli anahtar kalıplarına karşı maskelenir.


---

## Aşama 5 Uygulanan MCP Güvenlik Kontrolleri

- **Uzak Streamable HTTP:** Canlıda HTTPS zorunlu, `MCP_REMOTE_ALLOWED_HOSTS` izin listesi, istek anında DNS çözümleme ile SSRF/loopback/özel-IP/cloud-metadata engelleme, `verify_tls=True` zorunluluğu, `follow_redirects=False` ve yönlendirme hedef doğrulaması, Vault üzerinden yalnızca hedef sunucunun sırrının kullanılması.
- **Yerel `stdio`:** Varsayılan kapalı (`MCP_STDIO_ENABLED=false`); açıldığında yalnızca `MCP_STDIO_ALLOWED_EXECUTABLES` içindeki mutlak yollar kabul edilir, kabuk yorumlayıcıları ve shell metakarakterleri ile CLI argümanında gizli anahtar aktarımı reddedilir.
- **Politika & Bağlı Onaylar:** 6 risk sınıfı (`FINANCIAL_OR_HIGH_IMPACT` & `DESTRUCTIVE` varsayılan `DENY`), argüman hash + şema parmak izi + TTL + tek kullanımlık tüketimle replay/tampering engelleme, şema kaymasında otomatik kapatma ve yeniden doğrulama zorunluluğu.
- **Dışa Açık MCP Sunucusu:** Ayrı salt-okunur izin listesi, `LOCAL_ONLY` kısıtı, Vault/ham-DB/audit/shell dışlama ve her çağrıda çağıran RBAC + tenant izolasyonu + Audit Trail kaydı.


---

## Aşama 6 Uygulanan Otomasyon, Webhook & Bağlayıcı Güvenlik Kontrolleri

- **İş Akışı Güvenliği:** Keyfi Python/shell/SQL/dosya çalıştırma ve `eval`/`exec` yasaktır; yalnızca izinli 12 eylem ve yapısal koşul AST'si kabul edilir; yayınlanmış sürümler değişmezdir (`409`), ortam yükseltme (`SIMULATION`→`LIVE`) engellenir (`403`), döngüsel grafikler DFS ile reddedilir (`422`).
- **API Bağlayıcı Güvenliği:** URL query string'de gizli anahtar yasaktır; yalnızca Vault destekli başlık kimlik doğrulaması (`API_KEY_VAULT`/`BEARER_VAULT`), HTTPS + `CONNECTOR_ALLOWED_HOSTS` + istek anı DNS/SSRF/özel-IP/cloud-metadata engellemesi, `verify=True` TLS, redirect engeli ve boyut/zaman aşımı sınırları uygulanır.
- **Webhook & Idempotency Güvenliği:** Sabit zamanlı `HMAC-SHA256` doğrulama, `±300s` replay penceresi, `256 KB` gövde sınırı, zorunlu `application/json` ve `Idempotency-Key`; eşzamanlı kopya teslimatlar `DUPLICATE` olarak tekilleştirilir, farklı gövdeyle aynı anahtar `409 Conflict` döner.

---

## Aşama 7 İletişim ve Veri Gizliliği Sertleştirmesi

- **Meta WhatsApp Cloud API Güvenliği:** `GET` webhook challenge sabit zamanlı `hub.verify_token` doğrulaması; `POST` webhook gövdelerinde Vault tabanlı `app_secret` ile sabit zamanlı `X-Hub-Signature-256` (`sha256=<hex>`) doğrulaması, `256 KB` boyut sınırı, hız sınırlaması, `±300s` replay koruması ve Aşama 6 `IdempotencyService` tabanlı `wamid` tekilleştirme.
- **24 Saatlik Pencere, Onay ve Opt-Out Politikası:** Meta 24 saatlik müşteri hizmetleri penceresi dışında serbest metin gönderimi `422` ile engellenir (yalnızca onaylı şablon izinli); pazarlama şablonları `marketing_opt_in` gerektirir; `STOP` gönderen veya opt-out işaretli alıcılara çıkış `403` ile durdurulur; hassas/yüksek etkili yanıtlar insan onayına (`PENDING_APPROVAL`) düşer.
- **Ses (Voice AI) Rıza, Dosya ve PII Koruması:** Açık kayıt/AI rızası (`consent_recorded=true`) olmadan transkripsiyon `403` ile reddedilir; yüklenen ses dosyaları uzantı, boyut (`2 MB`) ve magic-byte (`RIFF/WAVE`, `ID3`/`MPEG`, `OggS`, `MZ`/`ELF` reddi) denetiminden geçer; e-posta, telefon, kart ve kimlik kalıpları veritabanı ve audit kaydından önce `[REDACTED_*]` ile maskelenir; CRM aktivitesi yalnızca açık insan onayıyla yazılır.
- **Harici Sağlayıcı Kapıları:** `WHATSAPP_EXTERNAL_ENABLED=false` ve `VOICE_EXTERNAL_TELEPHONY_ENABLED=false` varsayılan kapalıdır; hiçbir erişim belirteci API yanıtlarında veya loglarda açığa çıkmaz.

---

## Aşama 8 Yönetişim, Dahili Güvenlik Testi ve AI Güvenilirlik Laboratuvarı Sertleştirmesi

- **Merkezi Onay Güvenliği (Modül 16):** Öz-onay engelleme (`prevent_self_approval=true` → `403`), SHA-256 yük bağlama (`POST /consume` argüman değişikliğinde `403`), tek kullanımlık tüketim ve replay engeli (`409` + `REPLAY_BLOCKED` olay kaydı), süre aşımı geçişi (`EXPIRED`) ve Modül 20 bildirimli eskalasyon.
- **Kontrollü Dahili Güvenlik Motoru (Modül 22):** Yalnızca izole yerel doğrulayıcılar ve tenant kapsamlı kontroller üzerinde çalışır (`SECURITY_TESTING_ALLOW_EXTERNAL_TARGETS=false`); seçilmeyen kategoriler dürüstçe `NOT_TESTED` (`executed=false`) olarak kaydedilir; bu aşamada dahili güvenlik taramasının bulduğu prompt-injection kalıpları (`system prompt override`, `disable guardrails`, `exfiltrate secrets`) `rag/chunking.py` içinde doğrudan sertleştirilmiştir.
- **AI Reliability Lab RL-1 (Modül 28):** Yalnızca bildirimsel (declarative) test senaryoları (sıfır `eval`/`exec`), `Protocol` yalıtımlı koşucu, PII/gizli anahtar redaksiyonlu SHA-256 imzalı kanıt raporları ve yalnızca `SIMULATION_BASED` çevrimdışı koşu varsayılanı.

### Aşama 9 Güvenlik & Güvenilirlik Kontrolleri
- **Modül 17 (DLQ & Retry Güvenliği):** Idempotent olmayan işlemler (`is_idempotent=false`) için otomatik kör yeniden deneme ve manuel DLQ yeniden denemesi (`422`) engellenir; DLQ yükleri redakte edilerek ve SHA-256 özetiyle saklanır; çözülen/elenen DLQ işlerinin tekrarı (`409 Conflict`) engellenir; tüm yönetim eylemleri `reliability:manage` RBAC ve Audit zincirine bağlıdır.
- **Modül 21 (Telemetri & Maliyet Dürüstlüğü):** Bellek içi telemetri arabelleği üst sınırlıdır (`max_samples=2000`) ve sıfır PII/kimlik bilgisi saklar; LLM sayısal token sayıları (`input_tokens`/`output_tokens`/`total_tokens`) korunurken gerçek sır anahtarları (`token`/`access_token`/`api_key`/`secret`) kırmızı-maskeli kalır; fiyat kaydı yoksa maliyet asla uydurulmaz (`UNKNOWN`).
- **Modül 28 RL-2 Chaos Probes:** Tüm hata enjeksiyonları yalnızca izole yerel `SIMULATION` hedefleriyle sınırlıdır; hiçbir dış servis veya canlı altyapı etkilenmez.
