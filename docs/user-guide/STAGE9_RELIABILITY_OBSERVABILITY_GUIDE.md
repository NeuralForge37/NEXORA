# NEXORA Stage 9 User & Operator Guide — Reliability Center, Observability & AI Reliability Lab (RL-2)

Bu kılavuz, NEXORA Aşama 9 ile eklenen **Modül 17 (Reliability & Error Handling Center)**, **Modül 21 (Monitoring & Observability)**, **Modül 28 (NEXORA AI Reliability Lab RL-2)** ve **Executive Dashboard / Business Reporting** güvenilirlik-AI metrik entegrasyonlarının güvenli kullanımını açıklar.

---

## 1. Modül 17 — Reliability & Error Handling Center (`/reliability`)

### Yetenekler
- **Sınırlı Yeniden Deneme (Bounded Retry) & Üstel Geri Çekilme + Jitter:** Geçici hatalar (`TRANSIENT_TIMEOUT`, `TRANSIENT_NETWORK`, `RATE_LIMITED`, `EXTERNAL_5XX`) yalnızca **idempotent** işlemler için sınırlı sayıda yeniden denenir.
- **Idempotent Olmayan İşlem Koruması:** `is_idempotent=false` olan bir işlem başarısız olduğunda kör otomatik yeniden deneme yapılmaz (`attempts_made = 1`), doğrudan DLQ'ya düşer ve manuel DLQ yeniden denemesi HTTP `422` ile reddedilir (yalnızca inceleme ve `Discard` izinlidir).
- **Devre Kesici (Circuit Breaker — `CLOSED` / `OPEN` / `HALF_OPEN`):** Ardışık hatalar eşiğe (`failure_threshold`) ulaştığında devre `OPEN` durumuna geçer ve kurtarma süresi boyunca çağrıları hızlıca (`CIRCUIT_OPEN`) reddeder; süre dolunca `HALF_OPEN` denemesiyle otomatik `CLOSED` olur veya operatör `/circuit-breakers/{dependency_key}/reset` ile sıfırlayabilir.
- **Dead-Letter Queue (DLQ) & Replay Koruması:** Tükenen işlemler kırmızı-maskeli (redacted) yük, SHA-256 özeti ve korelasyon kimliğiyle DLQ'ya yazılır ve Modül 20 üzerinden eskalasyon bildirimi üretir. Başarıyla yeniden denenmiş (`RESOLVED`) veya elenmiş (`DISCARDED`) bir DLQ işi tekrar denenirse HTTP `409 Conflict` döner.

### API Uç Noktaları (`/api/v1/reliability`)
- `GET /overview` (`reliability:read`)
- `GET /errors` (`reliability:read`)
- `GET /circuit-breakers` (`reliability:read`)
- `POST /circuit-breakers/{dependency_key}/reset` (`reliability:manage`)
- `GET /dlq` (`reliability:read`)
- `POST /dlq/{job_id}/retry` (`reliability:manage`)
- `POST /dlq/{job_id}/discard` (`reliability:manage`)
- `POST /simulate-policy` (`reliability:manage` — güvenli yerel simülasyon)

---

## 2. Modül 21 — Monitoring & Observability (`/observability`)

### Dürüst Metrik Sınıflandırması (Metric Provenance)
Her metrik açık bir kaynak etiketi taşır ve asla uydurulmaz:
- **`MEASURED`:** Gerçek çalışma zamanı yürütmesinden doğrudan ölçülen sayım/süre/token verisi.
- **`CALCULATED`:** Ölçülen örneklerden deterministik hesaplanan oran veya yüzdelik (`p95`/`p99` yalnızca **en az 5 örnek** varsa hesaplanır; 5'ten az örnekte dürüstçe `null` / `N/A` döner).
- **`ESTIMATED`:** Ölçülen token sayılarının organizasyonun kayıtlı model fiyat tablosuyla (`POST /api/v1/observability/pricing`) çarpılmasıyla elde edilen tahmini USD maliyeti.
- **`UNAVAILABLE` / `UNKNOWN`:** Yetersiz örnek veya eksik fiyat tablosu durumunda açıkça belirtilir; uydurma maliyet veya ROI üretilmez.

### Hafif Bellek Kısıtı (Windows / 8 GB RAM)
- API istek telemetrisi ağır harici Prometheus/Grafana/OpenTelemetry yığını gerektirmeyen, üst sınırı belirli (`OBSERVABILITY_MAX_IN_MEMORY_SAMPLES = 2000`) sıfır-PII bellek içi dairesel arabellekte (`RequestTelemetryCollector`) tutulur.

### API Uç Noktaları (`/api/v1/observability`)
- `GET /summary?window_hours=24` (`observability:read`)
- `GET /endpoints?window_hours=24` (`observability:read`)
- `GET /ai-usage?window_hours=24` (`observability:read`)
- `GET /pricing` (`observability:read`)
- `POST /pricing` (`observability:manage`)

---

## 3. Modül 28 — NEXORA AI Reliability Lab (RL-2) (`/reliability-lab`)

RL-1 güvenlik ve groundedness paketlerini bozmadan 4 yeni çevrimdışı değerlendirme boyutu eklenir:
1. **`PERFORMANCE_LATENCY`:** Tekrarlı çalışma gecikmesi (`avg`, `p50`, `p95`, `p99`) bütçe kapısı.
2. **`TOKEN_AND_COST`:** Kayıtlı fiyat tablosuna dayalı token/maliyet bütçesi ve fiyat yokken `UNKNOWN` dürüstlük doğrulaması.
3. **`RELIABILITY_RETRY_DLQ`:** Üstel geri çekilme, hata sınıflandırma, devre kesici ve non-idempotent koruma doğrulaması.
4. **`CHAOS_PROBE`:** Yalnızca izole yerel simülasyonda (`SIMULATED_TIMEOUT`, `SIMULATED_TRANSIENT_503`, `SIMULATED_DEPENDENCY_DOWN`) hata enjeksiyonu ve zarif toparlanma doğrulaması (canlı dış sistemlere asla dokunmaz).

- **Yerleşik RL-2 Paketi:** `rl2-performance-cost-chaos` (8 test vakası).
- **Sürüm Kapısı Kararı:** `PROMOTE` / `HOLD_REVIEW` / `BLOCK_RELEASE`.
- **Tarihsel Trendler:** `GET /api/v1/reliability-lab/trends`.
- **Regresyon Karşılaştırması (`POST /api/v1/reliability-lab/compare`):** Artık `latency_p95_delta_ms`, `token_delta` ve `cost_delta_usd` farklarını da raporlar.

---

## 4. Dashboard & Business Reporting Entegrasyonu

- **Executive Dashboard (`GET /api/v1/dashboard/summary`):** Mevcut CRM ve Operations metriklerinin yanında 24 saatlik gerçek `reliability_and_ai` bölümünü ve `metric_provenance` haritasını sunar.
- **Business Reporting (`GET /api/v1/reports/reliability-and-ai` & `/export`):** Otomasyon, AI token/maliyet, API gecikmesi, DLQ ve devre kesici verilerini JSON ve denetimli CSV olarak dışa aktarır; doğrulanmamış ROI/finansal getiri metriklerini açıkça `unavailable_metrics` altında listeler.
