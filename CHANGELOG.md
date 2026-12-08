# CHANGELOG.md

Bu proje [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) ve [Semantic Versioning](https://semver.org/) standartlarını izler.

---

## [0.1.0-stage1] - 2026-12-08

### Added (Aşama 1 — Architecture, Discovery & Foundation)
- Yerel Git deposu (`main` dalı) başlatıldı (uzak depo veya push yok).
- Çalışma alanı, Windows 11 donanım (8 çekirdek, 7.66 GB RAM, 85.43 GB boş disk), PowerShell (`Restricted` → `npm.cmd`) ve araç zinciri (`git`, `python 3.15.2`, `uv 0.13.7`, `node v26.13.1`, `npm.cmd 11.20.0`) keşfi tamamlandı ve [SYSTEM_DISCOVERY_REPORT.md](file:///C:/Users/Duygunur%20%C3%87ayc%C4%B1/Desktop/NEXORA/docs/architecture/SYSTEM_DISCOVERY_REPORT.md) oluşturuldu.
- Lisans, gizlilik ve ücretsiz/sandbox kota sınırları (Gemini `google-genai`, n8n SUL, Make, Zapier, WhatsApp Cloud API, Google Workspace OAuth, MCP Python SDK) doğrulandı ve belgelendi.
- 12 kök yönetişim belgesi oluşturuldu: `AGENTS.md`, `PROJECT_MASTER_PLAN.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_CONTRACTS.md`, `SECURITY_STANDARDS.md`, `TESTING_STRATEGY.md`, `MODULE_REGISTRY.md`, `INTEGRATION_STANDARDS.md`, `PROMPT_ENGINEERING_STANDARDS.md`, `DEVELOPMENT_ROADMAP.md`, `CHANGELOG.md`.
- `.gitignore`, `.env.example` ve `README.md` oluşturuldu.
- Klasör iskeleti (`docs/*`, `prompts/integration-master/`, `tests/*`, `postman/`, `backend/`, `frontend/`, `infra/`) güvenli başlangıç dosyalarıyla oluşturuldu (henüz ağır bağımlılık kurulumu yapılmadı).
