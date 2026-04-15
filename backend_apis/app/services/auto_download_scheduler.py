import asyncio
import logging
import os
import re
import smtplib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import List, Optional, Tuple

from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models.db_models import AutoDownloadConfig, AutoDownloadExecutionLog
from app.routers.reports import daily_consumption

logger = logging.getLogger(__name__)

UTC = timezone.utc
IST = timezone(timedelta(hours=5, minutes=30))
INTERVAL_HOURS = {"6h": 6, "8h": 8, "12h": 12, "24h": 24}
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Runtime schema patching should run once per process startup, not every loop.
_SCHEMA_PATCHED = False


def _resolve_scheduler_timezone() -> timezone:
    """
    Resolve scheduler wall-clock timezone.
    Supported env values:
      - SCHEDULER_TIMEZONE=UTC
      - SCHEDULER_TIMEZONE=IST (default)
    """
    raw = os.getenv("SCHEDULER_TIMEZONE", "IST").strip().upper()
    if raw == "UTC":
        return UTC
    return IST


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


SCHEDULER_TZ = _resolve_scheduler_timezone()
VERBOSE_SCHEDULER_LOGS = _env_bool("AUTO_DOWNLOAD_VERBOSE_LOGS", True)


@dataclass
class RunResult:
    status: str
    error_message: Optional[str]
    email_status: str
    file_path: Optional[str]
    ran: bool


def _set_legacy_column_defaults(db: Session) -> None:
    """
    Best-effort compatibility for installations where this table was created
    with extra NOT NULL legacy columns (e.g., report_type, output_format).
    """
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS report_type VARCHAR(64)
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ALTER COLUMN report_type SET DEFAULT 'daily_consumption'
            """
        )
    )
    db.execute(
        text(
            """
            UPDATE auto_download_execution_logs
            SET report_type = 'daily_consumption'
            WHERE report_type IS NULL
            """
        )
    )

    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS output_format VARCHAR(32)
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ALTER COLUMN output_format SET DEFAULT 'xlsx'
            """
        )
    )
    db.execute(
        text(
            """
            UPDATE auto_download_execution_logs
            SET output_format = 'xlsx'
            WHERE output_format IS NULL
            """
        )
    )

    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS run_started_at TIMESTAMP
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ALTER COLUMN run_started_at SET DEFAULT NOW()
            """
        )
    )
    db.execute(
        text(
            """
            UPDATE auto_download_execution_logs
            SET run_started_at = COALESCE(run_started_at, run_time, NOW())
            WHERE run_started_at IS NULL
            """
        )
    )


def ensure_auto_download_tables(db: Session) -> None:
    global _SCHEMA_PATCHED
    AutoDownloadConfig.__table__.create(bind=db.get_bind(), checkfirst=True)
    AutoDownloadExecutionLog.__table__.create(bind=db.get_bind(), checkfirst=True)
    if _SCHEMA_PATCHED:
        return
    # Backward-compatible schema patching for already-existing installations.
    # This feature may be introduced in environments where the table exists but
    # lacks one or more columns used by the current model.
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS run_time TIMESTAMP
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS error_message TEXT
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS email_status VARCHAR(32)
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS file_path TEXT
            """
        )
    )
    db.execute(
        text(
            """
            ALTER TABLE auto_download_execution_logs
            ADD COLUMN IF NOT EXISTS status VARCHAR(32)
            """
        )
    )
    _set_legacy_column_defaults(db)
    db.execute(
        text(
            """
            UPDATE auto_download_execution_logs
            SET run_time = NOW()
            WHERE run_time IS NULL
            """
        )
    )
    db.commit()
    _SCHEMA_PATCHED = True


def parse_email_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def validate_emails(emails: List[str]) -> None:
    bad = [e for e in emails if not EMAIL_RE.match(e)]
    if bad:
        raise ValueError(f"Invalid email(s): {', '.join(bad)}")


def resolve_interval_hours(interval_type: str, custom_interval: Optional[int]) -> int:
    normalized = (interval_type or "").strip().lower()
    if normalized in INTERVAL_HOURS:
        return INTERVAL_HOURS[normalized]
    if normalized == "custom":
        if custom_interval is None or custom_interval <= 0:
            raise ValueError("Custom interval must be a positive number of hours.")
        return int(custom_interval)
    raise ValueError("interval_type must be one of 6h, 8h, 12h, 24h, custom")


def validate_download_path(path_value: str) -> Path:
    if not path_value or not path_value.strip():
        raise ValueError("Download path is required.")
    p = Path(path_value.strip())
    if not p.is_absolute():
        raise ValueError("Download path must be an absolute path.")
    p.mkdir(parents=True, exist_ok=True)
    if not p.exists() or not p.is_dir():
        raise ValueError("Download path is invalid.")
    if not os.access(str(p), os.W_OK):
        raise ValueError("Download path is not writable.")
    return p


def _parse_hhmm(scheduled_time: str) -> Tuple[int, int]:
    try:
        hh, mm = scheduled_time.split(":")
        hour = int(hh)
        minute = int(mm)
    except Exception as exc:
        raise ValueError("scheduled_time must be HH:MM") from exc
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ValueError("scheduled_time must be HH:MM (00:00 to 23:59)")
    return hour, minute


def validate_config_payload(
    interval_type: str,
    custom_interval: Optional[int],
    scheduled_time: str,
    report_type: str,
    download_path: str,
    email_enabled: bool,
    emails: List[str],
) -> None:
    resolve_interval_hours(interval_type, custom_interval)
    _parse_hhmm(scheduled_time)
    if report_type != "daily_consumption":
        raise ValueError("Only 'daily_consumption' report type is supported.")
    validate_download_path(download_path)
    if email_enabled:
        if not emails:
            raise ValueError("At least one email is required when email is enabled.")
        validate_emails(emails)


def _scheduled_anchor(now: datetime, scheduled_time: str) -> datetime:
    hour, minute = _parse_hhmm(scheduled_time)
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def should_execute_now(config: AutoDownloadConfig, now: datetime) -> bool:
    if not config.is_enabled:
        return False
    interval_hours = resolve_interval_hours(config.interval_type, config.custom_interval)
    anchor = _scheduled_anchor(now, config.scheduled_time)
    if now < anchor:
        return False
    elapsed_hours = (now - anchor).total_seconds() / 3600
    slot_index = int(elapsed_hours // interval_hours)
    due_slot = anchor + timedelta(hours=slot_index * interval_hours)
    if now - due_slot > timedelta(minutes=5):
        return False
    if config.last_run_time and config.last_run_time >= due_slot.replace(tzinfo=None):
        return False
    return True


def _evaluate_schedule(config: AutoDownloadConfig, now: datetime) -> Tuple[bool, str, Optional[datetime]]:
    if not config.is_enabled:
        return False, "disabled", None

    interval_hours = resolve_interval_hours(config.interval_type, config.custom_interval)
    anchor = _scheduled_anchor(now, config.scheduled_time)
    if now < anchor:
        return False, f"before_anchor:{anchor.isoformat()}", None

    elapsed_hours = (now - anchor).total_seconds() / 3600
    slot_index = int(elapsed_hours // interval_hours)
    due_slot = anchor + timedelta(hours=slot_index * interval_hours)
    if now - due_slot > timedelta(minutes=5):
        return False, f"outside_due_window:due_slot={due_slot.isoformat()}", due_slot

    if config.last_run_time and config.last_run_time >= due_slot.replace(tzinfo=None):
        return False, f"already_executed:last_run_time={config.last_run_time.isoformat()}", due_slot

    return True, "due", due_slot


def _format_date_ddmmyyyy(iso_text: Optional[str]) -> str:
    if not iso_text:
        return ""
    try:
        dt = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(IST).strftime("%d/%m/%Y")
    except Exception:
        return ""


def _format_time_hms(iso_text: Optional[str]) -> str:
    if not iso_text:
        return ""
    try:
        dt = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(IST).strftime("%H:%M:%S")
    except Exception:
        return ""


def _fmt_num(value: Optional[float]) -> str:
    if value is None:
        return ""
    return f"{float(value):.2f}"


def _status_text(row: object) -> str:
    h_used = getattr(row, "h_used", None)
    if h_used is None:
        h_text = ""
    else:
        try:
            h_val = float(h_used)
            h_text = f" (H={int(h_val)})" if h_val.is_integer() else f" (H={h_val})"
        except Exception:
            h_text = f" (H={h_used})"
    if getattr(row, "missing", False):
        return f"Missing{h_text}"
    if getattr(row, "reset_detected", False):
        return f"Reset{h_text}"
    return f"OK{h_text}"


def _build_excel(rows: list, output_file: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Consumption"
    # Keep the same structure as manual "Download consumption reports (CSV)"
    # so scheduled reports are consistent with user expectations.
    headers = [
        "meter",
        "label",
        "start_date",
        "start_time",
        "start_value",
        "end_date",
        "end_time",
        "end_value",
        "daily",
        "status",
    ]
    ws.append(headers)
    if not rows:
        ws.append(["No Data Available", "", "", "", "", "", "", "", "", ""])
    else:
        for r in rows:
            ws.append(
                [
                    r.device_name,
                    r.device_label or "",
                    _format_date_ddmmyyyy(r.start_ts_iso),
                    _format_time_hms(r.start_ts_iso),
                    _fmt_num(r.start_value),
                    _format_date_ddmmyyyy(r.end_ts_iso),
                    _format_time_hms(r.end_ts_iso),
                    _fmt_num(r.end_value),
                    _fmt_num(r.daily_consumption),
                    _status_text(r),
                ]
            )
    wb.save(output_file)


def _send_email_with_attachment(
    recipients: List[str], attachment_path: Path, subject: str, body: str
) -> None:
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "587").strip())
    username = os.getenv("SMTP_USERNAME", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", username).strip()
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("1", "true", "yes")
    if not host or not from_email:
        raise ValueError("SMTP_HOST and SMTP_FROM_EMAIL/SMTP_USERNAME must be configured.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    content = attachment_path.read_bytes()
    msg.add_attachment(
        content,
        maintype="application",
        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=attachment_path.name,
    )
    with smtplib.SMTP(host, port, timeout=30) as server:
        if use_tls:
            server.starttls()
        if username and password:
            server.login(username, password)
        server.send_message(msg)


def _log_execution(
    db: Session,
    status: str,
    run_time: datetime,
    email_status: str,
    file_path: Optional[str],
    error_message: Optional[str],
) -> None:
    try:
        db.rollback()
    except Exception:
        pass
    try:
        db.add(
            AutoDownloadExecutionLog(
                status=status,
                run_time=run_time.replace(tzinfo=None),
                email_status=email_status,
                file_path=file_path,
                error_message=error_message,
            )
        )
        db.commit()
    except Exception:
        # Do not break the main test-run/download flow if history logging fails
        # on legacy schemas with unknown constraints/columns.
        logger.exception("Failed to write auto-download execution history")
        try:
            db.rollback()
        except Exception:
            pass


def run_scheduled_download_once(db: Session, force: bool = False) -> RunResult:
    ensure_auto_download_tables(db)
    config = db.query(AutoDownloadConfig).first()
    if not config:
        return RunResult(
            status="skipped",
            error_message="Configuration not set.",
            email_status="skipped",
            file_path=None,
            ran=False,
        )

    # Scheduling is based on a wall-clock timezone (default IST).
    now = datetime.now(SCHEDULER_TZ)
    emails = parse_email_list(config.email_list)
    email_enabled = bool(config.email_enabled)
    try:
        validate_config_payload(
            interval_type=config.interval_type,
            custom_interval=config.custom_interval,
            scheduled_time=config.scheduled_time,
            report_type=config.report_type,
            download_path=config.download_path,
            email_enabled=email_enabled,
            emails=emails,
        )
    except Exception as exc:
        message = str(exc)
        _log_execution(
            db,
            status="failure",
            run_time=now,
            email_status="failed" if email_enabled else "skipped",
            file_path=None,
            error_message=message,
        )
        return RunResult(
            status="failure",
            error_message=message,
            email_status="failed" if email_enabled else "skipped",
            file_path=None,
            ran=False,
        )

    should_run, reason, due_slot = _evaluate_schedule(config, now)
    if VERBOSE_SCHEDULER_LOGS:
        logger.info(
            "Auto-download scheduler tick: now=%s tz=%s enabled=%s interval_type=%s custom_interval=%s scheduled_time=%s due_slot=%s decision=%s",
            now.isoformat(),
            "UTC" if SCHEDULER_TZ is UTC else "IST",
            config.is_enabled,
            config.interval_type,
            config.custom_interval,
            config.scheduled_time,
            due_slot.isoformat() if due_slot else "-",
            reason if not force else "forced",
        )

    if not force and not should_run:
        return RunResult(
            status="skipped",
            error_message=None,
            email_status="skipped",
            file_path=None,
            ran=False,
        )

    interval_hours = resolve_interval_hours(config.interval_type, config.custom_interval)
    end_dt = now
    start_dt = end_dt - timedelta(hours=interval_hours)
    start_iso = start_dt.isoformat()
    end_iso = end_dt.isoformat()
    date_for_group = start_dt.strftime("%Y-%m-%d")

    output_dir = validate_download_path(config.download_path)
    timestamp_name = now.strftime("%Y%m%d_%H%M%S")
    output_file = output_dir / f"scheduled_daily_consumption_{timestamp_name}.xlsx"
    logger.info(
        "Auto-download run started: window_start=%s window_end=%s output=%s email_enabled=%s recipients=%d",
        start_iso,
        end_iso,
        str(output_file),
        email_enabled,
        len(emails),
    )

    try:
        rows = daily_consumption(
            date=date_for_group,
            start_iso=start_iso,
            end_iso=end_iso,
            preset_id=None,
            device_ids=None,
            key="total_consumption",
            db=db,
        )
        _build_excel(rows, output_file=output_file)
        email_status = "skipped"
        if email_enabled:
            _send_email_with_attachment(
                recipients=emails,
                attachment_path=output_file,
                subject="Scheduled Report - Daily Consumption",
                body="Please find attached the scheduled report.",
            )
            email_status = "sent"
        config.last_run_time = now.replace(tzinfo=None)
        db.add(config)
        db.commit()
        _log_execution(
            db,
            status="success",
            run_time=now,
            email_status=email_status,
            file_path=str(output_file),
            error_message=None,
        )
        logger.info(
            "Auto-download run success: file=%s email_status=%s rows=%d",
            str(output_file),
            email_status,
            len(rows),
        )
        return RunResult(
            status="success",
            error_message=None,
            email_status=email_status,
            file_path=str(output_file),
            ran=True,
        )
    except Exception as exc:
        logger.exception("Scheduled report execution failed")
        _log_execution(
            db,
            status="failure",
            run_time=now,
            email_status="failed" if email_enabled else "skipped",
            file_path=str(output_file) if output_file else None,
            error_message=str(exc),
        )
        return RunResult(
            status="failure",
            error_message=str(exc),
            email_status="failed" if email_enabled else "skipped",
            file_path=str(output_file) if output_file else None,
            ran=False,
        )


async def auto_download_loop(stop_event: asyncio.Event, interval_seconds: int = 120) -> None:
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            run_scheduled_download_once(db, force=False)
        except Exception:
            logger.exception("Auto-download scheduler loop failed")
        finally:
            db.close()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            continue
