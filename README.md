# Flow & Chiller Monitoring Platform

This repository provides an end-to-end solution for flow/chiller telemetry:

- `backend_apis/`: FastAPI service for MQTT ingestion, ThingsBoard integration, report generation, settings, and presets.
- `frontend/`: React + Vite web app for download reports, daily consumption, presets, and settings.
- `Project_TVCV_Chiller_FTO-11_Python_Code/`: legacy/alternate Python code kept for reference.

## Technology and Version Matrix

| Component | Technology | Version |
| --- | --- | --- |
| Backend runtime | Python | `3.11`, `3.12`, or `3.13` |
| Backend framework | FastAPI | `0.126.0` |
| ASGI server | Uvicorn | `0.29.0` |
| ORM/DB layer | SQLAlchemy + psycopg2-binary | `2.0.29` + `2.9.11` |
| Frontend runtime | Node.js | LTS (`18+` recommended) |
| Frontend framework | React | `18.2.0` |
| Frontend build tool | Vite | `6.4.1` |
| Frontend language | TypeScript | `5.6.0` |
| Database | PostgreSQL | 13+ recommended |
| Integrations | MQTT, ThingsBoard/Antar IoT, SMTP | configurable |

> Note: Python `3.14` is not recommended for this project because `pydantic-core` build issues may occur.

## High-Level Architecture

1. MQTT devices publish data to the broker (`MQTT_TOPIC_PATTERN`).
2. Backend parses messages and stores latest snapshot in memory.
3. Backend can optionally push live telemetry to ThingsBoard.
4. Backend downloads historical ThingsBoard data for CSV/XLSX reports.
5. Frontend consumes backend APIs for reporting, presets, and settings.
6. PostgreSQL stores persistent system settings and device presets.

## Repository Structure

- `backend_apis/README.md`: backend setup, API details, environment config.
- `frontend/README.md`: frontend setup, routes, build/deploy notes.
- `postman/`: API collections and request examples.

## Quick Start (Windows / PowerShell)

Open two terminals from project root (`flow-and-chiller`).

### 1) Start backend

```powershell
cd backend_apis
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item example.env .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify:
- API health: `http://127.0.0.1:8000/health`
- Swagger docs: `http://127.0.0.1:8000/docs`

### 2) Start frontend

```powershell
cd frontend
npm install
npm run dev
```

Open: `http://localhost:5173`

## PM2 Setup (Windows) - Frontend + Backend

Use this section on the same project in any new system.

### 1) Install prerequisites

```powershell
cd "D:\FM\Flow meter\flow-and-chiller"
npm install -g pm2
```

### 2) Prepare backend and frontend dependencies (first time only)

```powershell
cd "D:\FM\Flow meter\flow-and-chiller\backend_apis"
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item example.env .env
```

```powershell
cd "D:\FM\Flow meter\flow-and-chiller\frontend"
npm install
```

### 3) Start both apps with PM2

```powershell
cd "D:\FM\Flow meter\flow-and-chiller"
pm2 start ecosystem.config.cjs
pm2 save
pm2 status
```

### 4) Daily PM2 commands

```powershell
cd "D:\FM\Flow meter\flow-and-chiller"
pm2 status
pm2 logs
pm2 logs flow-backend
pm2 logs flow-frontend
pm2 restart flow-backend
pm2 restart flow-frontend
pm2 stop flow-backend
pm2 stop flow-frontend
pm2 delete flow-backend
pm2 delete flow-frontend
pm2 save
pm2 resurrect
```

### 5) Auto-run after restart/login

Create a `.bat` file in `shell:startup`:

```bat
@echo off
cd /d "D:\FM\Flow meter\flow-and-chiller"
pm2 resurrect
start "" "http://localhost:5173"
```

This restores both PM2 apps automatically after login.

## Environment Configuration

- Backend env template: `backend_apis/example.env`
- Backend active env file: `backend_apis/.env`
- Frontend local env override: `frontend/.env.local`

Main required backend configuration groups:
- `DB_*`: PostgreSQL connectivity
- `MQTT_*`: MQTT broker + topic settings
- `THINGSBOARD_*`: realtime push and historical download settings
- `SMTP_*`: email delivery for scheduled reports
- `SETTINGS_PIN`: optional PIN for settings page

Frontend:
- `VITE_API_BASE_URL`: backend base URL (default expected `http://127.0.0.1:8000`)

## Security and Secrets

- Do not commit real `.env` values to version control.
- Share only sanitized `.env` templates (`example.env`).
- Rotate credentials (MQTT, ThingsBoard, SMTP, DB) before production rollout.

## Testing and Quality Status

- Frontend currently has no configured lint/test pipeline (`npm run lint` is a placeholder).
- No automated backend test suite is currently documented.
- Recommended next step: add `pytest` for backend and ESLint/Vitest for frontend CI checks.

## Deployment Notes

- Run backend behind a reverse proxy (Nginx/IIS) in production.
- Use environment injection (not checked-in `.env`) for production secrets.
- Keep CORS settings aligned with deployed frontend domain.
- Use a process manager/service wrapper for backend uptime monitoring.

## Documentation Links

- Backend guide: `backend_apis/README.md`
- Frontend guide: `frontend/README.md`

