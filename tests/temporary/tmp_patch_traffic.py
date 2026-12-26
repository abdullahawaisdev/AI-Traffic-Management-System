from pathlib import Path

p = Path('backend/app/api/traffic.py')
s = p.read_text(encoding='utf-8')

old = r'''@router.get("/detection-progress")
def detection_progress(key: str = Query(..., min_length=8, max_length=200), _: User = Depends(get_current_user)) -> dict:
    """Poll worker progress written to a temp file by the detection runner/worker."""
    if "/" in key or "\\" in key or ".." in key:
        raise HTTPException(status_code=422, detail="Invalid progress key")
    return detection_runner.read_progress(key)'''
if old not in s:
    raise SystemExit('progress endpoint not found')

new = r'''@router.get("/detection-progress")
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
    return detection_payload(detection)'''
s = s.replace(old, new)

# Replace upload endpoint
old2 = r'''@router.post("/upload", response_model=DetectionOut, status_code=201)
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
    if not file.filename:
        raise HTTPException(status_code=422, detail="No file was supplied")
    suffix = "." + file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if suffix not in vehicle_detection.IMAGE_SUFFIXES | vehicle_detection.VIDEO_SUFFIXES:
        raise HTTPException(
            status_code=422,
            detail="Unsupported media type. Upload an image or video.",
        )
    data = await file.read()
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

    try:
        options = dict(
            confidence=confidence, scene_type=scene_type, video_source=video_source,
            zones=zone_list, calibration=calib, speed_limit=speed_limit, seatbelt=seatbelt,
        )
        kind = "image" if suffix in vehicle_detection.IMAGE_SUFFIXES else "video"
        summary_dict = await run_in_threadpool(detection_runner.run, kind, data, file.filename, options)
        from types import SimpleNamespace
        summary = SimpleNamespace(**summary_dict)
    except vehicle_detection.DetectionError as exc:
        log_error("Vehicle detection failed", filename=file.filename, reason=str(exc))
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        import traceback
        tb = traceback.format_exc()
        log_error("Vehicle detection crashed", filename=file.filename, reason=str(exc), traceback=tb)
        raise HTTPException(status_code=500, detail=f"Detection failed: {exc}") from exc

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

    # Per-road density + Webster signal plan (intersection scene, estimate from clip).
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

    # Automatic Pending Review challans for VERIFIED measured overspeed only.
    # Never auto-issue; never create from unavailable/estimated/invalid speed.
    location = road_name
    if not location and intersection_id:
        inter = db.get(Intersection, intersection_id)
        location = inter.name if inter else None
    for vehicle in summary.tracks:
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
                file.filename,
                violation_type="overspeed",
                speed_limit=speed_limit,
            )

    if save_traffic_record:
        record_traffic(
            db, total=summary.total_vehicles, cars=summary.car_count,
            motorcycles=summary.motorcycle_count, buses=summary.bus_count, trucks=summary.truck_count,
            intersection_id=intersection_id, road_name=road_name, road_type=road_type,
            source_type="detection", detection_id=detection.id,
            notes=f"Measured unique vehicles from uploaded {summary.source_type} '{file.filename}'.",
            thresholds=thresholds,
        )
    db.commit()
    db.refresh(detection)
    log_info("Vehicle detection completed", filename=file.filename, vehicles=summary.total_vehicles,
             density=density, reliability=summary.reliability, actor=user.username)
    return detection_payload(detection)'''

new2 = r'''@router.post("/upload/start")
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
    return _finalize_detection_summary(summary_dict, meta, db=db, user=user)'''
if old2 not in s:
    raise SystemExit('upload endpoint not found')
p = Path('backend/app/api/traffic.py')
p.write_text(s.replace(old2, new2), encoding='utf-8')
print('ok')
