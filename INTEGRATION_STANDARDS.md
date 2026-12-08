# INTEGRATION_STANDARDS.md — NEXORA Entegrasyon Standartları

## 1. Birleşik Adaptör Sözleşmesi (`BaseIntegrationAdapter`)

NEXORA'daki her harici entegrasyon ortak sözleşmeye uyar:
- `provider_key`: Benzersiz tanımlayıcı (ör. `gemini`, `n8n`, `make`, `zapier`, `whatsapp_cloud`, `google_workspace`, `mcp_http`, `voice_ai`).
- `mode`: `SIMULATION` | `SANDBOX` | `LIVE` (her çağrı yanıtı aktif modu döner).
- `health_check() -> IntegrationHealth`: Bağlantı ve kota durumunu doğrular.
- `execute(operation, payload, credentials_ref)`: Secrets Vault'tan yalnızca çalışma anında kimlik bilgisi çözer; sırları loglamaz.

---

## 2. Doğrulanmış Sağlayıcı Koşulları, Lisanslar ve Limitler

| Entegrasyon | SDK / Protokol | Lisans | Doğrulanmış Ücretsiz / Sandbox Koşulları | Teknik Risk ve NEXORA Önlemi |
|---|---|---|---|---|
| **Gemini API** | Resmi `google-genai` Python SDK (`genai.Client`) | Apache-2.0 | Ücretsiz katman $0 (kredi kartı yok). Model bazlı RPM/TPM/RPD kotaları (RPD gece yarısı PT sıfırlanır); limit aşımında `429 RESOURCE_EXHAUSTED`. | **Gizlilik:** Ücretsiz katman verileri Google tarafından incelenebilir → PII yasağı + `SIMULATION` varsayılanı. Eski `google-generativeai` (EOL) kullanılmaz. |
| **n8n** | Webhook + REST API (`n8nio/n8n`) | **Sustainable Use License (SUL)** | İç kullanım ve backend otomasyonu ücretsiz. Harici müşteriye n8n editörü sunmak veya white-label yasak. Prod için ~4 GB RAM önerilir. | UI gömülmez, sadece arka uç işçisi olarak çalışır. `N8N_ENCRYPTION_KEY` zorunlu; 8 GB makinede opt-in profil. |
| **Make.com** | Webhook + Make API | Ticari SaaS (Free Plan) | Ayda **1.000 kredi**, maks. **2 aktif senaryo**, çok adımlı destek, 15 dk polling. | Kota tüketimi NEXORA tarafında izlenir; webhook tetiklemeleri tercih edilir. |
| **Zapier** | Webhook / REST Hook | Ticari SaaS (Free Plan) | Ayda **100 task**, yalnızca **2 adımlı Zap** (1 tetik + 1 aksiyon; çok adımlı yok), 15 dk polling. | Çok adımlı iş mantığı Zapier'a bırakılmaz; tek adımlı köprü olarak kullanılır. |
| **WhatsApp Business Cloud API** | Meta Graph API + Webhook | Meta Ticari Koşullar | Gelen mesaj ücretsiz; numara başına ayda **1.000 ücretsiz service mesajı**; CTWA'da 72 saat penceresi. Diğer şablonlar ücretli; ödeme yöntemi gerekebilir. | `X-Hub-Signature-256` HMAC doğrulaması zorunlu; geliştirme için `SIMULATION` + Meta Test Number (`SANDBOX`). |
| **Google Workspace (Gmail/Sheets)** | Google APIs / OAuth 2.0 | Google API ToS | **Testing Mode** ücretsiz ama en fazla **100 test kullanıcısı** ve hassas/kısıtlı scope refresh token'ları **7 günde bir sona erer**. Prod için doğrulama + CASA Tier 2 gerekir. | En az ayrıcalıklı scope (`gmail.compose`, `spreadsheets`); token yenileme uyarısı; Internal/Service Account desteği. |
| **MCP Python SDK** | `modelcontextprotocol/python-sdk` (v2.x) | MIT | Tamamen ücretsiz açık kaynak. | Tüm araçlar Modül 9 MCP Gateway izin/risk/HITL katmanından geçer. |
| **Voice AI** | Web Speech API + Adaptör | Tarayıcı standardı / MIT | Tarayıcı Web Speech API ücretsiz; harici telefon/TTS ücretli. | Varsayılan tarayıcı + `SIMULATION`; harici sağlayıcı opsiyonel. |

---

## 3. Dayanıklılık ve Güvenlik Standartları

- **Zaman Aşımı (Timeout):** Harici HTTP çağrılarında varsayılan connect `5s`, read `15s` (AI çağrılarında yapılandırılabilir `30s`).
- **Tekrar Deneme (Retry):** Yalnızca geçici hatalarda (`429`, `502`, `503`, `504`, ağ zaman aşımı) üstel geri çekilme (exponential backoff + jitter, maks. 3 deneme).
- **Circuit Breaker:** Ardışık 5 başarısızlıktan sonra adaptör `OPEN` duruma geçer ve doğrudan kontrollü hata / fallback döner.
- **Dead-Letter Queue (DLQ):** Başarısız webhook veya otomasyon işleri `dead_letter_jobs` tablosuna düşer ve Modül 17 üzerinden manuel yeniden denenebilir.

---

## 4. Integration Master Prompt Kuralı

> **KATI KURAL:** `prompts/integration-master/<servis>.md` dosyaları, ilgili entegrasyon **gerçekten kurulup yapılandırılmadan ve doğrulama testleri geçmeden** nihai olarak oluşturulmaz. Kurulum sonrası şu 11 bölümü içerir: Kurulum, Hesap Gereksinimleri, İzinler, Kimlik Doğrulama, API Yapısı, Veri Şemaları, Bağlantı, Güvenlik, Test, Sorun Giderme, Dağıtım.


---

## Aşama 6 Uygulanan Adaptör ve Entegrasyon Sınırları

- **n8n:** Harici motor olarak konumlanır; Sustainable Use License (SUL) gereği editör gömülmez. `SIMULATION` ve `LOCAL`/`SANDBOX`/`LIVE` adaptör arayüzü uygulanmıştır.
- **Make:** Resmi `Authorization: Token` / Custom Webhook tetiklemesi desteklenir; senaryo listeleme/asenkron durum sorgulama `PENDING` olarak işaretlidir.
- **Zapier:** Yalnızca yetkili Catch Hook webhook tetiklemesi desteklenir; genel Zap listeleme/durum API'si olmadığı açıkça belgelenir.
- **Satıcıya Özel Entegrasyonlar:** Salesforce, HubSpot, Microsoft 365, Google Workspace, Slack ve WhatsApp Cloud API genel REST bağlayıcısı üzerinden "tamamlandı" olarak gösterilmez; Aşama 7+ için `PLANNED` durumundadır.
