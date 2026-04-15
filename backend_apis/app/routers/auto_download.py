from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.db_models import AutoDownloadConfig, AutoDownloadExecutionLog
from app.services.auto_download_scheduler import (
    ensure_auto_download_tables,
    parse_email_list,
    run_scheduled_download_once,
    validate_config_payload,
)

IST = timezone(timedelta(hours=5, minutes=30))

router = APIRouter(prefix="/auto-download", tags=["auto-download"])


class AutoDownloadConfigPayload(BaseModel):
    is_enabled: bool = False
    interval_type: str = Field(default="24h")
    custom_interval: Optional[int] = None
    scheduled_time: str = "06:00"
    report_type: str = "daily_consumption"
    download_path: str = ""
    email_enabled: bool = False
    email_list: str = ""


class AutoDownloadExecutionLogOut(BaseModel):
    id: int
    status: str
    run_time: Optional[datetime] = None
    run_time_display: Optional[str] = None  # IST formatted time: "DD/MM/YYYY, HH:MM:SS"
    error_message: Optional[str] = None
    email_status: Optional[str] = None
    file_path: Optional[str] = None


class AutoDownloadTestRunResponse(BaseModel):
    status: str
    message: str
    email_status: str
    file_path: Optional[str] = None


def _to_payload(row: AutoDownloadConfig) -> AutoDownloadConfigPayload:
    return AutoDownloadConfigPayload(
        is_enabled=row.is_enabled,
        interval_type=row.interval_type,
        custom_interval=row.custom_interval,
        scheduled_time=row.scheduled_time,
        report_type=row.report_type,
        download_path=row.download_path,
        email_enabled=row.email_enabled,
        email_list=row.email_list or "",
    )


@router.get("/config", response_model=AutoDownloadConfigPayload)
def get_auto_download_config(db: Session = Depends(get_db)) -> AutoDownloadConfigPayload:
    ensure_auto_download_tables(db)
    row = db.query(AutoDownloadConfig).first()
    if not row:
        row = AutoDownloadConfig()
        db.add(row)
        db.commit()
        db.refresh(row)
    return _to_payload(row)


@router.put("/config", response_model=AutoDownloadConfigPayload)
def upsert_auto_download_config(
    payload: AutoDownloadConfigPayload, db: Session = Depends(get_db)
) -> AutoDownloadConfigPayload:
    ensure_auto_download_tables(db)
    emails = parse_email_list(payload.email_list)
    try:
        validate_config_payload(
            interval_type=payload.interval_type,
            custom_interval=payload.custom_interval,
            scheduled_time=payload.scheduled_time,
            report_type=payload.report_type,
            download_path=payload.download_path,
            email_enabled=payload.email_enabled,
            emails=emails,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    row = db.query(AutoDownloadConfig).first()
    if not row:
        row = AutoDownloadConfig()
        db.add(row)
    row.is_enabled = payload.is_enabled
    row.interval_type = payload.interval_type
    row.custom_interval = payload.custom_interval
    row.scheduled_time = payload.scheduled_time
    row.report_type = payload.report_type
    row.download_path = payload.download_path.strip()
    row.email_enabled = payload.email_enabled
    row.email_list = ",".join(emails) if emails else ""
    db.commit()
    db.refresh(row)
    return _to_payload(row)


@router.post("/test-run", response_model=AutoDownloadTestRunResponse)
def test_run_auto_download(db: Session = Depends(get_db)) -> AutoDownloadTestRunResponse:
    ensure_auto_download_tables(db)
    result = run_scheduled_download_once(db, force=True)
    if result.status == "failure":
        raise HTTPException(
            status_code=500,
            detail=result.error_message or "Test run failed.",
        )
    if not result.ran:
        return AutoDownloadTestRunResponse(
            status="skipped",
            message=result.error_message or "Test run skipped.",
            email_status=result.email_status,
            file_path=result.file_path,
        )
    return AutoDownloadTestRunResponse(
        status="success",
        message="Test run completed.",
        email_status=result.email_status,
        file_path=result.file_path,
    )


def _format_run_time_display(run_time: Optional[datetime]) -> Optional[str]:
    """Convert UTC naive datetime to IST formatted string."""
    if not run_time:
        return None
    try:
        # Assume run_time is UTC if naive
        if run_time.tzinfo is None:
            run_time = run_time.replace(tzinfo=timezone.utc)
        # Convert to IST
        ist_time = run_time.astimezone(IST)
        # Format as: "DD/MM/YYYY, HH:MM:SS"
        return ist_time.strftime("%d/%m/%Y, %H:%M:%S")
    except Exception:
        return None


@router.get("/logs", response_model=List[AutoDownloadExecutionLogOut])
def get_auto_download_logs(
    limit: int = 30, db: Session = Depends(get_db)
) -> List[AutoDownloadExecutionLogOut]:
    ensure_auto_download_tables(db)
    capped = min(max(limit, 1), 200)
    rows = (
        db.query(AutoDownloadExecutionLog)
        .order_by(AutoDownloadExecutionLog.run_time.desc())
        .limit(capped)
        .all()
    )
    return [
        AutoDownloadExecutionLogOut(
            id=r.id,
            status=r.status,
            run_time=r.run_time,
            run_time_display=_format_run_time_display(r.run_time),
            error_message=r.error_message,
            email_status=r.email_status,
            file_path=r.file_path,
        )
        for r in rows
    ]
