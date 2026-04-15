# Backend APIs - Flow & Chiller

This backend service handles telemetry ingestion, processing, persistence, and report generation for the Flow & Chiller platform.

## Core Capabilities

- Subscribe to MQTT topics and maintain latest gateway/meter snapshot
- Push realtime telemetry to ThingsBoard/Antar IoT (optional)
- Download historical telemetry from ThingsBoard and generate reports
- Persist system settings and device presets in PostgreSQL
- Support auto-download schedules and email delivery via SMTP

## Technology Stack

- Python `3.11` / `3.12` / `3.13` (recommended)
- FastAPI `0.126.0`
- Uvicorn `0.29.0`
- Pydantic `2.11.0`
- SQLAlchemy `2.0.29`
- psycopg2-binary `2.9.11`
- paho-mqtt `1.6.1`
- httpx `0.27.2`
- python-dotenv `1.0.1`
- openpyxl `3.1.5`

> Python `3.14` may fail while building `pydantic-core`; use `3.11-3.13`.

## Project Structure

- `app/main.py`: FastAPI entrypoint and startup lifecycle
- `app/api/v1/api.py`: API router aggregation
- `app/core/settings.py`: settings loader (DB-first with env fallback)
- `app/core/logging.py`: logging setup
- `app/routers/`: route handlers (`download`, `reports`, `settings`, `presets`, etc.)
- `app/services/`: service layer for ThingsBoard, parsing, formatting
- `app/mqtt/`: MQTT client lifecycle and in-memory data store
- `app/models/`: Pydantic and SQLAlchemy models
- `app/db.py`: DB engine/session configuration

## Runtime Requirements

- PostgreSQL instance (for `system_settings` and `device_presets`)
- MQTT broker
- ThingsBoard/Antar IoT access (if push/download features are enabled)
- SMTP service (if scheduled email reports are enabled)

## Installation

```powershell
cd backend_apis
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item example.env .env
```

## Database Setup (First Time)

1) Create database in PostgreSQL (default name expected: `tb_setup_db`).
2) Configure DB env values in `backend_apis/.env`.
3) Create tables:

```powershell
python -c "from app.db import Base, engine; import app.models.db_models; Base.metadata.create_all(bind=engine)"
```

This initializes required tables including:
- `system_settings`
- `device_presets`

## Run Backend

```powershell
cd backend_apis
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify:
- Health: `http://127.0.0.1:8000/health`
- Swagger/OpenAPI: `http://127.0.0.1:8000/docs`

## Run Backend with PM2 (Windows)

From project root (`flow-and-chiller`):

```powershell
cd "D:\FM\Flow meter\flow-and-chiller"
pm2 start ecosystem.config.cjs --only flow-backend
pm2 save
pm2 status
```

Useful backend PM2 commands:

```powershell
pm2 logs flow-backend
pm2 restart flow-backend
pm2 stop flow-backend
pm2 delete flow-backend
```

## Configuration and Environment Variables

Primary file: `backend_apis/.env`  
Template: `backend_apis/example.env`

### App

- `APP_NAME`
- `APP_LOG_LEVEL`
- `SETTINGS_PIN`

### Database

- `DB_USER`
- `DB_PASSWORD`
- `DB_HOST`
- `DB_PORT`
- `DB_NAME`

### MQTT

- `MQTT_HOST`
- `MQTT_PORT`
- `MQTT_USERNAME`
- `MQTT_PASSWORD`
- `MQTT_CLIENT_ID_PREFIX`
- `MQTT_KEEPALIVE`
- `MQTT_TOPIC_PATTERN`
- `MQTT_QOS`

### ThingsBoard Realtime Push

- `THINGSBOARD_BASE_URL`
- `ENABLE_TELEMETRY_PUSH`
- `ENABLE_AUTO_TELEMETRY_PUSH`
- `TELEMETRY_TIMEOUT_SECONDS`
- `THINGSBOARD_DEVICE_TOKEN`
- `THINGSBOARD_TOKEN_FROM_TOPIC_REGEX`
- `ONE_DEVICE_PER_METER`
- `TELEMETRY_PUSH_INTERVAL_SECONDS`

### Inactivity and Scheduler

- `TELEMETRY_INACTIVITY_TIMEOUT_SECONDS`
- `SCHEDULER_TIMEZONE`
- `AUTO_DOWNLOAD_VERBOSE_LOGS`

### ThingsBoard Download / Reporting

- `THINGSBOARD_USERNAME`
- `THINGSBOARD_PASSWORD`
- `THINGSBOARD_DEVICE_ID`
- `THINGSBOARD_DEVICE_IDS`
- `THINGSBOARD_DOWNLOAD_TIMEOUT_SECONDS`

### SMTP (scheduled report emails)

- `SMTP_HOST`
- `SMTP_PORT`
- `SMTP_USERNAME`
- `SMTP_PASSWORD`
- `SMTP_FROM_EMAIL`
- `SMTP_USE_TLS`

## Configuration Precedence

The backend resolves settings in this order:

1. Values saved in PostgreSQL (`system_settings`)
2. Environment variables from `.env`

This allows runtime changes from the Settings UI without redeploying.

## API Overview

### System
- `GET /health`
- `GET /latest-data`

### Settings
- `GET /settings`
- `PUT /settings`
- `POST /settings/verify-pin`

### Device Presets
- `GET /device-presets`
- `POST /device-presets`
- `DELETE /device-presets/{id}`

### Reports
- `GET /reports/daily-consumption`
- `GET /reports/daily-consumption-csv`

### Download
- `GET /download/thingsboard`

## Data and Report Logic

- MQTT payloads are parsed and normalized into latest in-memory snapshot.
- Daily consumption report formula:
  - `daily_consumption = last_value_in_day - first_value_in_day`
- Report timestamps for user-facing CSV output are converted to IST (`UTC+05:30`) using fixed offset logic for Windows compatibility.

## Testing and Quality

- No automated test suite is currently configured in this backend.
- Recommended improvements:
  - Add `pytest` for API/service unit tests
  - Add integration tests for report generation and settings persistence
  - Add CI pipeline for lint/test checks

## Security Notes

- Never commit real credentials in `.env`.
- Keep production secrets in secure secret stores / deployment environment settings.
- Restrict database and broker access to trusted networks.
- Keep `SETTINGS_PIN` strong if enabled.

## Troubleshooting

### Dependency errors

Recreate virtual environment and reinstall:

```powershell
cd backend_apis
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Database connection failures

- Verify `DB_*` values in `.env`.
- Ensure PostgreSQL server is running and reachable.

### Telemetry/report download issues

- Validate ThingsBoard credentials and device UUIDs.
- Confirm network route to `THINGSBOARD_BASE_URL`.

