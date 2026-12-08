# NEXORA Sistem Keşif ve Ortam Doğrulama Raporu (Aşama 1)

**Tarih:** 2026-12-08  
**Çalışma Dizini:** `C:\Users\Duygunur Çaycı\Desktop\NEXORA`

---

## 1. Çalışma Alanı ve Git Durumu

- Başlangıçta `C:\Users\Duygunur Çaycı\Desktop\NEXORA` klasörü tamamen boştu ve mevcut bir `.git` deposu yoktu (`NO_GIT_REPO`).
- Diğer portföy projeleriyle hiçbir çakışma veya müdahale olmadan temiz yerel `main` dalı başlatıldı (uzak depo veya `git push` yok).

## 2. Doğrulanmış Donanım ve İşletim Sistemi

| Özellik | Doğrulanmış Değer | Mimari Etkisi |
|---|---|---|
| **İşletim Sistemi** | `Windows-11-10.0.26300-SP0` (AMD64) | Windows yol ve süreç kuralları uygulanır |
| **PowerShell** | `5.1.26100.10068`, `ExecutionPolicy = Restricted` | `npm.ps1`/`npx.ps1` çalışmaz → `npm.cmd`/`npx.cmd` kullanılır; `.venv\Scripts\python.exe` doğrudan çağrılır |
| **CPU** | 8 mantıksal çekirdek | Paralel test ve async worker için yeterli |
| **RAM** | **7.66 GB toplam / 1.21 GB boş (%84 kullanımda)** | Ağır konteyner yığınları aynı anda çalıştırılamaz → **Modüler Monolit**, Redis/RabbitMQ yok, DB outbox, opt-in Docker profilleri, SQLite dev fallback |
| **Disk (`C:`)** | 475.58 GB toplam / **85.43 GB boş** | Bağımlılıklar ve yerel geliştirme için yeterli |

## 3. Kurulu Araç Zinciri ve Eksikler

| Araç | Durum | Sürüm / Yol | Not |
|---|---|---|---|
| `git` | Kurulu | `2.56.1.windows.1` | Global `user.name = NeuralForge37`, `user.email` ayarlı |
| `python` | Kurulu | `3.15.2` | Aşama 2'de wheel uyumluluğu için `uv` ile **Python 3.12** venv kullanılacak |
| `uv` | Kurulu | `0.13.7` | Python 3.12 yönetimi ve hızlı kilitli paket kurulumu için ideal |
| `pip` | Kurulu | `26.2.2` | Sistem Python'u ile kurulu |
| `node` | Kurulu | `v26.13.1` | Frontend derleme için hazır |
| `npm.cmd` / `npx.cmd` | Kurulu | `11.20.0` | `.ps1` yerine `.cmd` çağrılacak |
| `code` (VS Code) | Kurulu | `1.148.0` | — |
| `WSL` | Kurulu | Mevcut | Gerekirse ileride Docker/Linux testleri için kullanılabilir |
| `docker` / `docker-compose` | **Kurulu Değil** | Yok | Konteyner dosyaları CI ve opsiyonel kurulum için hazırlanır; yerel dev Docker'sız da çalışır |
| `psql` (PostgreSQL) | **Kurulu Değil** | Yok | CI/prod birincil DB PostgreSQL 16 + pgvector; yerel dev `sqlite_dev_fallback` destekler |
| `pnpm` / `gh` | **Kurulu Değil** | Yok | Frontend `npm.cmd` ile yönetilir |
