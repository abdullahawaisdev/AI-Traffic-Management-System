"""Traffic monitoring, vehicle detection and density endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta
import base64
import json
import uuid
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..ai import vehicle_detection
from ..ai.traffic_analysis import analyse_counts, classify_density, density_overview, record_traffic
from ..core.config import settings
from ..core.database import get_db
from ..core.deps import get_current_user, require_admin, require_operator
from ..core import paths
from ..models import CameraPreset, Intersection, SignalRecommendation, TrafficRecord, User, VehicleDetection
from ..schemas.traffic import AnalyzeIn, DetectionOut, DensityOut, TrafficRecordOut
from ..services import webster
from ..services import challan as challan_service
from ..services import detection_runner
from ..services.logging_service import log_error, log_info
from ..services.serializers import detection_payload, traffic_record_payload
from ..utils.settings_store import density_thresholds

router = APIRouter(prefix="/api/traffic", tags=["Traffic"])

def _safe_upload_path(url_or_path: str | None) -> Path | None:
    if not url_or_path:
        return None
    marker = "/media/uploads/"
    raw = url_or_path
    if marker in raw:
        raw = raw.split(marker, 1)[1]
    raw = raw.replace("\\", "/").lstrip("/")
    if not raw or ".." in Path(raw).parts:
        return None
    base = paths.UPLOAD_DIR.resolve()
    candidate = (base / raw).resolve()
    if base not in candidate.parents and candidate != base:
        return None
    return candidate if candidate.exists() and candidate.is_file() else None

def _media_response(path: Path) -> FileResponse:
    # Do not expose physical path; FileResponse handles headers safely.
    return FileResponse(path, filename=path.name)



@router.get("/model-status")
def model_status(_: User = Depends(get_current_user)) -> dict:
    out = vehicle_detection.model_status()
    out["helmet_model"] = vehicle_detection.helmet_model_status()
    try:
        from ..ai import seatbelt as seatbelt_ai
        out["seatbelt_model"] = seatbelt_ai.model_status()
    except Exception:
        out["seatbelt_model"] = {"available": False, "note": "seatbelt status unavailable"}
    return out


@router.get("/detection-progress")
def detection_progress(key: str = Query(..., min_length=8, max_length=200), _: User = Depends(get_current_user)) -> dict:
    """Poll worker progress written to a temp file by the detection runner/worker."""
    if "/" in key or "\\" in key or ".." in key:
        raise HTTPException(status_code=422, detail="Invalid progress key")
    return detection_runner.read_progress(key)


def _parse_detection_form(
    *,
    file,
    data: bytes,
    intersection_id,
    road_name,
    road_type,
    save_traffic_record,
    confidence,
    scene_type,
    video_source,
    zones,
    accuracy,
    lanes,
    phase_mode,
    calibration,
    speed_limit,
    seatbelt,
    db: Session,
):
    if not file.filename:
        raise HTTPException(status_code=422, detail="No file was supplied")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in vehicle_detection.IMAGE_SUFFIXES | vehicle_detection.VIDEO_SUFFIXES:
        raise HTTPException(status_code=422, detail="Unsupported media type. Upload an image or video.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"The file exceeds the {settings.max_upload_mb} MB upload limit")
    if len(data) == 0:
        raise HTTPException(status_code=422, detail="The uploaded file is empty")
    if scene_type not in ("intersection", "highway"):
        scene_type = "intersection"
    if video_source not in ("real", "animated"):
        video_source = "real"
    try:
        zone_list = json.loads(zones) if zones else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Zones must be valid JSON")
    try:
        calib = json.loads(calibration) if calibration else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Calibration must be valid JSON")
    if intersection_id is not None and db.get(Intersection, intersection_id) is None:
        raise HTTPException(status_code=422, detail="The selected intersection does not exist")
    kind = "image" if suffix in vehicle_detection.IMAGE_SUFFIXES else "video"
    options = dict(
        confidence=confidence, scene_type=scene_type, video_source=video_source,
        zones=zone_list, calibration=calib, speed_limit=speed_limit, seatbelt=seatbelt,
    )
    meta = {
        "intersection_id": intersection_id,
        "road_name": road_name,
        "road_type": road_type,
        "save_traffic_record": bool(save_traffic_record),
        "accuracy": accuracy,
        "lanes": lanes,
        "phase_mode": phase_mode,
        "calibration": calib,
        "speed_limit": speed_limit,
        "scene_type": scene_type,
        "video_source": video_source,
        "original_filename": file.filename,
    }
    return kind, options, meta


def _finalize_detection_summary(summary_dict: dict, meta: dict, *, db: Session, user: User) -> dict:
    from types import SimpleNamespace
    summary = SimpleNamespace(**summary_dict)
    accuracy = meta.get("accuracy")
    lanes = meta.get("lanes")
    phase_mode = meta.get("phase_mode") or "one_at_a_time"
    intersection_id = meta.get("intersection_id")
    road_name = meta.get("road_name")
    road_type = meta.get("road_type") or "arterial"
    save_traffic_record_flag = bool(meta.get("save_traffic_record", True))
    calib = meta.get("calibration")
    speed_limit = meta.get("speed_limit", 80)
    scene_type = meta.get("scene_type") or "intersection"
    video_source = meta.get("video_source") or "real"

    accuracy_json = None
    if accuracy:
        try:
            manual = json.loads(accuracy)
            detected = {"total": summary.total_vehicles, "car": summary.car_count,
                        "motorcycle": summary.motorcycle_count, "bus": summary.bus_count,
                        "truck": summary.truck_count, "other": summary.other_count}
            keys = [k for k in ("total", "car", "motorcycle", "bus", "truck", "other") if k in manual]
            errors = {k: (abs(float(manual[k]) - detected.get(k, 0)) / float(manual[k]) * 100.0) if float(manual[k]) else 0.0 for k in keys}
            accuracy_json = {"manual": manual, "detected": detected, "error_percent": {k: round(v, 1) for k, v in errors.items()}}
        except ValueError:
            raise HTTPException(status_code=422, detail="Accuracy must be valid JSON")

    thresholds = density_thresholds(db)
    density = classify_density(summary.total_vehicles, thresholds)

    signal_plan = None
    duration_s = (summary.overall or {}).get("duration_s") or 0.0
    lanes_map = {}
    if lanes:
        try:
            lanes_map = {k: int(v) for k, v in json.loads(lanes).items()}
        except ValueError:
            lanes_map = {}
    if scene_type == "intersection" and summary.zones_report and duration_s > 0:
        roads = []
        for zone in summary.zones_report:
            name = zone.get("name")
            pcu_h = webster.pcu(zone.get("class_breakdown", {})) / (duration_s / 3600.0)
            ln = int(lanes_map.get(name, 2))
            vc = webster.degree(pcu_h, ln)
            level = webster.density_level(vc)
            zone["flow_pcu_h"] = round(pcu_h, 1)
            zone["lanes"] = ln
            zone["vc"] = round(vc, 3)
            zone["density"] = level
            zone["density_color"] = webster.density_color(vc)
            roads.append({"name": name, "flow_pcu_h": pcu_h})
        plan = webster.recommend(roads, lanes_map, mode=phase_mode)
        signal_plan = {
            "cycle_length": plan.cycle_length, "y_sum": plan.y_sum,
            "oversaturated": plan.oversaturated, "mode": plan.mode,
            "phases": [vars(p) for p in plan.phases], "notes": plan.notes,
            "recommendation_only": True,
            "label": "Recommendation only — no hardware control.",
        }

    detection = VehicleDetection(
        source_type=summary.source_type, original_filename=summary.original_filename,
        stored_path=summary.stored_path, processed_path=summary.processed_path,
        media_url=summary.media_url, processed_url=summary.processed_url, model_name=summary.model_name,
        total_vehicles=summary.total_vehicles, car_count=summary.car_count,
        motorcycle_count=summary.motorcycle_count, bus_count=summary.bus_count,
        truck_count=summary.truck_count, other_count=summary.other_count,
        avg_confidence=summary.avg_confidence, processing_ms=summary.processing_ms,
        frames_processed=summary.frames_processed, density_level=density, intersection_id=intersection_id,
        status="completed", notes=summary.notes, scene_type=scene_type, video_source=video_source,
        reliability=summary.reliability, accuracy_json=accuracy_json,
        result_json={
            "detections": summary.detections, "width": summary.width, "height": summary.height,
            "media_url": summary.media_url, "processed_url": summary.processed_url,
            "zones_report": summary.zones_report, "overall": summary.overall,
            "tracks": summary.tracks, "reliability_note": summary.reliability_note,
            "signal_plan": signal_plan, "vehicles": summary.tracks,
            "speed_limit": speed_limit, "calibration": calib,
        },
    )
    db.add(detection)
    db.flush()

    if signal_plan:
        db.add(SignalRecommendation(
            detection_id=detection.id, intersection_id=intersection_id, scene_type=scene_type,
            mode=signal_plan["mode"], cycle_length=signal_plan["cycle_length"],
            y_sum=signal_plan["y_sum"], oversaturated=signal_plan["oversaturated"],
            plan_json=signal_plan["phases"], notes="; ".join(signal_plan["notes"]),
        ))

    location = road_name
    if not location and intersection_id:
        inter = db.get(Intersection, intersection_id)
        location = inter.name if inter else None
    for vehicle in (summary.tracks or []):
        if (
            vehicle.get("violation") is True
            and vehicle.get("speed_violation_status") == "Verified"
            and vehicle.get("speed_kmh") is not None
            and vehicle.get("track_id") is not None
        ):
            challan_service.create_draft(
                db,
                detection,
                vehicle,
                location,
                summary.original_filename,
                violation_type="overspeed",
                speed_limit=speed_limit,
            )

    if save_traffic_record_flag:
        record_traffic(
            db, total=summary.total_vehicles, cars=summary.car_count,
            motorcycles=summary.motorcycle_count, buses=summary.bus_count, trucks=summary.truck_count,
            intersection_id=intersection_id, road_name=road_name, road_type=road_type,
            source_type="detection", detection_id=detection.id,
            notes=f"Measured unique vehicles from uploaded {summary.source_type} '{summary.original_filename}'.",
            thresholds=thresholds,
        )
    db.commit()
    db.refresh(detection)
    log_info("Vehicle detection completed", filename=summary.original_filename, vehicles=summary.total_vehicles,
             density=density, reliability=summary.reliability, actor=user.username)
    return detection_payload(detection)


@router.get("/media/{detection_id}/{kind}")
def detection_media(
    detection_id: int,
    kind: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Authenticated access to detection media (Bearer header only)."""
    _ = user
    detection = db.get(VehicleDetection, detection_id)
    if detection is None:
        raise HTTPException(status_code=404, detail="Detection not found")
    mapping = {
        "original": detection.media_url or detection.stored_path,
        "processed": detection.processed_url or detection.processed_path,
    }
    if kind not in mapping:
        raise HTTPException(status_code=404, detail="Media not found")
    path = _safe_upload_path(mapping.get(kind))
    if path is None:
        raise HTTPException(status_code=404, detail="Media not found")
    return _media_response(path)


@router.get("/intersections")
def list_intersections(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Read-only intersection list (used by the Vehicle Detection dropdown)."""
    rows = db.execute(select(Intersection).order_by(Intersection.name)).scalars().all()
    return [{"id": row.id, "name": row.name} for row in rows]


@router.post("/upload/start")
async def upload_media_start(
    file: UploadFile = File(...),
    intersection_id: int | None = Form(default=None),
    road_name: str | None = Form(default=None),
    road_type: str = Form(default="arterial"),
    save_traffic_record: bool = Form(default=True),
    confidence: float | None = Form(default=None),
    scene_type: str = Form(default="intersection"),
    video_source: str = Form(default="real"),
    zones: str | None = Form(default=None),
    accuracy: str | None = Form(default=None),
    lanes: str | None = Form(default=None),
    phase_mode: str = Form(default="one_at_a_time"),
    calibration: str | None = Form(default=None),
    speed_limit: int = Form(default=80),
    seatbelt: bool = Form(default=False),
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    kind, options, meta = _parse_detection_form(
        file=file, data=data, intersection_id=intersection_id, road_name=road_name, road_type=road_type,
        save_traffic_record=save_traffic_record, confidence=confidence, scene_type=scene_type, video_source=video_source,
        zones=zones, accuracy=accuracy, lanes=lanes, phase_mode=phase_mode, calibration=calibration,
        speed_limit=speed_limit, seatbelt=seatbelt, db=db,
    )
    job = detection_runner.start(kind, data, file.filename, options, meta=meta)
    job["kind"] = kind
    return job


@router.post("/upload/finalize", response_model=DetectionOut, status_code=201)
async def upload_media_finalize(
    payload: dict,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    meta_key = str((payload or {}).get("meta_key") or "")
    try:
        summary_dict = detection_runner.finalize(meta_key)
    except vehicle_detection.DetectionError as exc:
        log_error("Vehicle detection failed", reason=str(exc))
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        log_error("Vehicle detection crashed", reason=str(exc), traceback=tb)
        raise HTTPException(status_code=500, detail=f"Detection failed: {exc}") from exc

    meta = summary_dict.pop("_meta", {}) or {}
    progress_key = summary_dict.pop("_progress_key", None)
    summary_dict.pop("_job_id", None)
    try:
        result = _finalize_detection_summary(summary_dict, meta, db=db, user=user)
    finally:
        if progress_key:
            detection_runner.cleanup_progress(progress_key)
    return result


@router.post("/upload", response_model=DetectionOut, status_code=201)
async def upload_media(
    file: UploadFile = File(...),
    intersection_id: int | None = Form(default=None),
    road_name: str | None = Form(default=None),
    road_type: str = Form(default="arterial"),
    save_traffic_record: bool = Form(default=True),
    confidence: float | None = Form(default=None),
    scene_type: str = Form(default="intersection"),
    video_source: str = Form(default="real"),
    zones: str | None = Form(default=None),
    accuracy: str | None = Form(default=None),
    lanes: str | None = Form(default=None),
    phase_mode: str = Form(default="one_at_a_time"),
    calibration: str | None = Form(default=None),
    speed_limit: int = Form(default=80),
    seatbelt: bool = Form(default=False),
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    data = await file.read()
    kind, options, meta = _parse_detection_form(
        file=file, data=data, intersection_id=intersection_id, road_name=road_name, road_type=road_type,
        save_traffic_record=save_traffic_record, confidence=confidence, scene_type=scene_type, video_source=video_source,
        zones=zones, accuracy=accuracy, lanes=lanes, phase_mode=phase_mode, calibration=calibration,
        speed_limit=speed_limit, seatbelt=seatbelt, db=db,
    )
    try:
        summary_dict = await run_in_threadpool(detection_runner.run, kind, data, file.filename, options)
    except vehicle_detection.DetectionError as exc:
        log_error("Vehicle detection failed", filename=file.filename, reason=str(exc))
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        log_error("Vehicle detection crashed", filename=file.filename, reason=str(exc), traceback=tb)
        raise HTTPException(status_code=500, detail=f"Detection failed: {exc}") from exc

    # blocking path used by legacy callers; summary contains no _meta, so use request meta
    summary_dict.pop("_progress_key", None)
    summary_dict.pop("_job_id", None)
    summary_dict.pop("_meta", None)
    return _finalize_detection_summary(summary_dict, meta, db=db, user=user)


@router.post("/analyze", response_model=TrafficRecordOut, status_code=201)
def analyze_counts(
    payload: AnalyzeIn,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    if payload.intersection_id is not None:
        intersection = db.get(Intersection, payload.intersection_id)
        if intersection is None:
            raise HTTPException(status_code=422, detail="The selected intersection does not exist")
    declared = payload.car_count + payload.motorcycle_count + payload.bus_count + payload.truck_count
    if declared > payload.vehicle_count:
        raise HTTPException(
            status_code=422,
            detail="The category counts cannot exceed the total vehicle count",
        )
    thresholds = density_thresholds(db)
    record = record_traffic(
        db,
        total=payload.vehicle_count,
        cars=payload.car_count,
        motorcycles=payload.motorcycle_count,
        buses=payload.bus_count,
        trucks=payload.truck_count,
        intersection_id=payload.intersection_id,
        road_name=payload.road_name,
        road_type=payload.road_type,
        source_type="manual",
        notes=payload.notes or "Manually entered observation.",
        recorded_at=payload.recorded_at,
        thresholds=thresholds,
    )
    db.commit()
    db.refresh(record)
    name = None
    if record.intersection_id:
        intersection = db.get(Intersection, record.intersection_id)
        name = intersection.name if intersection else None
    log_info(
        "Traffic observation saved",
        vehicles=record.vehicle_count,
        density=record.density_level,
        actor=user.username,
    )
    return traffic_record_payload(record, name)


@router.get("/records")
def list_records(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    intersection_id: int | None = None,
    density: str | None = None,
    source_type: str | None = None,
    simulated: bool | None = None,
    days: int | None = Query(default=None, ge=1, le=365),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(TrafficRecord)
    count_stmt = select(func.count(TrafficRecord.id))
    conditions = []
    if intersection_id is not None:
        conditions.append(TrafficRecord.intersection_id == intersection_id)
    if density:
        conditions.append(TrafficRecord.density_level == density)
    if source_type:
        conditions.append(TrafficRecord.source_type == source_type)
    if simulated is not None:
        conditions.append(TrafficRecord.is_simulated.is_(simulated))
    if days:
        conditions.append(TrafficRecord.recorded_at >= datetime.now() - timedelta(days=days))
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(
        stmt.order_by(TrafficRecord.recorded_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    names = {item.id: item.name for item in db.execute(select(Intersection)).scalars().all()}
    return {
        "items": [
            traffic_record_payload(row, names.get(row.intersection_id)) for row in rows
        ],
        "total": int(total),
        "limit": limit,
        "offset": offset,
    }


@router.get("/records/series")
def record_series(
    hours: int = Query(default=24, ge=1, le=720),
    intersection_id: int | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    since = datetime.now() - timedelta(hours=hours)
    stmt = select(TrafficRecord).where(TrafficRecord.recorded_at >= since)
    if intersection_id is not None:
        stmt = stmt.where(TrafficRecord.intersection_id == intersection_id)
    rows = db.execute(stmt.order_by(TrafficRecord.recorded_at)).scalars().all()
    buckets: dict[str, dict] = {}
    for row in rows:
        key = row.recorded_at.strftime("%Y-%m-%d %H:00")
        bucket = buckets.setdefault(
            key, {"timestamp": key, "vehicles": 0, "records": 0, "simulated": 0, "measured": 0}
        )
        bucket["vehicles"] += row.vehicle_count
        bucket["records"] += 1
        if row.is_simulated:
            bucket["simulated"] += 1
        else:
            bucket["measured"] += 1
    points = []
    for bucket in buckets.values():
        points.append(
            {
                **bucket,
                "average": round(bucket["vehicles"] / bucket["records"], 2) if bucket["records"] else 0,
            }
        )
    return {"points": points, "hours": hours, "data_source_note": "Bucket may combine measured and simulated records."}


@router.get("/density", response_model=DensityOut)
def density(
    _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    return density_overview(db, density_thresholds(db))


@router.get("/detections")
def list_detections(
    limit: int = Query(default=25, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    source_type: str | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(VehicleDetection)
    count_stmt = select(func.count(VehicleDetection.id))
    if source_type:
        stmt = stmt.where(VehicleDetection.source_type == source_type)
        count_stmt = count_stmt.where(VehicleDetection.source_type == source_type)
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(
        stmt.order_by(VehicleDetection.created_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return {
        "items": [detection_payload(row, include_detections=False) for row in rows],
        "total": int(total),
    }


@router.get("/detections/{detection_id}", response_model=DetectionOut)
def get_detection(
    detection_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    detection = db.get(VehicleDetection, detection_id)
    if detection is None:
        raise HTTPException(status_code=404, detail="Detection record not found")
    return detection_payload(detection)


@router.delete("/detections/{detection_id}", response_model=dict)
def delete_detection(
    detection_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    detection = db.get(VehicleDetection, detection_id)
    if detection is None:
        raise HTTPException(status_code=404, detail="Detection record not found")
    db.query(TrafficRecord).filter(TrafficRecord.detection_id == detection_id).update(
        {TrafficRecord.detection_id: None}, synchronize_session=False
    )
    db.delete(detection)
    db.commit()
    log_info("Detection record deleted", detection_id=detection_id, actor=user.username)
    return {"detail": "Detection record deleted; any linked traffic record was preserved."}


@router.post("/plate")
def set_plate(payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    detection = db.get(VehicleDetection, payload.get("detection_id"))
    if detection is None:
        raise HTTPException(status_code=404, detail="Detection not found")
    result = detection.result_json or {}
    vehicles = result.get("vehicles", [])
    tid = payload.get("track_id")
    plate = (payload.get("plate") or "").strip().upper()[:16]
    for v in vehicles:
        if str(v.get("track_id")) == str(tid):
            v["plate"] = plate or "Unreadable"
            v["plate_status"] = "manual"
            break
    detection.result_json = result
    db.commit()
    return {"detail": "Plate updated", "track_id": tid, "plate": plate}


@router.get("/summary")
def traffic_summary(
    _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    measured = db.execute(
        select(
            func.count(TrafficRecord.id),
            func.coalesce(func.sum(TrafficRecord.vehicle_count), 0),
        ).where(TrafficRecord.is_simulated.is_(False))
    ).one()
    simulated = db.execute(
        select(
            func.count(TrafficRecord.id),
            func.coalesce(func.sum(TrafficRecord.vehicle_count), 0),
        ).where(TrafficRecord.is_simulated.is_(True))
    ).one()
    detections = db.execute(select(func.count(VehicleDetection.id))).scalar_one()
    return {
        "measured_records": int(measured[0]),
        "measured_vehicles": int(measured[1]),
        "simulated_records": int(simulated[0]),
        "simulated_vehicles": int(simulated[1]),
        "detections": int(detections),
        "label": "Measured counts come from uploaded media; simulated history is demonstration data.",
    }


# ------------------------------------------------------------------ presets
@router.get("/presets")
def list_presets(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(CameraPreset).order_by(CameraPreset.name)).scalars().all()
    return [
        {"id": p.id, "name": p.name, "scene_type": p.scene_type, "video_source": p.video_source,
         "intersection_id": p.intersection_id, "road_name": p.road_name, "road_type": p.road_type,
         "zones": p.zones_json, "calibration": p.calibration_json, "speed_limit_kmh": p.speed_limit_kmh, "notes": p.notes} for p in rows
    ]


@router.post("/presets", status_code=201)
def create_preset(payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    preset = CameraPreset(
        name=(payload.get("name") or "Preset").strip()[:120],
        scene_type=payload.get("scene_type", "intersection"),
        video_source=payload.get("video_source", "real"),
        intersection_id=payload.get("intersection_id"),
        road_name=payload.get("road_name"),
        road_type=payload.get("road_type", "arterial"),
        zones_json=payload.get("zones"),
        calibration_json=payload.get("calibration"),
        speed_limit_kmh=int(payload.get("speed_limit_kmh") or 80),
        notes=payload.get("notes"),
    )
    db.add(preset); db.commit(); db.refresh(preset)
    log_info("Camera preset saved", preset_id=preset.id, actor=user.username)
    return {"id": preset.id, "name": preset.name}


@router.put("/presets/{preset_id}")
def update_preset(preset_id: int, payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    preset = db.get(CameraPreset, preset_id)
    if preset is None:
        raise HTTPException(status_code=404, detail="Preset not found")
    for key in ("name", "scene_type", "video_source", "intersection_id", "road_name", "road_type", "notes", "speed_limit_kmh"):
        if key in payload:
            setattr(preset, key, payload[key])
    if "zones" in payload:
        preset.zones_json = payload["zones"]
    if "calibration" in payload:
        preset.calibration_json = payload["calibration"]
    db.commit()
    return {"detail": "Preset updated"}


@router.delete("/presets/{preset_id}")
def delete_preset(preset_id: int, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    preset = db.get(CameraPreset, preset_id)
    if preset is None:
        raise HTTPException(status_code=404, detail="Preset not found")
    db.delete(preset); db.commit()
    return {"detail": "Preset deleted"}


# ------------------------------------------------------------------ prepass
@router.post("/prepass")
async def prepass(
    file: UploadFile = File(...),
    video_source: str = Form(default="real"),
    user: User = Depends(require_operator),
) -> dict:
    """Short pre-pass: return the first frame (as data URL) and basic stats.

    Zone auto-suggestion is intentionally conservative: the client draws zones;
    this endpoint only provides the first frame and a note when suggestion is
    unreliable.
    """
    if not file.filename:
        raise HTTPException(status_code=422, detail="No file was supplied")
    import cv2
    import numpy as np
    data = await file.read()
    suffix = Path(file.filename).suffix.lower()
    if suffix in vehicle_detection.IMAGE_SUFFIXES:
        frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    elif suffix in vehicle_detection.VIDEO_SUFFIXES:
        temp = paths.UPLOAD_DIR / f"prepass_{uuid.uuid4().hex}{suffix}"
        temp.write_bytes(data)
        capture = cv2.VideoCapture(str(temp))
        ok, frame = capture.read()
        capture.release()
        temp.unlink(missing_ok=True)
        if not ok:
            raise HTTPException(status_code=422, detail="Could not read the first frame")
    else:
        raise HTTPException(status_code=422, detail="Unsupported media type")
    ok, buffer = cv2.imencode(".jpg", frame)
    first_frame = f"data:image/jpeg;base64,{base64.b64encode(buffer).decode()}"
    return {
        "first_frame": first_frame,
        "width": int(frame.shape[1]), "height": int(frame.shape[0]),
        "suggestion_reliable": False,
        "note": "Automatic road suggestion is not reliable for this clip; please draw zones/lines manually.",
    }


# ------------------------------------------------------------------ accuracy
@router.post("/accuracy")
def accuracy(payload: dict, user: User = Depends(require_operator), db: Session = Depends(get_db)) -> dict:
    detection = db.get(VehicleDetection, payload.get("detection_id"))
    if detection is None:
        raise HTTPException(status_code=404, detail="Detection not found")
    manual = payload.get("manual", {})
    detected = {"total": detection.total_vehicles, "car": detection.car_count,
                "motorcycle": detection.motorcycle_count, "bus": detection.bus_count,
                "truck": detection.truck_count, "other": detection.other_count}
    keys = [k for k in ("total", "car", "motorcycle", "bus", "truck", "other") if k in manual]
    errors = {k: (abs(float(manual[k]) - detected.get(k, 0)) / float(manual[k]) * 100.0) if float(manual[k]) else 0.0 for k in keys}
    detection.accuracy_json = {"manual": manual, "detected": detected, "error_percent": {k: round(v, 1) for k, v in errors.items()}}
    db.commit()
    return {"detail": "Accuracy stored", "accuracy": detection.accuracy_json}
