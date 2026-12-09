"""Lightweight backend TR/EN localization helper driven by Accept-Language / ?lang=."""

from __future__ import annotations

from typing import Any

from fastapi import Request


def resolve_lang(request: Request | None) -> str:
    """Resolve 'tr' or 'en' from explicit ?lang= query param or Accept-Language header."""
    if request is None:
        return "en"
    q_lang = (request.query_params.get("lang") or "").strip().lower()
    if q_lang.startswith("tr"):
        return "tr"
    if q_lang.startswith("en"):
        return "en"
    accept = (request.headers.get("accept-language") or "").strip().lower()
    if accept.startswith("tr"):
        return "tr"
    return "en"


_CAPABILITY_CATEGORY_TR: dict[str, str] = {
    "Revenue Operations": "Gelir Operasyonları",
    "Operations": "Operasyonlar",
    "Operations Management": "Operasyon Yönetimi",
    "Operations & Alerts": "Operasyon ve Bildirimler",
    "Data Management": "Veri Yönetimi",
    "Data Governance": "Veri Yönetişimi",
    "Analytics & BI": "Analitik ve İş Zekası",
    "Analytics & Compliance": "Analitik ve Uyumluluk",
    "AI Operations": "Yapay Zeka Operasyonları",
    "AI Knowledge": "Yapay Zeka Bilgi Sistemi",
    "Knowledge & Research": "Bilgi ve Araştırma",
    "AI Engineering": "Yapay Zeka Mühendisliği",
    "Tool Governance": "Araç Yönetişimi",
    "Workflow Automation": "İş Akışı Otomasyonu",
    "Integrations": "Entegrasyonlar",
    "Integrations & Protocol": "Entegrasyonlar ve Protokol",
    "Customer Operations": "Müşteri Operasyonları",
    "Customer Experience": "Müşteri Deneyimi",
    "Communications": "İletişim Kanalları",
    "Messaging": "Mesajlaşma",
    "Voice & Telephony": "Ses ve Telefon",
    "Governance & Approvals": "Yönetişim ve Onaylar",
    "Security Assurance": "Güvenlik Güvencesi",
    "Security & Assurance": "Güvenlik ve Güvence",
    "AI Reliability": "Yapay Zeka Güvenilirliği",
    "AI Reliability & Security": "AI Güvenilirlik ve Güvenlik",
    "Platform Reliability": "Platform Dayanıklılığı",
    "Observability": "Gözlemlenebilirlik",
}

_PREREQ_LABEL_TR: dict[str, str] = {
    "Active workspace created": "Aktif çalışma alanı oluşturuldu",
    "At least one company account recorded": "En az bir şirket hesabı kaydedildi",
    "At least one sales opportunity created": "En az bir satış fırsatı oluşturuldu",
    "At least one sales opportunity tracked": "En az bir satış fırsatı izleniyor",
    "At least one operational task created": "En az bir operasyonel görev oluşturuldu",
    "Tamper-evident Audit Trail initialized": "Bozulmaya karşı korumalı Denetim İzi etkin",
    "At least one AI agent configured": "En az bir AI ajanı yapılandırıldı",
    "Optional Gemini API key configured (only for LIVE mode)": "İsteğe bağlı Gemini API anahtarı yapılandırıldı (yalnızca CANLI mod)",
    "Coordinator and specialist agents configured": "Koordinatör ve uzman ajanlar yapılandırıldı",
    "At least one knowledge document indexed": "En az bir bilgi belgesi indekslendi",
    "At least one prompt template created": "En az bir istem (prompt) şablonu oluşturuldu",
    "At least one evaluation dataset created": "En az bir değerlendirme veri seti oluşturuldu",
    "At least one MCP server registered": "En az bir MCP sunucusu kaydedildi",
    "At least one read-only capability enabled for MCP exposure": "MCP paylaşımı için en az bir salt-okunur yetkinlik etkinleştirildi",
    "At least one workflow created": "En az bir iş akışı oluşturuldu",
    "API connector or webhook registered": "API bağlayıcısı veya webhook kaydedildi",
    "At least one automation provider connection configured": "En az bir otomasyon sağlayıcı bağlantısı yapılandırıldı",
    "AI provider key stored in Vault (optional in SIMULATION)": "Sırlar Kasasında AI sağlayıcı anahtarı kayıtlı (SİMÜLASYON'da isteğe bağlı)",
    "WhatsApp account configured": "WhatsApp hesabı yapılandırıldı",
    "At least one voice session created": "En az bir sesli oturum oluşturuldu",
    "Notifications emitted in organization": "Organizasyonda bildirimler üretildi",
    "Approval requests tracked": "Onay talepleri izleniyor",
    "At least one security test run completed": "En az bir güvenlik testi çalıştırması tamamlandı",
    "Architecture blueprint recorded": "Mimari taslak kaydedildi",
    "At least one Reliability Lab run completed": "En az bir Güvenilirlik Laboratuvarı çalıştırması tamamlandı",
}

_CAPABILITY_LIMITATIONS_TR: dict[str, list[str]] = {
    "crm-management": ["Harici e-posta ve WhatsApp senkronizasyonu ilgili entegrasyon sağlayıcıları yapılandırılınca etkinleşir."],
    "sales-pipeline": ["Çoklu para birimi kur dönüşümü ve harici faturalama canlı muhasebe bağlayıcısı gerektirir."],
    "business-operations": ["Harici bildirim gönderimi (e-posta/Slack) ilgili iletişim sağlayıcıları yapılandırılana kadar dahili olarak simüle edilir."],
    "task-management": ["Harici takvim senkronizasyonu için harici bağlayıcı kurulumu gerekir."],
    "data-import-export": ["Yalnızca CSV desteklenir (Excel .xlsx makroları desteklenmez). Mevcut iş kayıtlarını sessizce üzerine yazmaz."],
    "executive-dashboard": ["Dönem karşılaştırmaları yalnızca açık bir tarih aralığı ve önceki dönem kayıtları mevcut olduğunda görünür."],
    "business-reporting": ["Deterministik geçmiş raporlama sunar; öngörücü ML tahmini kapsam dışıdır."],
    "ai-agent-engine": [
        "Varsayılan SimulationLLMProvider çevrimdışı deterministik test modudur; gerçek harici LLM değildir.",
        "Hassas yazma araçları İnsan Onayı (HITL) için durdurulur; rastgele kabuk/HTTP araçları yasaktır.",
    ],
    "multi-agent-operations": [
        "Görev devretme derinliği kesin olarak sınırlıdır (çalıştırma başına en fazla 3 uzman ajan).",
        "Yıkıcı, üretim, finansal veya harici müşteri mesajlaşma niyetleri insan onayı için engellenir.",
    ],
    "document-intelligence": [
        "Yerel çevrimdışı mod deterministik hash gömücü kullanır (sinirsel anlamsal model değildir).",
        "PostgreSQL pgvector adaptörü CI/üretim için hazırdır; yerel SQLite üzerinde çalışmaz.",
    ],
    "prompt-engineering-studio": ["İstem testleri harici AI sağlayıcı anahtarı yapılandırılmadıkça varsayılan olarak SimulationLLMProvider kullanır."],
    "ai-evaluation-testing": ["SIMULATION_BASED koşular boru hattı, şema ve güvenlik sözleşmelerini doğrular; gerçek LLM doğruluğunu kanıtlamaz."],
    "mcp-gateway-client": [
        "Uzak CANLI MCP sunucuları yerel test sunucularına göre CANLI işaretlenmez; sahip onaylı HTTPS kaydı gerekir.",
        "FINANCIAL_OR_HIGH_IMPACT araçları politika ile engellenir; DESTRUCTIVE araçlar varsayılan olarak reddedilir.",
    ],
    "mcp-outbound-server": [
        "Kimlik doğrulamasız uzak MCP paylaşımı kasıtlı olarak yasaktır.",
        "Sırlar Kasası değerleri, ham veritabanı sorguları, kısıtlanmamış denetim günlükleri ve onaysız yazmalar asla paylaşılamaz.",
    ],
    "workflow-automation-center": [
        "Zamanlanmış iş akışları yerleşik zamanlayıcı işçisi (WORKFLOW_SCHEDULER_ENABLED=true) veya manuel tetikleme ile çalışır.",
        "Rastgele Python, kabuk, SQL veya eval ifadeleri kesinlikle yasaktır.",
    ],
    "api-webhook-hub": ["Genel REST bağlayıcısı tek başına satıcıya özel OAuth entegrasyonu yerine geçmez."],
    "integration-marketplace-adapters": [
        "Simülasyon adaptörleri sözleşmeleri çevrimdışı doğrular; gerçek harici çalıştırma iddiasında bulunmaz.",
        "Zapier yalnızca Catch Hook webhook tetiklemeyi destekler.",
    ],
    "ai-customer-support": ["Yanıt taslağı ve bilgi araması varsayılan olarak SİMÜLASYON modunda çalışır; canlı gönderim açık kanal bağlantısı gerektirir."],
    "whatsapp-business-assistant": ["Canlı Meta WABA veya telefon numarası sağlanmamıştır; SANDBOX/LIVE çağrıları varsayılan olarak kapalıdır."],
    "voice-ai-telephony-ops": ["Yalnızca yerel ses yükleme ve deterministik simülasyon desteklenir; canlı telefon araması yapılmaz."],
    "omnichannel-notification-center": ["Yerel ortamda canlı SMTP etkin değildir; e-posta bildirimleri SİMÜLASYON modunda çalışır."],
    "unified-human-approval-center": ["Süre aşımı yükseltmeleri yerel ortamda /sweep-expired veya zamanlayıcı üzerinden tetiklenir."],
    "security-testing-center": ["Yalnızca dahili kontrollü güvenlik testlerini çalıştırır; üçüncü taraf sızma testinin yerini almaz."],
    "nexora-ai-reliability-lab": ["Yerel ortamda SIMULATION_BASED çalışır; canlı harici sağlayıcı kıyaslamaları açık onay ve API anahtarı gerektirir."],
    "reliability-error-handling": ["Tek düğümlü yerel geliştirme profilinde devre kesici durumu süreç içi bellekte tutulur."],
    "monitoring-observability": ["Harici OTLP toplayıcıya otomatik gönderim yerine yetkilendirilmiş OTLP JSON dışa aktarımı sunar."],
}

_CAPABILITY_TR: dict[str, dict[str, str]] = {
    "crm-management": {
        "title": "CRM Yönetimi",
        "business_problem": "Müşteri hesapları, kişiler ve adaylar tablolara dağılmış durumda; satış ekipleri güncel bağlamı kaybediyor.",
        "expected_outcome": "Kiracı izoleli şirketler, kişiler, adaylar ve etkileşim geçmişi tek merkezde yönetilir.",
    },
    "sales-pipeline": {
        "title": "Satış Hunisi ve Fırsat Yönetimi",
        "business_problem": "Teklif aşamaları ve kazanım olasılıkları standart değil; gelir tahmini zorlaşıyor.",
        "expected_outcome": "Aşamalı fırsat takibi, tahmini değer ve kazanma/kaybetme oranları canlı izlenir.",
    },
    "business-operations": {
        "title": "İş Operasyonları Merkezi",
        "business_problem": "Tekrarlayan ekip işleri ve operasyonel iş akışları merkezi sorumluluk olmadan yürütülüyor.",
        "expected_outcome": "Durum geçişleri denetlenen, önceliklendirilmiş operasyon kayıtları ve çalışma alanları sağlanır.",
    },
    "task-management": {
        "title": "Görev ve Takip Yönetimi",
        "business_problem": "Müşteri takipleri ve operasyon aksiyonları gecikiyor veya sahipsiz kalıyor.",
        "expected_outcome": "Atanabilir, öncelikli ve son tarihli görevler otomasyonlar ve AI ajanlarıyla bağlantılı çalışır.",
    },
    "data-import-export": {
        "title": "Güvenli CSV Veri İçe/Dışa Aktarım",
        "business_problem": "Toplu veri aktarımı formül enjeksiyonu riski ve doğrulama eksikliği nedeniyle hataya açık.",
        "expected_outcome": "Formül korumalı, şema doğrulamalı ve denetim izli CSV içe/dışa aktarım süreçleri.",
    },
    "executive-dashboard": {
        "title": "Yönetici Özeti Paneli",
        "business_problem": "Yöneticiler CRM, operasyonlar ve AI otomasyon durumunu tek bakışta göremiyor.",
        "expected_outcome": "Çalışma alanı ve tarih filtreli canlı KPI özeti ve 5 adımlı işletme başlangıç rehberi.",
    },
    "business-reporting": {
        "title": "İşletme Raporlama ve Analiz",
        "business_problem": "Operasyon ve satış metriklerini dışa aktarmak ve dönemsel karşılaştırmak manuel zaman alıyor.",
        "expected_outcome": "Filtrelenebilir özet raporlar ve denetlenmiş CSV/JSON dışa aktarım.",
    },
    "ai-agent-engine": {
        "title": "Yönetişimli AI Ajan Motoru",
        "business_problem": "Standart sohbet botları işletme araçlarına güvenli biçimde bağlanamıyor veya yetkisiz işlem riski taşıyor.",
        "expected_outcome": "İzin listeli araçlar, kalıcı oturum hafızası, insan onay kapısı ve BYOK destekli AI ajanları.",
    },
    "multi-agent-operations": {
        "title": "Çoklu Ajan Orkestrasyonu",
        "business_problem": "Karmaşık görevler tek bir genel ajanla çözülemiyor; uzman roller arasında koordinasyon gerekiyor.",
        "expected_outcome": "Koordinatör ve uzman ajanlar arasında sınırlı, denetimli görev devri ve yapılandırılmış raporlama.",
    },
    "document-intelligence": {
        "title": "Bilgi Tabanı ve Belge Zekası (RAG)",
        "business_problem": "Şirket prosedürleri ve politikaları dosyalarda saklı kaldığı için AI yanıtları halüsinasyon üretebiliyor.",
        "expected_outcome": "Kiracı izoleli belge indeksleme, kaynak atıflı arama ve güvenilmeyen metin sınırı koruması.",
    },
    "prompt-engineering-studio": {
        "title": "İstem (Prompt) Stüdyosu",
        "business_problem": "Dağınık ve sürümsüz sistem istemleri tutarsız AI davranışlarına yol açıyor.",
        "expected_outcome": "Değişmez sürümleme, güvenli değişken yer tutucuları ve yayınlama geçmişi.",
    },
    "ai-evaluation-testing": {
        "title": "AI Değerlendirme ve Test Merkezi",
        "business_problem": "Model veya istem değişikliklerinin kaliteyi bozup bozmadığı ölçülmeden canlıya alınıyor.",
        "expected_outcome": "Altın veri setleri, doğruluk/dayanak puanlaması ve sürüm karşılaştırması.",
    },
    "mcp-gateway-client": {
        "title": "MCP Araç Geçidi ve Yönetişimi",
        "business_problem": "Harici AI araç sunucuları denetimsiz şema değişikliği ve yetki aşımı riski taşıyor.",
        "expected_outcome": "6 kademeli risk politikası, SHA-256 şema parmak izi onayı ve varsayılan kapalı araç güvenliği.",
    },
    "mcp-outbound-server": {
        "title": "NEXORA Dışa Açık MCP Sunucusu",
        "business_problem": "Yetkili yerel geliştirici araçlarının NEXORA salt-okunur bağlamına güvenli erişmesi gerekiyor.",
        "expected_outcome": "Yalnızca yerel (LOCAL_ONLY) ve salt-okunur yetki sınırıyla denetimli MCP dışa paylaşımı.",
    },
    "workflow-automation-center": {
        "title": "Görsel İş Akışı Otomasyon Merkezi",
        "business_problem": "Tekrarlayan işletme adımları kod yazmadan görsel olarak kurgulanıp güvenle çalıştırılamıyor.",
        "expected_outcome": "Sürükle-bırak düğüm editörü, 10 hazır işletme şablonu, onay kapıları ve başarısız adımdan yeniden oynatma.",
    },
    "api-webhook-hub": {
        "title": "API, Webhook ve Kanal Bağlayıcı Merkezi",
        "business_problem": "Harici API'ler, Telegram, Gmail ve webhook'lar SSRF ve imza doğrulaması olmadan risk oluşturuyor.",
        "expected_outcome": "Kasa şifreli Telegram/Gmail/REST bağlantıları, HMAC-SHA256 webhook imzası ve SSRF koruması.",
    },
    "integration-marketplace-adapters": {
        "title": "Entegrasyon Pazaryeri ve Otomasyon Adaptörleri",
        "business_problem": "Mevcut n8n, Make veya Zapier kurulumlarıyla güvenli köprü kurulması gerekiyor.",
        "expected_outcome": "Dürüst bağlantı durumu etiketleriyle onaylı adaptör kaydı ve yaşam döngüsü yönetimi.",
    },
    "ai-customer-support": {
        "title": "Birleşik Gelen Kutusu ve AI Müşteri Desteği",
        "business_problem": "WhatsApp, Telegram, Gmail ve Web Chat mesajları ayrı ekranlarda takip edilip yanıtlar gecikiyor.",
        "expected_outcome": "Tek Birleşik Gelen Kutusu, AI yanıt önerisi, onaylı gönderim ve anında insan operatöre devir.",
    },
    "whatsapp-business-assistant": {
        "title": "WhatsApp Business İletişim Merkezi",
        "business_problem": "Meta 24 saat penceresi, izin takibi ve gönderim öncesi onay kuralları manuel yönetilemiyor.",
        "expected_outcome": "HMAC imzalı webhook, 24 saat penceresi uyumu, onay kapılı AI taslakları ve bağlantı testi.",
    },
    "voice-ai-telephony-ops": {
        "title": "Sesli AI ve Telefon Operasyonları",
        "business_problem": "Çağrı transkriptleri, özetler ve takip aksiyonları CRM kayıtlarına manuel aktarılıyor.",
        "expected_outcome": "PII maskeli çağrı transkriptleri, yapılandırılmış oturum kayıtları ve denetimli ses akışları.",
    },
    "omnichannel-notification-center": {
        "title": "Çok Kanallı Bildirim Merkezi",
        "business_problem": "Kritik onaylar, şikayetler ve sistem uyarıları ilgili ekip üyelerine zamanında ulaşmıyor.",
        "expected_outcome": "Uygulama içi, webhook ve kanal yönlendirmeli teslimat takibi ve yeniden deneme kaydı.",
    },
    "unified-human-approval-center": {
        "title": "Birleşik İnsan Onayı (HITL) Merkezi",
        "business_problem": "Ajanlar, iş akışları ve mesaj kanallarındaki riskli işlemler dağınık onay kuyruklarında kayboluyor.",
        "expected_outcome": "SHA-256 argüman bağlı, kendi kendini onaylama engelli, tek kullanımlık merkezi onay ekranı.",
    },
    "security-testing-center": {
        "title": "Dahili Güvenlik Test Merkezi",
        "business_problem": "RBAC, kiracı izolasyonu, SSRF ve istem enjeksiyonu savunmalarının düzenli doğrulanması gerekiyor.",
        "expected_outcome": "Deterministik güvenlik test paketleri ve denetlenebilir bulgu raporlaması.",
    },
    "nexora-ai-reliability-lab": {
        "title": "NEXORA AI Güvenilirlik Laboratuvarı",
        "business_problem": "AI güvenliği, dayanaklılık, gecikme/maliyet ve sürüm geçiş kriterleri tek kapıda ölçülemiyor.",
        "expected_outcome": "RL-1/RL-2/RL-3 ve ayrı Canlı Gemini kabul paketleri ile SHA-256 kanıtlı Sürüm Kapısı.",
    },
    "reliability-error-handling": {
        "title": "Dayanıklılık, Yeniden Deneme ve DLQ Merkezi",
        "business_problem": "Başarısız entegrasyon ve iş akışı adımları izlenmezse veri kaybı veya mükerrer yan etki oluşur.",
        "expected_outcome": "Devre kesici, ölü mektup kuyruğu (DLQ) ve idempotent güvenli kurtarma kontrolleri.",
    },
    "monitoring-observability": {
        "title": "İzleme, Telemetri ve OpenTelemetry",
        "business_problem": "API gecikmeleri, hata oranları ve AI token/maliyet kullanımı şeffaf biçimde izlenemiyor.",
        "expected_outcome": "p50/p95/p99 gecikme metrikleri, dürüst maliyet tahmini ve W3C/gen_ai.* OTLP JSON iz dışa aktarımı.",
    },
}


def localize_capabilities(items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    if lang != "tr":
        return items
    out: list[dict[str, Any]] = []
    for item in items:
        copy = dict(item)
        key = str(copy.get("key") or "")
        tr = _CAPABILITY_TR.get(key)
        cat = str(copy.get("category") or "")
        copy["category"] = _CAPABILITY_CATEGORY_TR.get(cat, cat)
        if tr:
            copy["title"] = tr["title"]
            copy["business_problem"] = tr["business_problem"]
            copy["expected_outcome"] = tr["expected_outcome"]
        tr_lims = _CAPABILITY_LIMITATIONS_TR.get(key)
        if tr_lims:
            copy["limitations"] = list(tr_lims)
        prereqs = copy.get("prerequisites")
        if isinstance(prereqs, list):
            copy["prerequisites"] = [
                {
                    **p,
                    "label": _PREREQ_LABEL_TR.get(str(p.get("label") or ""), str(p.get("label") or "")),
                }
                for p in prereqs
                if isinstance(p, dict)
            ]
        stage_target = str(copy.get("stage_target") or "")
        for src, dst in (
            ("Stage ", "Aşama "),
            ("(Operational in SIMULATION / LOCAL)", "(SİMÜLASYON / YEREL Aktif)"),
            ("(Operational in SIMULATION)", "(SİMÜLASYON Modunda Aktif)"),
            ("(Operational)", "(Aktif)"),
            ("(Simulation Verified)", "(Simülasyon Doğrulandı)"),
            ("(Local Protocol Verified / Remote Allowlist Required)", "(Yerel Protokol Doğrulandı / Uzak İzin Listesi Gerekli)"),
            ("(LOCAL_ONLY Mode)", "(Yalnızca Yerel Mod)"),
            ("(Generic REST & Signed Webhooks Operational)", "(Genel REST ve İmzalı Webhook Aktif)"),
            ("(Simulation Adapters Verified; External Providers Disabled by Default)", "(Simülasyon Doğrulandı; Harici Sağlayıcılar Varsayılan Kapalı)"),
            ("AI Ready / Aşama 7 Live Channels", "AI Hazır / Aşama 7 Canlı Kanallar"),
            ("(SIMULATION Verified; External Cloud API Disabled by Default)", "(SİMÜLASYON Doğrulandı; Harici Bulut API Varsayılan Kapalı)"),
            ("(Local Audio & SIMULATION Verified; Live Telephony Disabled)", "(Yerel Ses ve SİMÜLASYON Doğrulandı; Canlı Telefon Kapalı)"),
            ("(In-App, Webhook & SIMULATION Email/WhatsApp Operational)", "(Uygulama İçi, Webhook ve SİMÜLASYON E-posta/WhatsApp Aktif)"),
            ("(Internal Controlled Engine Operational)", "(Dahili Kontrollü Motor Aktif)"),
            ("(RL-1, RL-2, RL-3 & Hardened CLI Operational in SIMULATION Mode)", "(RL-1/2/3 ve CLI SİMÜLASYON Modunda Aktif)"),
        ):
            stage_target = stage_target.replace(src, dst)
        copy["stage_target"] = stage_target
        out.append(copy)
    return out


_ONBOARDING_STEP_TR: dict[str, dict[str, str]] = {
    "create_workspace": {
        "title": "Operasyonel Çalışma Alanını Doğrula veya Oluştur",
        "category": "Temel Kurulum",
        "description": "Çalışma Alanları bölümünden ekibiniz için en az bir izole çalışma alanı oluşturun.",
    },
    "configure_rbac_team": {
        "title": "RBAC Rollerini ve Ekip Üyelerini Yapılandır",
        "category": "Güvenlik",
        "description": "Ayarlar bölümünden en az yetki ilkesiyle ekip üyeleri ekleyin (OPS_MANAGER, AI_ENGINEER, AUDITOR, VIEWER).",
    },
    "store_vault_secret": {
        "title": "Entegrasyon Kimlik Bilgilerini Kasa'ya Kaydet",
        "category": "Güvenlik",
        "description": "Webhook HMAC gizli anahtarlarını ve harici sağlayıcı anahtarlarını AES-256-GCM Sırlar Kasasında saklayın.",
    },
    "index_first_rag_doc": {
        "title": "İlk Şirket Politikasını Bilgi Tabanına (RAG) Yükle",
        "category": "AI Operasyonları",
        "description": "Bir şirket prosedürü veya SSS belgesi yükleyip kaynak atıflı aramayı doğrulayın.",
    },
    "verify_audit_chain": {
        "title": "Bozulmaya Karşı Korumalı Denetim Zincirini Doğrula",
        "category": "Uyumluluk",
        "description": "Denetim İzi ekranını açıp SHA-256 hash zinciri bütünlüğünü doğrulayın.",
    },
    "run_reliability_gate": {
        "title": "AI Güvenilirlik Laboratuvarı Sürüm Kapısını Çalıştır",
        "category": "Güvenilirlik",
        "description": "Yerleşik RL-1/RL-2/RL-3 değerlendirme paketlerini çalıştırıp SHA-256 kanıt özetini inceleyin.",
    },
}

_DOC_ARTICLE_TR: dict[str, dict[str, str]] = {
    "getting-started-tenant-setup": {
        "title": "Kiracı, Çalışma Alanı ve RBAC Hızlı Başlangıç",
        "category": "Başlangıç",
        "summary": "İzole çalışma alanları oluşturun, en az yetki ilkesiyle ekip üyeleri ekleyin ve aktif organizasyon bağlamını doğrulayın.",
        "body_markdown": (
            "## 1. Organizasyon ve Çalışma Alanı İzolasyonu\n"
            "NEXORA içindeki her kayıt `organization_id` ve isteğe bağlı `workspace_id` ile kesin olarak izole edilir. "
            "Yetkisiz bir kiracı için gönderilen `X-Organization-ID` başlığı `403 Forbidden` ile reddedilir.\n\n"
            "## 2. En Az Yetki (Least-Privilege) RBAC Rolleri\n"
            "Günlük kullanım için `VIEWER` veya `AGENT_OPERATOR`, istem/RAG/değerlendirme için `AI_ENGINEER`, "
            "operasyonel onaylar için `OPS_MANAGER` ve salt-okunur denetim doğrulaması için `AUDITOR` atayın."
        ),
    },
    "security-and-hitl-governance": {
        "title": "Sırlar Kasası, İnsan Onayı (HITL) ve Hash Zincirli Denetim İzi",
        "category": "Güvenlik",
        "summary": "Harici anahtarları AES-256-GCM Sırlar Kasasında saklayın, kendi kendini onaylamayı engelleyin ve SHA-256 denetim bütünlüğünü doğrulayın.",
        "body_markdown": (
            "## 1. AES-256-GCM Sırlar Kasası\n"
            "Ham API anahtarlarını istemlere, bağlayıcı JSON yapılandırmalarına veya günlüklere asla yazmayın. "
            "Anahtarları `/vault` veya BYOK üzerinden şifreleyerek kaydedin.\n\n"
            "## 2. Birleşik İnsan Onayı Merkezi\n"
            "Yüksek riskli yazma işlemleri argümanları SHA-256 (`payload_sha256`) ile bağlar, kendi kendini onaylamayı engeller (`403`) "
            "ve süresi dolmuş ya da tüketilmiş onayların tekrarını reddeder (`409`)."
        ),
    },
    "ai-agents-and-rag-playbook": {
        "title": "Yönetişimli AI Ajanları, Doğal Araç Çağrısı ve RAG Dayanaklılığı",
        "category": "AI Operasyonları",
        "summary": "İzin listeli araçlar, katı parametre doğrulaması, güvenilmeyen RAG sınırları ve dürüst kaynak atıflarıyla ajan çalıştırın.",
        "body_markdown": (
            "## 1. Güvenli Araç Çalıştırma\n"
            "Ajanlar yalnızca `allowed_tools` listesinde tanımlı ve çağıran kullanıcının RBAC izinleriyle eşleşen araçları çalıştırabilir.\n\n"
            "## 2. PII ve Ücretsiz Katman Güvenliği\n"
            "Gerçek müşteri kişisel verilerini (PII) harici ücretsiz LLM katmanlarına asla göndermeyin; yerel testlerde `SIMULATION` veya sentetik veri kullanın."
        ),
    },
    "integrations-and-mcp-safety": {
        "title": "Entegrasyon SDK'sı, İmzalı Webhook'lar ve MCP 6 Kademeli Risk Yönetişimi",
        "category": "Entegrasyonlar",
        "summary": "REST API, Telegram, Gmail, HMAC-SHA256 webhook ve MCP sunucularını SSRF ve mod dürüstlüğü korumalarıyla bağlayın.",
        "body_markdown": (
            "## 1. Mod Dürüstlüğü (`SIMULATION` / `LOCAL` / `SANDBOX` / `LIVE`)\n"
            "Harici otomasyon, WhatsApp, Telegram ve Gmail çağrıları varsayılan olarak güvenle kapalıdır.\n\n"
            "## 2. MCP Geçidi\n"
            "Keşfedilen MCP araçları varsayılan olarak `DISABLED` başlar ve SHA-256 şema parmak izi onayı gerektirir."
        ),
    },
    "reliability-lab-release-gate": {
        "title": "AI Güvenilirlik Laboratuvarı (RL-1/RL-2/RL-3 ve Canlı Gemini Kapısı)",
        "category": "Güvenilirlik",
        "summary": "Güvenlik, dayanaklılık, gecikme/maliyet, kaos ve ayrıştırılmış canlı Gemini kapılarını SHA-256 kanıt raporlarıyla çalıştırın.",
        "body_markdown": (
            "## 1. Kesin SIMULATION ve LIVE Ayrımı\n"
            "Çevrimdışı paketler (`rl1-*`, `rl2-*`, `rl3-*`) ağ çağrısı yapmadan platform korumalarını doğrular. "
            "Canlı paket sonuçları çevrimdışı puanlarla asla karıştırılmaz."
        ),
    },
}


def localize_onboarding_items(items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    if lang != "tr":
        return items
    out: list[dict[str, Any]] = []
    for item in items:
        copy = dict(item)
        tr = _ONBOARDING_STEP_TR.get(str(copy.get("step_key") or ""))
        if tr:
            copy["title"] = tr["title"]
            copy["category"] = tr["category"]
            copy["description"] = tr["description"]
        out.append(copy)
    return out


def localize_doc_articles(items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    if lang != "tr":
        return items
    out: list[dict[str, Any]] = []
    for item in items:
        copy = dict(item)
        tr = _DOC_ARTICLE_TR.get(str(copy.get("slug") or ""))
        if tr:
            copy["title"] = tr["title"]
            copy["category"] = tr["category"]
            copy["summary"] = tr["summary"]
            copy["body_markdown"] = tr["body_markdown"]
        out.append(copy)
    return out
