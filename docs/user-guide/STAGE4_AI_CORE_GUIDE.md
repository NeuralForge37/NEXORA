# NEXORA — Stage 4 AI Core, Agent Engine & Knowledge Intelligence User Guide

Bu kılavuz, NEXORA Aşama 4 ile devreye alınan yapay zekâ çekirdeği modüllerinin güvenli, dürüst ve denetlenebilir kullanımını açıklar.

---

## 1. Dürüstlük ve Mod Politikası (`SIMULATION` vs `LIVE`)

- **Varsayılan Çevrimdışı Mod (`SIMULATION`):** NEXORA, kurulumdan hemen sonra sıfır API maliyeti ve sıfır dış ağ çağrısıyla çalışır. `SimulationLLMProvider` ve `DeterministicHashEmbeddingProvider` tüm boru hatlarını, şema doğrulamalarını, araç yetki kontrollerini ve güvenlik sınırlarını deterministik olarak çalıştırır.
- **Sahte Gemini Yanıtı Yok:** Bir ajan veya test koşusunda sağlayıcı `gemini` olarak seçilirse ve geçerli bir `GEMINI_API_KEY` tanımlı değilse sistem sessizce simülasyona düşmez; açık `HTTP 422` yapılandırma hatası döner ve başarısız denemeyi kaydeder.
- **Gemini Ücretsiz Katman / Kota Uyarısı:** Google AI Studio ücretsiz katman (free-tier) kotaları, desteklenen modeller ve gizlilik koşulları bölgeye ve Google hesabına göre değişir. Canlı (`LIVE`) trafik açmadan önce güncel Google AI Studio koşullarını doğrulayın ve kişisel verileri (PII) ücretsiz katmana göndermeyin.

---

## 2. Aşama 4 Ekranları ve İş Akışları

1. **AI Agents (`/agents` — Modül 5 & İş Akışı 5):**
   - `GENERAL`, `COORDINATOR` veya `SPECIALIST` rollerinde ajanlar oluşturun.
   - Yalnızca güvenli kayıtlı araçları (`crm_search_companies`, `ops_list_tasks`, `rag_search_knowledge`, `ops_create_followup_task`) yetkilendirin. Rastgele shell/Python/dosya/HTTP aracı yoktur.
   - Hassas yazma araçları (`ops_create_followup_task`) ve yıkıcı/dış mesajlaşma içeren çoklu ajan talepleri otomatik olarak `BLOCKED_APPROVAL_REQUIRED` durumuna alınır.
2. **Knowledge (RAG) (`/knowledge` — Modül 6 & İş Akışı 3):**
   - Çalışma alanınıza metin/politika dokümanları yükleyin; tüm sorgular SQL düzeyinde `organization_id` ve `workspace_id` ile izole edilir.
   - Doküman içindeki prompt-injection kalıpları tespit edilir ve `<UNTRUSTED_RETRIEVED_DOCUMENT>` etiketleriyle izole edilir.
   - Alakalı doküman bulunmadığında sistem uydurma cevap üretmez, dürüstçe `NO_RELEVANT_RESULTS` döner.
3. **Prompt Studio (`/prompts` — Modül 7):**
   - Taslak (`DRAFT`) şablonlar oluşturun, güvenli `{{degisken}}` şemaları tanımlayın, sürümleri yayınlayın (`PUBLISHED` sürümler değiştirilemez), sürümler arası diff alın ve simülasyonda test edin.
   - Şablon metinlerinde API anahtarı veya kod çalıştırma etiketleri reddedilir.
4. **AI Evaluations (`/evaluations` — Modül 8):**
   - Tekrarlanabilir test veri setleri oluşturun; anahtar kelime, yapısal JSON, araç çağrısı, kaynak atfı ve prompt-injection güvenliği kontrollerini çalıştırın.
   - İki değerlendirme koşusunu karşılaştırarak (`Compare Runs`) regresyonları yakalayın. Simülasyon koşuları açıkça `SIMULATION_BASED` olarak etiketlenir.

---

## 3. Veritabanı Uyumluluğu Notu

- Yerel 8 GB RAM geliştirme ortamı `SQLite` (`sqlite+aiosqlite`) ve `SQLiteVectorStore` üzerinde doğrulanmıştır.
- `PgVectorStore` ve PostgreSQL 16 + `pgvector` uyumlu Alembic `0003_stage4_ai_core` migrasyonu üretim/CI için hazırlanmıştır; yerel makinede PostgreSQL sunucusu kurulu olmadığından PostgreSQL çalışma zamanı doğrulaması CI/PostgreSQL ortamına aittir.
