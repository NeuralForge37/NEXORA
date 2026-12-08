# NEXORA — Stage 5 MCP Gateway, Server/Client Integration & Tool Governance Guide

Bu kılavuz, NEXORA Aşama 5 ile eklenen **Modül 9 — MCP Gateway** mimarisini, güvenlik sınırlarını ve dürüst çalışma modlarını özetler.

---

## 1. Dürüstlük ve Ortam Ayrımı (`SIMULATION` / `LOCAL` / `SANDBOX` / `LIVE`)

- **Gerçek SDK Sürümü:** Resmi Python MCP SDK `mcp==2.3.0` (`ClientSession`, `streamable_http_client`, `stdio_client`, `MCPServer`, `create_client_server_memory_streams`).
- **Yerel Protokol Doğrulaması vs Uzak Canlı Sunucu:** Yerel testlerde kullanılan `LOCAL_IN_MEMORY_TEST` sunucusu gerçek JSON-RPC MCP el sıkışması, keşif, araç yürütme, şema kayması ve hata akışlarını doğrular; **ancak uzak bir canlı (`LIVE`) SaaS MCP sunucusunun kanıtı olarak sunulmaz.**
- **Uzak Streamable HTTP Güvenliği:** Canlı/uzak bağlantılar için `HTTPS` zorunludur, `MCP_REMOTE_ALLOWED_HOSTS` izin listesi gerekir, `verify_tls=True` kapatılamaz, yönlendirmeler (`follow_redirects=False`) körlemesine izlenmez ve özel/loopback/link-local IP adresleri (SSRF & DNS rebinding) engellenir.
- **Yerel `stdio` Güvenliği:** Varsayılan olarak kapalıdır (`MCP_STDIO_ENABLED=false`). Açıldığında dahi yalnızca `MCP_STDIO_ALLOWED_EXECUTABLES` içindeki mutlak yollu izinli çalıştırılabilir dosyalar kabul edilir; kabuk yorumlayıcıları (`cmd.exe`, `powershell.exe`, `bash`, `sh`), shell metakarakterleri ve CLI argümanlarında gizli anahtar aktarımı reddedilir.

---

## 2. Güven Yaşam Döngüsü ve 6-Kademeli Risk Politikası

1. **Sunucu Kaydı (`DRAFT` → `PENDING_REVIEW` → `APPROVED` → `CONNECTED` / `DISABLED`):**
   - Yeni kayıtlar asla otomatik onaylanmaz; bağlantı ayarları değişirse onay otomatik sıfırlanır.
   - Kimlik bilgileri yalnızca AES-256-GCM Secrets Vault üzerinden `vault_secret_id` ile bağlanır.
2. **Keşif ve Şema Kayması (Schema Drift):**
   - Araçlar `<sunucu_slug>::<arac_adi>` ile adlandırılır; bir sunucu başka sunucunun aracını ezemez.
   - Keşfedilen araçlar varsayılan olarak `DISABLED` gelir; şema parmak izi değişirse sistem aracı otomatik kapatır ve yeniden doğrulama (`revalidation_required=true`) zorunlu kılar.
3. **Merkezi Politika Motoru (`ALLOW` / `DENY` / `REQUIRE_APPROVAL`):**
   - `READ_ONLY` & `LOW_RISK_WRITE` → Yetki + denetim kaydı ile `ALLOW` (onay bayrağı yoksa).
   - `SENSITIVE_WRITE` & `EXTERNAL_COMMUNICATION` → Tek kullanımlık, argüman hash'li (`arguments_sha256`), şema bağlı ve süreli insan onayı (`REQUIRE_APPROVAL`).
   - `DESTRUCTIVE` & `FINANCIAL_OR_HIGH_IMPACT` → Aşama 5'te varsayılan olarak `DENY` (otonom silme veya finansal işlem yok).

---

## 3. NEXORA Dışa Açık MCP Sunucusu (`LOCAL_ONLY`)

- Yalnızca ayrı izin listesindeki 5 salt-okunur iş yeteneği (`crm_search_companies`, `ops_list_tasks`, `dashboard_summary`, `rag_search_knowledge`, `business_report_sales_pipeline`) organizasyon bazlı opt-in ile açılabilir.
- Kimlik doğrulamasız uzak MCP erişimi kapalıdır; Secrets Vault, ham veritabanı, sınırsız audit logu veya yazma araçları kesinlikle dışa açılamaz.
