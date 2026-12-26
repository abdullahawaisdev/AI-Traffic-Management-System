"""Challan numbering, settings and PDF generation (ReportLab + QR)."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core import paths
from ..models import Challan, ChallanSetting

DEFAULT_FINES = {"overspeed": 2000, "seatbelt": 1000, "redlight": 1500}


def get_settings(db: Session) -> ChallanSetting:
    setting = db.execute(select(ChallanSetting)).scalars().first()
    if setting is None:
        setting = ChallanSetting(speed_limit_kmh=80, fines_json=dict(DEFAULT_FINES))
        db.add(setting)
        db.commit()
        db.refresh(setting)
    return setting


def next_number(db: Session, year: int) -> str:
    prefix = f"CH-{year}-"
    count = db.execute(
        select(func.count(Challan.id)).where(Challan.challan_no.like(f"{prefix}%"))
    ).scalar_one()
    return f"{prefix}{int(count) + 1:03d}"


def _normalized_plate(plate: str | None) -> str | None:
    value = str(plate or "").strip().upper()
    if not value:
        return None
    if value.lower() in {"unreadable", "no plate detected", "not detected", "low confidence", "ocr unavailable"}:
        return None
    return value


def create_draft(db: Session, detection, vehicle: dict, location: str | None, source_file: str | None,
                 *, violation_type: str = "overspeed", speed_limit: int | None = None) -> Challan | None:
    """Create a Pending Review challan only for verified evidence.

    Overspeed challans are created only when the detection pipeline marked the
    vehicle as a verified measured overspeed (speed_violation_status == Verified).
    One challan per detection + track + violation type is enforced.
    """
    setting = get_settings(db)
    year = datetime.utcnow().year
    fines = setting.fines_json or DEFAULT_FINES
    detected_speed = vehicle.get("speed_kmh")
    track_id = vehicle.get("track_id")
    speed_status = str(vehicle.get("speed_violation_status") or "").strip()

    if violation_type == "overspeed":
        # Hard gates: never challan from missing/invalid/unverified speed.
        if detected_speed is None:
            return None
        if speed_status != "Verified":
            return None
        if not bool(vehicle.get("violation")):
            return None
        if track_id is None:
            return None
        # Duplicate prevention: same vehicle track in same detection/violation.
        existing = db.execute(
            select(Challan.id).where(
                Challan.detection_id == detection.id,
                Challan.track_id == track_id,
                Challan.violation_type == violation_type,
                Challan.status.notin_(["Cancelled", "Rejected"]),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return None
    else:
        # Conservative default for other violation types.
        if track_id is not None:
            existing = db.execute(
                select(Challan.id).where(
                    Challan.detection_id == detection.id,
                    Challan.track_id == track_id,
                    Challan.violation_type == violation_type,
                    Challan.status.notin_(["Cancelled", "Rejected"]),
                )
            ).scalar_one_or_none()
            if existing is not None:
                return None

    plate = _normalized_plate(vehicle.get("plate")) or str(vehicle.get("plate") or "").strip() or None
    plate_status = str(vehicle.get("plate_status") or "").strip().lower()
    if plate_status in {"unreadable", "no plate detected", "ocr unavailable", ""} and not _normalized_plate(vehicle.get("plate")):
        plate = vehicle.get("plate") or "Unreadable"

    challan = Challan(
        challan_no=next_number(db, year),
        detection_id=detection.id,
        track_id=track_id,
        vehicle_class=vehicle.get("class"),
        plate=plate,
        vehicle_image=vehicle.get("crop"),
        plate_image=vehicle.get("crop"),
        evidence_image=detection.processed_url or detection.media_url,
        violation_type=violation_type,
        detected_speed=detected_speed,
        speed_limit=speed_limit or setting.speed_limit_kmh,
        fine_amount=int(fines.get(violation_type, fines.get("overspeed", 2000))),
        location=location,
        source_file=source_file,
        status="Pending Review",
    )
    db.add(challan)
    db.flush()
    return challan


def _local_path(url: str | None) -> Path | None:
    if not url:
        return None
    marker = "/media/uploads/"
    if marker in url:
        rel = url.split(marker, 1)[1]
        candidate = paths.UPLOAD_DIR / rel
        return candidate if candidate.exists() else None
    return None


def _fmt_pkr(amount) -> str:
    try:
        return f"Rs. {int(round(float(amount or 0))):,}"
    except Exception:
        return "Rs. 0"


def _display_plate(challan: Challan) -> str:
    plate = (challan.plate or "").strip()
    if not plate:
        return "Not detected"
    lower = plate.lower()
    if lower in {"unreadable", "no plate detected", "not detected", "low confidence"}:
        return "Unreadable" if "unreadable" in lower else "Not detected"
    return plate


def _violation_reason(challan: Challan) -> str:
    vtype = (challan.violation_type or "violation").replace("_", " ").strip().title() or "Violation"
    speed = challan.detected_speed
    limit = challan.speed_limit
    if (challan.violation_type or "").lower() == "overspeed" and speed is not None and limit:
        over = max(0, float(speed) - float(limit))
        return f"Overspeeding: vehicle was measured at {speed:.0f} km/h in a {int(limit)} km/h zone ({over:.0f} km/h over the limit)."
    if (challan.violation_type or "").lower() == "red_light":
        return "Red light: the vehicle was recorded crossing during a red-light phase (review evidence before issuing)."
    if (challan.violation_type or "").lower() == "helmet":
        return "Helmet violation: rider helmet not detected in the available evidence (review before issuing)."
    if (challan.violation_type or "").lower() == "seatbelt":
        return "Seatbelt violation: seatbelt not detected in the available evidence (review before issuing)."
    if (challan.violation_type or "").lower() == "wrong_way":
        return "Wrong-way driving: vehicle movement was recorded against the configured allowed direction (review before issuing)."
    detail = f" detected speed {speed:.0f} km/h" if speed is not None else ""
    lim = f", limit {int(limit)} km/h" if limit else ""
    return f"{vtype}:{detail}{lim}." if (detail or lim) else f"{vtype} (review evidence before issuing)."


def pdf_bytes(challan: Challan) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader

    buffer = io.BytesIO()
    width, height = A4
    c = canvas.Canvas(buffer, pagesize=A4)
    generated = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")

    # Header
    c.setFillColorRGB(0.11, 0.17, 0.29)
    c.rect(0, height - 40 * mm, width, 40 * mm, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(18 * mm, height - 17 * mm, "TRAFFIC CHALLAN")
    c.setFont("Helvetica", 9)
    c.drawString(18 * mm, height - 24 * mm, "AITMS - AI-Based Traffic Management System")
    c.setFont("Helvetica-Oblique", 8)
    c.drawString(18 * mm, height - 31 * mm, "System-generated prototype document - verify before issuing.")

    # QR (challan number only) if qrcode is available
    try:
        import qrcode  # type: ignore

        qr = qrcode.make(challan.challan_no or "-")
        qr_buf = io.BytesIO()
        qr.save(qr_buf, format="PNG")
        qr_buf.seek(0)
        c.drawImage(ImageReader(qr_buf), width - 34 * mm, height - 36 * mm, 24 * mm, 24 * mm, mask="auto")
        c.setFont("Helvetica", 6)
        c.setFillColorRGB(1, 1, 1)
        c.drawCentredString(width - 22 * mm, height - 38 * mm, "Challan No.")
    except Exception:
        pass

    # Fields
    c.setFillColorRGB(0, 0, 0)
    y = height - 52 * mm
    rows = [
        ("Challan No:", challan.challan_no or "-"),
        ("Status:", challan.status or "-"),
        ("Date/Time:", challan.created_at.strftime("%Y-%m-%d %H:%M:%S") if challan.created_at else "-"),
        ("Location:", challan.location or "Not set"),
        ("Vehicle type:", (challan.vehicle_class or "-").title()),
        ("Number plate:", _display_plate(challan)),
        ("Violation:", (challan.violation_type or "-").replace("_", " ").title()),
        ("Detected speed:", f"{float(challan.detected_speed):.0f} km/h" if challan.detected_speed is not None else "-"),
        ("Speed limit:", f"{int(challan.speed_limit)} km/h" if challan.speed_limit is not None else "-"),
        ("Excess speed:", f"{max(0, float(challan.detected_speed) - float(challan.speed_limit)):.0f} km/h" if (challan.detected_speed is not None and challan.speed_limit is not None) else "-"),
        ("Fine (PKR):", _fmt_pkr(challan.fine_amount)),
        ("Source file:", challan.source_file or "-"),
    ]
    for label, value in rows:
        c.setFont("Helvetica-Bold", 9)
        c.drawString(18 * mm, y, label)
        c.setFont("Helvetica", 9)
        c.drawString(62 * mm, y, str(value))
        y -= 7 * mm

    # Reason
    c.setFont("Helvetica-Bold", 9)
    c.drawString(18 * mm, y, "Reason:")
    c.setFont("Helvetica", 9)
    reason = _violation_reason(challan)
    max_chars = 92
    reason_lines = [reason[i:i + max_chars] for i in range(0, len(reason), max_chars)] or ["-"]
    for line in reason_lines[:3]:
        c.drawString(62 * mm, y, line)
        y -= 6 * mm
    y -= 2 * mm

    # Images
    img_y = y - 34 * mm
    for idx, (key, label) in enumerate((("vehicle_image", "Vehicle photo"), ("plate_image", "Plate crop"))):
        x = 18 * mm + idx * 60 * mm
        path = _local_path(getattr(challan, key, None))
        c.setStrokeColorRGB(0.8, 0.84, 0.9)
        c.rect(x, img_y, 52 * mm, 30 * mm, fill=0, stroke=1)
        drawn = False
        if path:
            try:
                c.drawImage(ImageReader(str(path)), x + 0.5 * mm, img_y + 0.5 * mm, 51 * mm, 29 * mm, preserveAspectRatio=True, anchor="c", mask="auto")
                drawn = True
            except Exception:
                drawn = False
        if not drawn:
            c.setFillColorRGB(0.45, 0.5, 0.58)
            c.setFont("Helvetica", 8)
            c.drawCentredString(x + 26 * mm, img_y + 14 * mm, "Photo not available")
            c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica", 8)
        c.setFillColorRGB(0.2, 0.25, 0.33)
        c.drawString(x, img_y - 4 * mm, label)
        c.setFillColorRGB(0, 0, 0)

    c.setStrokeColorRGB(0.85, 0.88, 0.92)
    c.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)
    c.setFont("Helvetica-Oblique", 7.5)
    c.setFillColorRGB(0.3, 0.35, 0.42)
    c.drawString(18 * mm, 11 * mm, "System-generated prototype document - verify before issuing.")
    c.drawRightString(width - 18 * mm, 11 * mm, f"Generated: {generated} | Page 1/1")
    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.read()


__all__ = ["get_settings", "next_number", "create_draft", "pdf_bytes", "DEFAULT_FINES"]