# Local Windows 11 Setup Guide (PowerShell 5.1)

This guide matches the verified hardware and shell rules for `C:\Users\Duygunur Çaycı\Desktop\NEXORA` (8 GB RAM, PowerShell 5.1 `ExecutionPolicy = Restricted`, no local Docker/PostgreSQL required).

---

## 1. Prerequisites

- `uv` (`0.13.7+`) with managed Python `3.12` (`uv --system-certs python install 3.12`)
- `Node.js` (`v26+`) using `npm.cmd` and `npx.cmd` (do **not** weaken `ExecutionPolicy`)
- Do **not** run Docker Desktop, PostgreSQL, Redis, or RabbitMQ locally on 8 GB RAM during core development.

---

## 2. Environment Configuration

Copy `.env.example` to `.env` (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Generate strong local secrets (32-byte key for `VAULT_MASTER_KEY`):

```powershell
backend\.venv\Scripts\python.exe -c "import base64, os, secrets; print('JWT:', secrets.token_urlsafe(40)); print('VAULT:', base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

---

## 3. Backend Setup & Run (SQLite Dev Fallback)

```powershell
cd backend
uv --system-certs sync --python 3.12 --extra dev
.venv\Scripts\alembic.exe upgrade head
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

---

## 4. Frontend Setup & Run

```powershell
cd frontend
$env:PATH = "C:\Program Files\nodejs;$env:PATH"
$env:NODE_OPTIONS = "--use-system-ca"
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173`. All `/api/*` requests proxy cleanly to `http://127.0.0.1:8000`.

---

## 5. Verification Commands (Run Sequentially on 8 GB RAM)

```powershell
cd backend
.venv\Scripts\python.exe -m pytest tests -v
.venv\Scripts\ruff.exe check app tests
.venv\Scripts\mypy.exe app
.venv\Scripts\bandit.exe -r app -q

cd ..\frontend
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```
