# AGENTS.md — NEXORA Mühendislik ve Yönetişim Kuralları

Bu belge, NEXORA projesinde çalışan tüm yapay zekâ mühendislik ajanlarının uymak zorunda olduğu bağlayıcı kuralları tanımlar.

---

## 1. Proje Kapsamı ve Portföy İzolasyonu

- **Çalışma Alanı:** Tüm NEXORA dosyaları yalnızca `C:\Users\Duygunur Çaycı\Desktop\NEXORA` altında oluşturulur.
- **Diğer Projeleri Koru:** Bilgisayardaki diğer portföy projelerine, depolara veya veritabanlarına dokunulmaz, birleştirme veya üzerine yazma yapılmaz.
- **Hedef Kapsam:** 27 modülün tamamı ortak Modüler Monolit mimari içinde geliştirilir; hiçbir modül sessizce kapsam dışı bırakılmaz.

---

## 2. 15 Temel Geliştirme İlkesi

1. Önce araştır, sonra karar ver, sonra uygula.
2. Mevcut çalışma alanını incelemeden proje oluşturma veya dosya değiştirme.
3. Sıfırdan yeniden yazmak yerine mevcut ve çalışan yapıyı koru.
4. Gereksiz teknoloji, servis ve bağımlılık ekleme.
5. Mikroservis karmaşası oluşturma; başlangıç mimarisi **Modüler Monolit** olsun.
6. Her modül gerçek işlevselliğe sahip olsun.
7. Sadece görsel olarak çalışan ama arka ucu olmayan ekranlar üretme.
8. Sahte API bağlantılarını gerçek entegrasyon gibi gösterme (`SIMULATION`, `SANDBOX`, `LIVE` modlarını ayır).
9. Test edilmemiş özelliği tamamlandı olarak işaretleme.
10. Hata varsa gizleme; nedenini bul ve düzelt.
11. Kod kalitesini, güvenliği ve sürdürülebilirliği önceliklendir.
12. Her önemli değişiklikten sonra test çalıştır.
13. Gereksiz yere çalışan özellikleri bozma.
14. Proje dokümantasyonunu sürekli güncel tut.
15. Bütün modüllerin ortak mimariyle uyumlu olmasını sağla.

---

## 3. Açık Onay Gerektiren İşlemler

Aşağıdaki işlemlerden herhangi biri gerekmeden önce proje sahibinden açık onay alınır:

- Geri döndürülemeyen dosya veya veri silme.
- Mevcut projelerin üzerine yazma veya onları değiştirme.
- Gerçek hesaplardan mesaj gönderme veya müşterilerle iletişim kurma.
- Herkese açık yayın, canlı dağıtım veya GitHub'a push (`git push`).
- Ödeme, abonelik, ücretli servis veya ücret doğurabilecek işlem.
- Gerçek kullanıcı verisini harici bir servise gönderme (özellikle Gemini Free Tier üzerinde PII yasaktır).
- Güvenlik ayarlarını zayıflatma veya kimlik bilgilerini dışarı aktarma.

---

## 4. Doğrulanmış Yerel Ortam Kuralları (Windows 11)

- **Shell:** Windows PowerShell 5.1 (`ExecutionPolicy = Restricted`). Güvenlik politikası gevşetilmez; `npm` yerine `npm.cmd`, `npx` yerine `npx.cmd` kullanılır.
- **Python Sürümü:** Sistemde `Python 3.15.2` ve `uv 0.13.7` kurulu. Native wheel uyumluluğu için backend sanal ortamı `uv` ile Python `3.12` (`>=3.12,<3.14`) olarak sabitlenir ve `.venv\Scripts\python.exe` doğrudan çağrılır.
- **Donanım Kısıtı (7.66 GB RAM / ~1.21 GB boş):** Aynı anda ağır servisler (Docker Desktop + PostgreSQL + n8n + Redis + tam izleme yığını) çalıştırılmaz. Geliştirme sırasında hafif çekirdek profil veya `sqlite_dev_fallback` modu tercih edilir; Docker profilleri isteğe bağlı (`core`, `automation`, `observability`) ayrılır.

---

## 5. Mod Dürüstlüğü Sözleşmesi (`SIMULATION` / `SANDBOX` / `LIVE`)

| Mod | Anlamı | Kullanım Kuralı |
|---|---|---|
| `SIMULATION` | Deterministik yerel simülatör adaptörü | API anahtarı veya harici hesap yokken geliştirme ve CI testleri için kullanılır; UI ve API yanıtlarında açıkça `SIMULATION` olarak etiketlenir. |
| `SANDBOX` | Sağlayıcı test ortamı (ör. Meta Test Number, Google OAuth Testing Mode, yerel self-hosted n8n) | Gerçek test kimlik bilgileri gerektirir; canlı müşteri verisi gönderilmez. |
| `LIVE` | Gerçek üretim hesabı ve gerçek harici işlem | Yalnızca proje sahibinin açık onayı, Secrets Vault kaydı ve doğrulanan güvenlik kontrolleri sonrasında etkinleştirilir. |

---

## 6. Aşama Geçişi ve Raporlama Standardı

- Bir aşamanın kabul kriterleri doğrulanmadan sonraki aşamaya geçilmez.
- Bir teknoloji gerçekten kurulup test edilmeden `prompts/integration-master/` altına nihai Integration Master Prompt yazılmaz.
- Her aşama sonunda rapor mutlaka şu başlıklardan oluşur: `AŞAMA`, `DURUM`, `YAPILANLAR`, `TESTLER`, `GÜVENLİK`, `ENGELLER`, `SONRAKİ ADIM`.
