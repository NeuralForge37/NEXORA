# Altyapı ve Dağıtım (`infra/`)

Bu dizin NEXORA'nın üretim/CI konteyner ve çok profilli Compose tanımlarını içerir:

- [`backend.Dockerfile`](./backend.Dockerfile) — Çok aşamalı Python 3.12 (`uv`), root olmayan `nexora` kullanıcısı ve `/api/v1/health/live` sağlık denetimi.
- [`frontend.Dockerfile`](./frontend.Dockerfile) — Çok aşamalı Node 22 Vite derlemesi + yetkisiz `nginx-unprivileged` sunucusu.
- [`docker-compose.yml`](./docker-compose.yml) — İsteğe bağlı profiller:
  - `core`: PostgreSQL 16 + `pgvector`, Backend API (`:8000`), Frontend SPA (`:8080`).
  - `scaling`: Çoklu worker hız sınırlaması için isteğe bağlı Redis 7.
  - `automation`: n8n SUL uyumlu isteğe bağlı harici n8n servisi.

> **Donanım & Doğrulama Notu:** Yerel 8 GB RAM Windows geliştirme makinesinde Docker Desktop kurulu olmadığı için konteyner çalıştırma yerelde `NOT_TESTED` durumundadır; Compose doğrulaması, Docker imaj derlemesi ve PostgreSQL 16 + `pgvector` testleri `.github/workflows/ci.yml` içinde tanımlanmıştır.
