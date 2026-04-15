from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.db import get_db
from app.models.db_models import DevicePreset


router = APIRouter(prefix="/device-presets", tags=["device-presets"])


class DevicePresetIn(BaseModel):
    name: str
    device_ids: List[str]
    keys: str
    high_digit: float | None = None


class DevicePresetOut(BaseModel):
    id: int
    name: str
    device_ids: List[str]
    keys: str
    high_digit: float | None = None

    class Config:
        from_attributes = True


@router.get("", response_model=List[DevicePresetOut])
def list_device_presets(db: Session = Depends(get_db)) -> List[DevicePresetOut]:
    try:
        db.execute(text("ALTER TABLE device_presets ADD COLUMN IF NOT EXISTS high_digit VARCHAR(64)"))
        db.commit()
    except Exception:
        db.rollback()
    presets = db.query(DevicePreset).order_by(DevicePreset.name.asc()).all()
    out: List[DevicePresetOut] = []
    for p in presets:
        ids = [x.strip() for x in (p.device_ids or "").split(",") if x.strip()]
        high_digit = None
        try:
            if p.high_digit is not None and str(p.high_digit).strip():
                high_digit = float(p.high_digit)
        except Exception:
            high_digit = None
        out.append(
            DevicePresetOut(
                id=p.id,
                name=p.name,
                device_ids=ids,
                keys=p.keys or "",
                high_digit=high_digit,
            )
        )
    return out


@router.post("", response_model=DevicePresetOut)
def create_device_preset(payload: DevicePresetIn, db: Session = Depends(get_db)) -> DevicePresetOut:
    try:
        db.execute(text("ALTER TABLE device_presets ADD COLUMN IF NOT EXISTS high_digit VARCHAR(64)"))
        db.commit()
    except Exception:
        db.rollback()
    trimmed_name = payload.name.strip()
    if not trimmed_name:
        raise HTTPException(status_code=400, detail="Preset name is required.")
    # Optional uniqueness enforcement
    existing = (
        db.query(DevicePreset)
        .filter(DevicePreset.name == trimmed_name)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="A preset with this name already exists.")

    row = DevicePreset(
        name=trimmed_name,
        device_ids=",".join(payload.device_ids),
        keys=payload.keys.strip(),
        high_digit=(
            str(float(payload.high_digit))
            if payload.high_digit is not None and payload.high_digit > 0
            else None
        ),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    ids = [x.strip() for x in (row.device_ids or "").split(",") if x.strip()]
    return DevicePresetOut(
        id=row.id,
        name=row.name,
        device_ids=ids,
        keys=row.keys or "",
        high_digit=(
            float(row.high_digit) if row.high_digit is not None and str(row.high_digit).strip() else None
        ),
    )


@router.delete("/{preset_id}", status_code=204)
def delete_device_preset(preset_id: int, db: Session = Depends(get_db)) -> None:
    row = db.query(DevicePreset).filter(DevicePreset.id == preset_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Preset not found.")
    db.delete(row)
    db.commit()

