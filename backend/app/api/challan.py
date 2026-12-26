"""Challan endpoints (list, review, PDF, settings)."""
from __future__ import annotations

import io
import zipfile

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user, require_operator
from ..models import Challan, User
from ..services import challan as challan_service
from ..services.logging_service import log_info

router = APIRouter(prefix="/api/challans", tags=["Challans"])


def _payload(c: Challan) -> dict:
    return {
        "id": c.id, "challan_no": c.challan_no, "detection_id": c.detection_id,
        "track_id": c.track_id, "vehicle_class": c.vehicle_class, "plate": c.plate,
        "vehicle_image": c.vehicle_image, "plate_image": c.plate_image,
        "evidence_image": c.evidence_image, "violation_type": c.violation_type,
        "detected_speed": c.detected_speed, "speed_limit": c.speed_limit,
        "fine_amount": c.fine_amount, "location": c.location, "source_file": c.source_file,
        "status": c.status, "issued_at": c.issued_at.isoformat() + "Z" if c.issued_at else None,
        "created_at": c.created_at.isoformat() + "Z" if c.created_at else None,
    }


@router.get("")
def list_challans(
    status: str | None = None, violation: str | None = None,
    detection_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
    _: User = Depends(get_current_user), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Challan)
    count = select(func.count(Challan.id))
    if status:
        stmt = stmt.where(Challan.status == status); count = count.where(Challan.status == status)
    if violation:
        stmt = stmt.where(Challan.violation_type == violation); count = count.where(Challan.violation_type == violation)
    if detection_id is not None:
        stmt = stmt.where(Challan.detection_id == detection_id); count = count.where(Challan.detection_id == detection_id)
    total = db.execute(count).scalar_one()
    rows = db.execute(stmt.order_by(Challan.created_at.desc()).offset(offset).limit(limit)).scalars().all()
    return {"items": [_payload(c) for c in rows], "total": int(total)}


@router.post("/{challan_id}/status")
def set_status(challan_id: int, payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    c = db.get(Challan, challan_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Challan not found")
    new = payload.get("status")
    allowed = ("Draft", "Pending Review", "Verified", "Issued", "Paid", "Unpaid", "Disputed", "Cancelled")
    if new not in allowed:
        raise HTTPException(status_code=422, detail=f"Invalid status. Allowed: {', '.join(allowed)}")
    c.status = new
    if new == "Issued":
        from ..core.database import utcnow
        c.issued_at = utcnow()
    db.commit()
    log_info("Challan status changed", challan_id=challan_id, status=new, actor=user.username)
    return _payload(c)


@router.put("/{challan_id}/plate")
def set_plate(challan_id: int, payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    c = db.get(Challan, challan_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Challan not found")
    c.plate = (payload.get("plate") or "").strip().upper()[:20]
    db.commit()
    return _payload(c)


def _safe_filename_part(value: str | None, fallback: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return fallback
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in raw)
    cleaned = "_".join(part for part in cleaned.split("_") if part)
    return cleaned[:40] or fallback


@router.get("/{challan_id}/pdf")
def pdf(challan_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    c = db.get(Challan, challan_id)
    if c is None:
        raise HTTPException(status_code=404, detail="Challan not found")
    data = challan_service.pdf_bytes(c)
    plate = (c.plate or "").strip()
    plate_part = _safe_filename_part(plate, "NoPlate") if plate.lower() not in {"unreadable", "no plate detected", ""} else _safe_filename_part(plate or "NoPlate", "NoPlate")
    filename = f"Challan_{_safe_filename_part(c.challan_no, 'Unknown')}_{plate_part}.pdf"
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename=\"{filename}\"'})


@router.get("/export.zip")
def export_zip(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    rows = db.execute(select(Challan).order_by(Challan.created_at.desc())).scalars().all()
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for c in rows:
            try:
                zf.writestr(f"{c.challan_no}.pdf", challan_service.pdf_bytes(c))
            except Exception:
                continue
    zip_buf.seek(0)
    return Response(content=zip_buf.read(), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=challans.zip"})


@router.get("/settings")
def get_settings(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    s = challan_service.get_settings(db)
    return {"speed_limit_kmh": s.speed_limit_kmh, "fines": s.fines_json or challan_service.DEFAULT_FINES}


@router.put("/settings")
def put_settings(payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    s = challan_service.get_settings(db)
    if "speed_limit_kmh" in payload:
        s.speed_limit_kmh = int(payload["speed_limit_kmh"])
    if "fines" in payload:
        s.fines_json = payload["fines"]
    db.commit()
    return {"detail": "Settings saved"}