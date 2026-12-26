"""YOLO/OpenCV vehicle detection with tracking, zones and reliability.

Adds unique-vehicle counting via ByteTrack (model.track, persist=True) with a
majority-vote class per track, real vs animated profiles, an OpenCV fallback
detector for animated/simulated footage, zone/line analysis and a reliability
badge.  Existing helpers (model_status, ensure_model, analyse_image,
analyse_video) keep working; counts now mean UNIQUE tracked vehicles.
"""
from __future__ import annotations

import shutil
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core import paths
from ..core.config import settings

# cv2/numpy are imported LAZILY so the web-server process never loads OpenCV's
# native threads (a native abort there would kill the server). Only the worker
# process (which runs detection) imports them.
cv2 = None
np = None


def _ensure_cv():
    global cv2, np
    if cv2 is None:
        import cv2 as _cv2
        import numpy as _np
        cv2, np = _cv2, _np

VEHICLE_CLASSES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
CLASS_COLORS = {
    "car": (34, 197, 94),
    "motorcycle": (59, 130, 246),
    "bus": (250, 204, 21),
    "truck": (239, 68, 68),
    "van": (168, 85, 247),
    "other": (148, 163, 184),
}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
MAX_VIDEO_FRAMES = 9000
MAX_VIDEO_SECONDS = 300
MIN_TRACK_FRAMES = 5
# ANPR is CPU-bound EasyOCR over multiple variants per crop. On large videos it
# can take much longer than the detection loop, so cap only this postprocess
# stage; plate OCR is still performed for as many tracks as the budget allows.
ANPR_TIME_BUDGET_S = 3600.0

# Real vs animated profiles.
PROFILE_REAL = {"conf": settings.yolo_confidence, "imgsz": 640, "augment": False}
PROFILE_ANIMATED = {"conf": 0.25, "imgsz": 960, "augment": True}

_MODEL_CACHE: dict[str, Any] = {}
_HELMET_MODEL_CACHE: dict[str, Any] = {}


class DetectionError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class DetectionSummary:
    source_type: str
    total_vehicles: int = 0
    car_count: int = 0
    motorcycle_count: int = 0
    bus_count: int = 0
    truck_count: int = 0
    other_count: int = 0
    avg_confidence: float = 0.0
    processing_ms: float = 0.0
    frames_processed: int = 1
    detections: list[dict] = field(default_factory=list)
    original_filename: str | None = None
    stored_path: str | None = None
    processed_path: str | None = None
    media_url: str | None = None
    processed_url: str | None = None
    width: int | None = None
    height: int | None = None
    notes: str = ""
    model_name: str = settings.yolo_model_name
    scene_type: str = "intersection"
    video_source: str = "real"
    reliability: str = "Medium"
    reliability_note: str = ""
    zones_report: list[dict] = field(default_factory=list)
    overall: dict = field(default_factory=dict)
    tracks: list[dict] = field(default_factory=list)



def ensure_helmet_model() -> Path | None:
    """Ensure helmet YOLO weights exist; return None when unavailable."""
    name = getattr(settings, 'helmet_model_name', 'helmet_best.pt')
    destination = paths.MODELS_DIR / name
    if destination.exists():
        return destination
    alt = paths.MODELS_DIR / 'yolo' / name
    if alt.exists():
        return alt
    if not getattr(settings, 'allow_model_auto_download', True):
        return None
    url = getattr(settings, 'helmet_model_url', '')
    if not url:
        return None
    try:
        import urllib.request
        destination.parent.mkdir(parents=True, exist_ok=True)
        tmp = destination.with_suffix('.download')
        urllib.request.urlretrieve(url, tmp)
        tmp.replace(destination)
        return destination if destination.exists() else None
    except Exception:
        try:
            d = destination.with_suffix('.download')
            if d.exists():
                d.unlink()
        except Exception:
            pass
        return None

def model_path() -> Path:
    return paths.YOLO_DIR / settings.yolo_model_name


def model_status() -> dict:
    path = model_path()
    torch_available = True
    ultralytics_available = True
    try:
        import torch  # noqa: F401
    except Exception:
        torch_available = False
    try:
        import ultralytics  # noqa: F401
    except Exception:
        ultralytics_available = False
    return {
        "model_name": settings.yolo_model_name,
        "model_path": str(path),
        "model_exists": path.exists(),
        "model_size_bytes": path.stat().st_size if path.exists() else 0,
        "torch_available": torch_available,
        "ultralytics_available": ultralytics_available,
        "auto_download_allowed": settings.allow_model_auto_download,
        "ready": path.exists() and torch_available and ultralytics_available,
        "classes": list(VEHICLE_CLASSES.values()),
        "note": (
            "Pre-trained YOLO COCO weights detect general vehicle classes (car, motorcycle, bus, "
            "truck). COCO has no 'van' class, so vans are reported under 'other' and never faked."
        ),
    }


def ensure_model() -> Path:
    path = model_path()
    if path.exists() and path.stat().st_size > 1_000_000:
        return path
    if not settings.allow_model_auto_download:
        raise DetectionError(
            "Vehicle-detection weights are missing and automatic download is disabled. "
            f"Place {settings.yolo_model_name} in the models/yolo folder.",
            status_code=503,
        )
    try:
        import ultralytics  # noqa: F401
    except Exception as exc:
        raise DetectionError(
            "Vehicle detection requires the optional Ultralytics package, which is not installed.",
            status_code=503,
        ) from exc
    download_url = (
        "https://github.com/ultralytics/assets/releases/download/v8.2.0/"
        f"{settings.yolo_model_name}"
    )
    paths.YOLO_DIR.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".download")
    try:
        import httpx

        with httpx.stream("GET", download_url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with temp.open("wb") as handle:
                for chunk in response.iter_bytes(1024 * 512):
                    handle.write(chunk)
        if temp.stat().st_size < 1_000_000:
            raise DetectionError("Downloaded model file failed the size integrity check", status_code=503)
        temp.replace(path)
    except DetectionError:
        temp.unlink(missing_ok=True)
        raise
    except Exception as exc:
        temp.unlink(missing_ok=True)
        raise DetectionError(
            "The detection model could not be downloaded. Connect to the internet once, or copy "
            f"{settings.yolo_model_name} into the models/yolo folder manually.",
            status_code=503,
        ) from exc
    return path


def _load_model():
    key = settings.yolo_model_name
    if key in _MODEL_CACHE:
        return _MODEL_CACHE[key]
    path = ensure_model()
    try:
        from ultralytics import YOLO
    except Exception as exc:
        raise DetectionError(
            "Ultralytics could not be imported. Vehicle detection is unavailable.",
            status_code=503,
        ) from exc
    try:
        model = YOLO(str(path))
    except Exception as exc:
        raise DetectionError(f"The detection model could not be loaded: {exc}", status_code=503) from exc
    _MODEL_CACHE[key] = model
    return model


def _load_helmet_model():
    name = getattr(settings, 'helmet_model_name', 'helmet_best.pt')
    if name in _HELMET_MODEL_CACHE:
        return _HELMET_MODEL_CACHE[name]
    path = ensure_helmet_model()
    if path is None:
        _HELMET_MODEL_CACHE[name] = None
        return None
    try:
        from ultralytics import YOLO
        model = YOLO(str(path))
    except Exception:
        _HELMET_MODEL_CACHE[name] = None
        return None
    _HELMET_MODEL_CACHE[name] = model
    return model


def helmet_model_status() -> dict:
    name = getattr(settings, 'helmet_model_name', 'helmet_best.pt')
    path = ensure_helmet_model()
    available = path is not None and Path(path).exists()
    return {
        'configured': True,
        'model_name': name,
        'model_path': str(path) if path else str(paths.MODELS_DIR / name),
        'available': available,
        'classes': ['with_helmet', 'without_helmet'],
        'source': getattr(settings, 'helmet_model_url', ''),
        'license': 'Apache-2.0 (sharathhhhh/safetyHelmet-detection-yolov8 on Hugging Face)',
        'note': 'Motorcycle-rider helmet detector; results are evidence-based (Detected/Not Detected/Uncertain/Model Unavailable).',
    }


def _tracker_config() -> str:
    """Absolute path to the ByteTrack YAML (falls back to the name)."""
    import os
    import ultralytics
    candidate = os.path.join(os.path.dirname(ultralytics.__file__), "cfg", "trackers", "bytetrack.yaml")
    return candidate if os.path.exists(candidate) else "bytetrack.yaml"


def _predict(frame, confidence, imgsz=640, augment=False, track=False):
    model = _load_model()
    kwargs = dict(conf=confidence, iou=settings.yolo_iou, imgsz=imgsz, verbose=False, device="cpu")
    if track:
        kwargs.update(tracker=_tracker_config(), persist=True)
    else:
        kwargs["augment"] = augment
    results = model.track(frame, **kwargs) if track else model.predict(frame, **kwargs)
    detections: list[dict] = []
    if not results:
        return detections
    result = results[0]
    names = result.names
    boxes = result.boxes
    if boxes is None:
        return detections
    ids = boxes.id
    for index, box in enumerate(boxes):
        class_id = int(box.cls.item())
        if class_id not in VEHICLE_CLASSES:
            continue
        track_id = int(ids[index].item()) if ids is not None else None
        detections.append(
            {
                "class_id": class_id,
                "label": VEHICLE_CLASSES[class_id],
                "class_name": names.get(class_id, str(class_id)),
                "confidence": round(float(box.conf.item()), 4),
                "bbox": [round(v, 1) for v in box.xyxy[0].tolist()],
                "track_id": track_id,
                "source": "yolo",
            }
        )
    return detections


def _predict_persons(frame, confidence, imgsz=640):
    model = _load_model()
    kwargs = dict(conf=max(0.2, confidence), iou=settings.yolo_iou, imgsz=imgsz, verbose=False, device="cpu", classes=[0])
    try:
        results = model.predict(frame, **kwargs)
    except Exception:
        return []
    if not results:
        return []
    boxes = results[0].boxes
    if boxes is None:
        return []
    out = []
    for box in boxes:
        out.append({'bbox':[round(v,1) for v in box.xyxy[0].tolist()], 'confidence': round(float(box.conf.item()),4), 'label':'person'})
    return out


def _predict_helmet(frame, imgsz=640):
    model = _load_helmet_model()
    if model is None:
        return None
    conf = float(getattr(settings, 'helmet_confidence', 0.35))
    try:
        results = model.predict(frame, conf=conf, iou=0.45, imgsz=imgsz, verbose=False, device='cpu')
    except Exception:
        return []
    if not results:
        return []
    boxes = results[0].boxes
    names = results[0].names or {}
    if boxes is None:
        return []
    out = []
    for box in boxes:
        cid = int(box.cls.item())
        name = str(names.get(cid, cid)).lower().strip()
        label = 'with_helmet' if ('with' in name and 'without' not in name and 'no' not in name.replace('with_helmet','')) else ('without_helmet' if ('without' in name or name.startswith('no') or 'no helmet' in name) else name)
        out.append({'bbox':[round(v,1) for v in box.xyxy[0].tolist()], 'confidence': round(float(box.conf.item()),4), 'label':label, 'class_name':name})
    return out


def _fallback_detect(frame):
    """OpenCV background-subtraction blob detector (lower reliability)."""
    _ensure_cv()
    detections: list[dict] = []
    gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, mask = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h, w = frame.shape[:2]
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < (w * h) * 0.002 or area > (w * h) * 0.4:
            continue
        x, y, bw, bh = cv2.boundingRect(contour)
        detections.append(
            {
                "class_id": -1,
                "label": "other",
                "class_name": "vehicle",
                "confidence": 0.35,
                "bbox": [float(x), float(y), float(x + bw), float(y + bh)],
                "track_id": None,
                "source": "fallback",
            }
        )
    return detections


def _centroid(bbox):
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def _bbox_iou(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    aa = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    ba = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    denom = aa + ba - inter
    return inter / denom if denom > 0 else 0.0


def _center_inside(inner, outer, margin=0.0):
    cx, cy = _centroid(inner)
    x1, y1, x2, y2 = outer
    return (x1 - margin) <= cx <= (x2 + margin) and (y1 - margin) <= cy <= (y2 + margin)


def speed_kmh_fn(distance_m: float, dt_s: float) -> float | None:
    """Speed in km/h from metres and seconds; None when undefined."""
    if dt_s <= 0 or distance_m < 0:
        return None
    return round(max(0.0, min(distance_m / dt_s * 3.6, 300.0)), 1)


def _speed_violation_decision(*, speed_kmh, measurement_status, speed_limit, track_frames, calibration_mode):
    """Return (is_verified_violation, status, reason).

    Conservative by design: only measured (two-line) speeds with sufficient evidence
    can produce a verified overspeed violation. Estimated/unavailable/invalid speeds
    never produce a challan.
    """
    limit = float(speed_limit or 0)
    margin = float(getattr(settings, 'speed_violation_margin_kmh', 0.0) or 0.0)
    min_frames = int(getattr(settings, 'min_track_frames_for_violation', MIN_TRACK_FRAMES) or MIN_TRACK_FRAMES)
    if speed_kmh is None:
        return False, 'Not Measured', 'No speed measurement available'
    try:
        speed = float(speed_kmh)
    except Exception:
        return False, 'Unverified', 'Invalid speed value'
    if speed < 0 or speed > 300:
        return False, 'Unverified', 'Speed value outside valid range'
    if measurement_status != 'Measured':
        return False, 'Unverified', f'Speed is {measurement_status.lower() if measurement_status else "not measured"} (not verified for challan)'
    if calibration_mode != 'two_line':
        return False, 'Unverified', 'Only two-line calibrated speed is eligible for overspeed challan'
    if track_frames < max(MIN_TRACK_FRAMES, min_frames):
        return False, 'Insufficient Evidence', 'Not enough tracking frames for a reliable violation'
    if limit <= 0:
        return False, 'Not Configured', 'Speed limit not configured'
    threshold = limit + max(0.0, margin)
    if speed <= limit:
        return False, 'Within Limit', 'Measured speed is within the speed limit'
    if speed <= threshold:
        return False, 'Within Safety Margin', f'Measured speed is above limit but within safety margin (+{margin:.1f} km/h)'
    return True, 'Verified', f'Measured speed exceeds limit by safety-margin rule ({speed:.1f} > {threshold:.1f} km/h)'


def _side(point, a, b):
    return (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])

def _segments_intersect(p1, p2, q1, q2):
    """True when finite segments p1-p2 and q1-q2 intersect (including collinear overlap/touch)."""
    def orient(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    def on_seg(a, b, c):
        return (min(a[0], c[0]) - 1e-9 <= b[0] <= max(a[0], c[0]) + 1e-9 and
                min(a[1], c[1]) - 1e-9 <= b[1] <= max(a[1], c[1]) + 1e-9)
    o1 = orient(p1, p2, q1)
    o2 = orient(p1, p2, q2)
    o3 = orient(q1, q2, p1)
    o4 = orient(q1, q2, p2)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
        return True
    if abs(o1) <= 1e-9 and on_seg(p1, q1, p2): return True
    if abs(o2) <= 1e-9 and on_seg(p1, q2, p2): return True
    if abs(o3) <= 1e-9 and on_seg(q1, p1, q2): return True
    if abs(o4) <= 1e-9 and on_seg(q1, p2, q2): return True
    return False



# Crossing tolerance is derived from bbox height (perspective-aware). It is used only
# to decide whether a near-line pass counts as crossing the segment; it NEVER sets
# the crossing timestamp. Timestamp comes from reference-point interpolation.
LINE_CROSS_MIN_TOLERANCE_PX = 15.0
LINE_CROSS_BBOX_HEIGHT_FRACTION = 0.6


def _line_cross_tolerance_px(bbox_height: float) -> float:
    return max(LINE_CROSS_MIN_TOLERANCE_PX, LINE_CROSS_BBOX_HEIGHT_FRACTION * max(0.0, float(bbox_height)))


def _signed_dist_to_line(point, a, b):
    """Signed perpendicular distance (pixels) from point to infinite line a->b.
    Sign matches _side(); magnitude is distance in pixels."""
    abx, aby = (b[0] - a[0]), (b[1] - a[1])
    ab_len = (abx * abx + aby * aby) ** 0.5
    if ab_len <= 1e-9:
        dx, dy = point[0] - a[0], point[1] - a[1]
        return (dx * dx + dy * dy) ** 0.5
    return ((abx * (point[1] - a[1])) - (aby * (point[0] - a[0]))) / ab_len


def _project_t_along_segment(point, a, b):
    """Projection parameter of point onto segment a->b (0=a, 1=b)."""
    abx, aby = (b[0] - a[0]), (b[1] - a[1])
    ab2 = abx * abx + aby * aby
    if ab2 <= 1e-9:
        return 0.0
    apx, apy = point[0] - a[0], point[1] - a[1]
    return (apx * abx + apy * aby) / ab2


def _interp_crossing_time(prev_frame: int, prev_dist: float, curr_frame: int, curr_dist: float) -> float:
    """Interpolate fractional frame index when signed distance crosses zero.
    Returns current frame when interpolation is unsafe."""
    denom = (prev_dist - curr_dist)
    if abs(denom) <= 1e-9:
        return float(curr_frame)
    frac = prev_dist / denom
    # clamp to the observed bracket; do not extrapolate
    frac = max(0.0, min(1.0, frac))
    return float(prev_frame) + frac * float(curr_frame - prev_frame)


# A single frame can move less than one pixel and still be a genuine crossing.
# Validate motion over a short window instead of rejecting a true sign flip.
LINE_CROSS_MOTION_WINDOW = 12
LINE_CROSS_MIN_TRACK_MOTION_PX = 2.0
LINE_CROSS_MIN_CROSSWISE_PX = 0.75
# Bbox-only evidence needs a stronger trajectory before a time is inferred.
LINE_CROSS_PROVISIONAL_MIN_MOTION_PX = 12.0
LINE_CROSS_PROVISIONAL_MIN_CROSSWISE_PX = 6.0
LINE_CROSS_MAX_EXTRAP_FRAMES = 18.0

# Crossing-only fragment stitching. Tracking/counting IDs are not rewritten.
LINE_CROSS_FRAGMENT_MAX_GAP_FRAMES = 45.0
LINE_CROSS_FRAGMENT_MAX_DIST_PX = 260.0
LINE_CROSS_FRAGMENT_MIN_DIR_COS = 0.45
LINE_CROSS_FRAGMENT_MAX_BBOX_RATIO = 1.8


def _crossing_motion(samples, a, b):
    """Total and crosswise reference-point movement over the recent window."""
    recent = list(samples or [])[-LINE_CROSS_MOTION_WINDOW:]
    if len(recent) < 2:
        return 0.0, 0.0, 0.0
    p0, p1 = recent[0]["point"], recent[-1]["point"]
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    lx, ly = b[0] - a[0], b[1] - a[1]
    llen = (lx * lx + ly * ly) ** 0.5 or 1.0
    total = (dx * dx + dy * dy) ** 0.5
    crosswise = abs(dx * (-ly) + dy * lx) / llen
    return total, crosswise, float(recent[-1]["frame"] - recent[0]["frame"])


def _fit_line(xs, ys):
    """Least-squares y = slope*x + intercept."""
    n = len(xs)
    if n < 2:
        return 0.0, float(ys[0]) if ys else 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom <= 1e-9:
        return 0.0, my
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
    return slope, my - slope * mx


def _provisional_crossing_time(samples, a, b, tol_px):
    """Reference-trajectory crossing time when the bbox overlaps the line but
    the centroid sample never straddles it. The bbox only supplies recognition
    evidence; the timestamp comes from fitting the validated reference path."""
    recent = list(samples or [])[-LINE_CROSS_MOTION_WINDOW:]
    if len(recent) < 4:
        return None
    if not (recent[-1]["bbox_intersects"] or recent[-1]["bbox_near"]):
        return None
    if not any(s["bbox_intersects"] or s["bbox_near"] for s in recent):
        return None
    frames = [float(s["frame"]) for s in recent]
    dists = [float(s["dist"]) for s in recent]
    if abs(dists[-1]) > tol_px:
        return None
    # Exact sign flips are handled by interpolation in the frame loop.
    if min(dists) < 0.0 < max(dists):
        return None
    if abs(dists[-1]) >= abs(dists[0]) * 0.85:
        return None
    total, crosswise, span = _crossing_motion(recent, a, b)
    if (total < LINE_CROSS_PROVISIONAL_MIN_MOTION_PX or
            crosswise < LINE_CROSS_PROVISIONAL_MIN_CROSSWISE_PX or span < 3.0):
        return None
    slope, intercept = _fit_line(frames, dists)
    if abs(slope) <= 1e-3:
        return None
    cross_frame = -intercept / slope
    first_frame, last_frame = frames[0], frames[-1]
    # Only accept a crossing inside the observed evidence window. Extrapolating
    # beyond the last observed frame would invent an unobserved event.
    if not (first_frame < cross_frame <= last_frame):
        return None
    u = (cross_frame - first_frame) / (last_frame - first_frame)
    p0, p1 = recent[0]["point"], recent[-1]["point"]
    point = (p0[0] + u * (p1[0] - p0[0]), p0[1] + u * (p1[1] - p0[1]))
    t = _project_t_along_segment(point, a, b)
    on_segment = (-0.05 <= t <= 1.05) or (
        _point_to_segment_dist(point[0], point[1], a[0], a[1], b[0], b[1]) <= tol_px
    )
    if not on_segment:
        return None
    return float(cross_frame)


def _majority_class(track):
    classes = track.get("classes")
    return classes.most_common(1)[0][0] if classes else "other"


def _endpoint_velocity(track, *, at_end=True, window=8):
    points = list(track.get("centroids") or [])
    if len(points) < 2:
        return None
    recent = points[-window:] if at_end else points[:window]
    df = recent[-1][0] - recent[0][0]
    if df <= 0:
        return None
    return ((recent[-1][1] - recent[0][1]) / df, (recent[-1][2] - recent[0][2]) / df)


def _can_stitch_fragments(first, second):
    """Conservative time/space/velocity continuity for crossing pairing only."""
    if _majority_class(first) != _majority_class(second):
        return False
    gap = float(second["first"] - first["last"])
    if gap <= 0.0 or gap > LINE_CROSS_FRAGMENT_MAX_GAP_FRAMES:
        return False
    p0, p1 = first.get("last_centroid"), second.get("first_centroid")
    if not p0 or not p1:
        return False
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    dist = (dx * dx + dy * dy) ** 0.5
    if dist > LINE_CROSS_FRAGMENT_MAX_DIST_PX:
        return False
    v0 = _endpoint_velocity(first, at_end=True)
    v1 = _endpoint_velocity(second, at_end=False)
    if not v0 and not v1:
        return False
    gap_speed = dist / gap
    speed_ok = False
    cos_ok = False
    for velocity in (v0, v1):
        if not velocity:
            continue
        speed = (velocity[0] * velocity[0] + velocity[1] * velocity[1]) ** 0.5
        if speed < 0.5:
            continue
        if 0.3 <= gap_speed / speed <= 3.0:
            speed_ok = True
        cos = (dx * velocity[0] + dy * velocity[1]) / (dist * speed)
        if cos >= LINE_CROSS_FRAGMENT_MIN_DIR_COS:
            cos_ok = True
    if not speed_ok or not cos_ok:
        return False
    start_bbox = second.get("first_bbox", second["bbox"])
    h0 = max(1.0, float(first["bbox"][3]) - float(first["bbox"][1]))
    h1 = max(1.0, float(start_bbox[3]) - float(start_bbox[1]))
    if max(h0, h1) / min(h0, h1) > LINE_CROSS_FRAGMENT_MAX_BBOX_RATIO:
        return False
    return True


def _merge_fragment_crossings(tracks, line_names):
    """Pair line events across confirmed short tracker fragments without
    changing tracker IDs, counts, or detection configuration."""
    tids = sorted(tracks)
    parent = {tid: tid for tid in tids}

    def find(tid):
        while parent[tid] != tid:
            parent[tid] = parent[parent[tid]]
            tid = parent[tid]
        return tid

    for i, first_tid in enumerate(tids):
        for second_tid in tids[i + 1:]:
            if _can_stitch_fragments(tracks[first_tid], tracks[second_tid]):
                parent[find(second_tid)] = find(first_tid)

    groups = {}
    for tid in tids:
        groups.setdefault(find(tid), []).append(tid)

    paired = []
    for members in groups.values():
        events = {}
        for tid in members:
            for line, timestamp in (tracks[tid].get("_final_crossings") or {}).items():
                if line in line_names and (line not in events or timestamp < events[line][1]):
                    events[line] = (tid, float(timestamp))
        if not all(line in events for line in line_names):
            continue
        # Tracks that already have both lines are left exactly as they were.
        if any(all(line in (tracks[tid].get("_final_crossings") or {}) for line in line_names) for tid in members):
            continue
        recipient_tid = max(events.values(), key=lambda item: item[1])[0]
        tracks[recipient_tid]["_paired_crossings"] = {line: events[line][1] for line in line_names}
        paired.append({"members": members, "recipient": recipient_tid, "events": events})
    return paired


def _point_to_segment_dist(px, py, ax, ay, bx, by):
    abx, aby = bx - ax, by - ay
    apx, apy = px - ax, py - ay
    ab2 = abx * abx + aby * aby
    if ab2 <= 1e-9:
        dx, dy = px - ax, py - ay
        return (dx * dx + dy * dy) ** 0.5
    t = max(0.0, min(1.0, (apx * abx + apy * aby) / ab2))
    cx, cy = ax + t * abx, ay + t * aby
    dx, dy = px - cx, py - cy
    return (dx * dx + dy * dy) ** 0.5


def _segment_intersects_segment(p1, p2, q1, q2):
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    def on_seg(a, b, c, eps=1e-6):
        return (min(a[0], c[0]) - eps <= b[0] <= max(a[0], c[0]) + eps and
                min(a[1], c[1]) - eps <= b[1] <= max(a[1], c[1]) + eps)
    o1 = orient(p1, p2, q1)
    o2 = orient(p1, p2, q2)
    o3 = orient(q1, q2, p1)
    o4 = orient(q1, q2, p2)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and ((o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)):
        return True
    eps = 1e-6
    if abs(o1) <= eps and on_seg(p1, q1, p2): return True
    if abs(o2) <= eps and on_seg(p1, q2, p2): return True
    if abs(o3) <= eps and on_seg(q1, p1, q2): return True
    if abs(o4) <= eps and on_seg(q1, p2, q2): return True
    return False


def _bbox_intersects_segment(bbox, a, b, tol=0.0):
    x1, y1, x2, y2 = [float(v) for v in bbox]
    # expand bbox slightly for touch/tolerance
    x1 -= tol; y1 -= tol; x2 += tol; y2 += tol
    # quick reject by segment bbox
    minx, maxx = min(a[0], b[0]), max(a[0], b[0])
    miny, maxy = min(a[1], b[1]), max(a[1], b[1])
    if maxx < x1 - tol or minx > x2 + tol or maxy < y1 - tol or miny > y2 + tol:
        return False
    # endpoint inside expanded rect
    for (px, py) in (a, b):
        if x1 <= px <= x2 and y1 <= py <= y2:
            return True
    rect_edges = [((x1,y1),(x2,y1)), ((x2,y1),(x2,y2)), ((x2,y2),(x1,y2)), ((x1,y2),(x1,y1))]
    for e1, e2 in rect_edges:
        if _segment_intersects_segment(a, b, e1, e2):
            return True
    # also consider segment passing through rect (both endpoints outside) covered by edge intersection;
    # check center closeness as fallback
    cx, cy = (x1+x2)/2, (y1+y2)/2
    if _point_to_segment_dist(cx, cy, a[0], a[1], b[0], b[1]) <= max((x2-x1)/2, (y2-y1)/2) + tol:
        # ensure projection lies near rect; center-distance check is conservative
        # but avoid false positive by also checking point-to-segment against rect corners
        pass
    return False


def _bbox_near_segment(bbox, a, b, tol):
    x1, y1, x2, y2 = [float(v) for v in bbox]
    # distance from segment to rect: 0 if intersects, else min distance from any rect corner/edge to segment
    if _bbox_intersects_segment(bbox, a, b, 0.0):
        return True
    # min distance from segment endpoints to rect
    def point_rect_dist(px,py):
        dx = 0.0 if x1 <= px <= x2 else min(abs(px-x1), abs(px-x2))
        dy = 0.0 if y1 <= py <= y2 else min(abs(py-y1), abs(py-y2))
        if x1 <= px <= x2 and y1 <= py <= y2:
            return 0.0
        if x1 <= px <= x2:
            return dy
        if y1 <= py <= y2:
            return dx
        return (dx*dx + dy*dy) ** 0.5
    d = min(point_rect_dist(a[0],a[1]), point_rect_dist(b[0],b[1]))
    # distance from rect corners to segment
    for (px,py) in ((x1,y1),(x2,y1),(x2,y2),(x1,y2)):
        d = min(d, _point_to_segment_dist(px,py,a[0],a[1],b[0],b[1]))
    # also sample projection: distance between segment and rect edges handled by corners+endpoints for convex shapes
    return d <= tol



def _point_in_polygon(point, polygon):
    _ensure_cv()
    return cv2.pointPolygonTest(np.array(polygon, dtype=np.float32), (float(point[0]), float(point[1])), False) >= 0


def _reliability(tracks, avg_conf):
    if not tracks:
        return "Low", "No reliable tracks were formed; treat counts as a rough snapshot estimate."
    lengths = [t["frames"] for t in tracks]
    avg_len = sum(lengths) / len(lengths)
    if avg_conf >= 0.60 and avg_len >= 10:
        return "High", "Stable detections and long tracks; counts are reliable for this clip."
    if avg_conf >= 0.40 or avg_len >= 6:
        return "Medium", "Moderate confidence/track length; counts are a good estimate but may miss brief appearances."
    return "Low", "Low confidence or short tracks; counts are approximate and may be inaccurate."



def _direction_from_points(points, min_px=15.0, min_frames=3):
    pts = list(points or [])
    if len(pts) < min_frames:
        return {"status": "Uncertain", "direction": "Unknown", "reason": "insufficient trajectory", "confidence": 0.0, "dx": 0.0, "dy": 0.0}
    k = max(1, min(4, len(pts) // 3))
    fx = sum(p[1] for p in pts[:k]) / k
    fy = sum(p[2] for p in pts[:k]) / k
    lx = sum(p[1] for p in pts[-k:]) / k
    ly = sum(p[2] for p in pts[-k:]) / k
    dx = lx - fx
    dy = ly - fy
    dist = (dx * dx + dy * dy) ** 0.5
    frame_span = abs(pts[-1][0] - pts[0][0])
    if dist < min_px or frame_span < min_frames:
        return {"status": "Uncertain", "direction": "Stationary/Unclear", "reason": "insufficient movement", "confidence": round(min(1.0, dist / max(min_px, 1)), 3), "dx": dx, "dy": dy}
    if abs(dx) >= abs(dy):
        direction = "East" if dx > 0 else "West"
    else:
        direction = "South" if dy > 0 else "North"
    conf = max(0.0, min(1.0, dist / 80.0))
    return {"status": "ok", "direction": direction, "reason": "trajectory", "confidence": round(conf, 3), "dx": dx, "dy": dy}


def _evaluate_wrong_way(track, zones, fps):
    allowed = None
    zone_name = None
    for zone in (zones or []):
        if zone.get("kind") != "zone":
            continue
        ad = str(zone.get("allowed_direction") or "").strip().lower()
        if not ad or ad in {"none", "not configured", "unknown"}:
            continue
        c = track.get("last_centroid")
        inside = bool(c and _point_in_polygon(c, zone.get("points") or []))
        crossed = zone.get("name") in (track.get("crossings") or {})
        if inside or crossed:
            allowed = ad.capitalize()
            zone_name = zone.get("name")
            break
    if not allowed:
        return {"status": "Not Configured", "direction": "Unknown", "allowed_direction": "Not configured", "confidence": 0.0, "zone": None, "evidence": "No permitted lane direction configured"}
    motion = _direction_from_points(track.get("centroids") or [], min_px=18.0, min_frames=4)
    if motion["status"] != "ok":
        return {"status": "Uncertain", "direction": motion["direction"], "allowed_direction": allowed, "confidence": motion["confidence"], "zone": zone_name, "evidence": motion["reason"]}
    actual = motion["direction"]
    if actual == allowed:
        return {"status": "Normal", "direction": actual, "allowed_direction": allowed, "confidence": motion["confidence"], "zone": zone_name, "evidence": "movement matches configured direction"}
    return {"status": "Potential Wrong-Way", "direction": actual, "allowed_direction": allowed, "confidence": motion["confidence"], "zone": zone_name, "evidence": "movement conflicts with configured direction"}


def _evaluate_helmet(motor_bbox, persons, helmet_dets, frame_shape):
    h, w = frame_shape[:2]
    marea = max(1.0, (motor_bbox[2]-motor_bbox[0]) * (motor_bbox[3]-motor_bbox[1]))
    if helmet_dets is None:
        return {'status': 'Model Unavailable', 'confidence': 0.0, 'rider_association': 'not evaluated', 'evidence': 'Helmet model weights not available'}
    # associate rider (person) to motorcycle
    rider = None
    rider_score = 0.0
    for p in persons or []:
        pb = p['bbox']
        iou = _bbox_iou(pb, motor_bbox)
        inside = _center_inside(pb, motor_bbox, margin=max(20.0, (motor_bbox[2]-motor_bbox[0])*0.15))
        # prefer person overlapping/near upper part of motorcycle
        score = iou + (0.35 if inside else 0.0)
        if score > rider_score:
            rider_score = score
            rider = p
    if rider is None or rider_score < 0.05:
        # small/distant motorcycle: uncertain
        small = marea < (w*h*0.01)
        return {'status': 'Uncertain', 'confidence': 0.0, 'rider_association': 'no rider associated', 'evidence': 'motorcycle too small/distant' if small else 'no rider confidently associated with motorcycle'}
    pb = rider['bbox']
    parea = max(1.0, (pb[2]-pb[0]) * (pb[3]-pb[1]))
    # head region heuristic: top portion of rider box
    head = [pb[0], pb[1], pb[2], pb[1] + (pb[3]-pb[1])*0.55]
    # check helmet detections against rider/head
    best = None
    best_score = 0.0
    for det in helmet_dets or []:
        hb = det['bbox']
        score = _bbox_iou(hb, head) + (0.25 if _center_inside(hb, head, margin=10) else 0.0) + (0.15 if _bbox_iou(hb, pb) > 0 else 0.0)
        if score > best_score:
            best_score = score
            best = det
    small_rider = parea < (w*h*0.015)
    if best is None or best_score < 0.05:
        if small_rider:
            return {'status': 'Uncertain', 'confidence': 0.0, 'rider_association': 'rider associated', 'evidence': 'rider/head too small or occluded for reliable helmet decision'}
        return {'status': 'Uncertain', 'confidence': 0.0, 'rider_association': 'rider associated', 'evidence': 'no helmet prediction confidently associated with rider head'}
    conf = float(best.get('confidence', 0.0))
    label = best.get('label')
    if conf < 0.35:
        return {'status': 'Uncertain', 'confidence': round(conf,3), 'rider_association': 'rider associated', 'evidence': 'helmet model confidence too low'}
    if label == 'with_helmet':
        return {'status': 'Helmet Detected', 'confidence': round(conf,3), 'rider_association': 'rider associated', 'evidence': 'helmet prediction associated with rider head region'}
    if label == 'without_helmet':
        if small_rider:
            return {'status': 'Uncertain', 'confidence': round(conf,3), 'rider_association': 'rider associated', 'evidence': 'rider too small/occluded to confirm missing helmet'}
        return {'status': 'Helmet Not Detected', 'confidence': round(conf,3), 'rider_association': 'rider associated', 'evidence': 'model predicted no helmet on associated rider (not a confirmed violation)'}
    return {'status': 'Uncertain', 'confidence': round(conf,3), 'rider_association': 'rider associated', 'evidence': f'unrecognized helmet class: {label}'}

def _draw(frame, detections, zones=None, counts=None):
    _ensure_cv()
    annotated = frame.copy()
    for detection in detections:
        x1, y1, x2, y2 = [int(v) for v in detection["bbox"]]
        color = CLASS_COLORS.get(detection["label"], (229, 231, 235))
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        track = detection.get("track_id")
        caption = f"{detection['label']} {detection['confidence']:.2f}" + (f" #{track}" if track is not None else "")
        (tw, th), _ = cv2.getTextSize(caption, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(annotated, (x1, y1 - th - 8), (x1 + tw + 6, y1), color, -1)
        cv2.putText(annotated, caption, (x1 + 3, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (11, 17, 32), 1, cv2.LINE_AA)
    if zones:
        for zone in zones:
            pts = np.array(zone["points"], dtype=np.int32)
            if zone.get("kind") == "line":
                cv2.polylines(annotated, [pts], False, (0, 255, 255), 3)
                for p in pts:
                    cv2.circle(annotated, (int(p[0]), int(p[1])), 5, (0, 255, 255), -1)
            else:
                cv2.polylines(annotated, [pts], True, (59, 130, 246), 2)
            label = zone.get("name", "")
            if counts and label in counts:
                label = f"{label}: {counts[label]}"
            if len(pts):
                lx, ly = int(pts[0][0]), max(18, int(pts[0][1]) - 10)
                (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
                cv2.rectangle(annotated, (lx - 2, ly - th - 6), (lx + tw + 4, ly + 4), (0, 0, 0), -1)
                cv2.putText(annotated, label, (lx, ly),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2, cv2.LINE_AA)
    return annotated


def _summarise_tracks(tracks):
    counts = {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0, "other": 0}
    for track in tracks:
        counts[track["class"]] = counts.get(track["class"], 0) + 1
    return counts


def _store_upload(data, suffix):
    paths.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{suffix}"
    target = paths.UPLOAD_DIR / name
    target.write_bytes(data)
    return target, name


def analyse_image(data, filename, *, confidence=None, scene_type="intersection", video_source="real", zones=None):
    _ensure_cv()
    started = time.perf_counter()
    suffix = Path(filename).suffix.lower()
    if suffix not in IMAGE_SUFFIXES:
        raise DetectionError(f"Unsupported image type '{suffix}'. Use JPG, PNG, BMP or WebP.")
    frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise DetectionError("The uploaded file could not be decoded as an image.")
    profile = PROFILE_ANIMATED if video_source == "animated" else PROFILE_REAL
    conf = float(confidence if confidence is not None else profile["conf"])
    detections = _predict(frame, conf, imgsz=profile["imgsz"], augment=profile["augment"])
    if video_source == "animated" and len(detections) < 2:
        detections = _fallback_detect(frame)
    counts = _summarise_tracks([{"class": d["label"]} for d in detections])
    reliability, reliability_note = _reliability([], float(np.mean([d["confidence"] for d in detections]) if detections else 0.0))
    annotated = _draw(frame, detections, zones=zones)
    original, original_name = _store_upload(data, suffix)
    paths.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    processed_name = f"detected_{original_name}"
    processed = paths.PROCESSED_DIR / processed_name
    cv2.imwrite(str(processed), annotated)
    summary = DetectionSummary(
        source_type="image",
        total_vehicles=sum(counts.values()),
        car_count=counts["car"], motorcycle_count=counts["motorcycle"],
        bus_count=counts["bus"], truck_count=counts["truck"], other_count=counts["other"],
        avg_confidence=round(float(np.mean([d["confidence"] for d in detections])) if detections else 0.0, 4),
        frames_processed=1, original_filename=filename, stored_path=str(original),
        processed_path=str(processed), media_url=f"/media/uploads/{original_name}",
        processed_url=f"/media/uploads/processed/{processed_name}",
        width=int(frame.shape[1]), height=int(frame.shape[0]),
        scene_type=scene_type, video_source=video_source,
        reliability="Low", reliability_note="Single snapshot: no tracking, no speed. Counts are a snapshot estimate.",
        detections=[dict(d, note="single-frame detection") for d in detections[:500]],
        notes="Snapshot estimate from a single image (no tracking, no speed).",
    )
    summary.processing_ms = round((time.perf_counter() - started) * 1000, 2)
    return summary


def analyse_video(data, filename, *, confidence=None, max_frames=MAX_VIDEO_FRAMES,
                  scene_type="intersection", video_source="real", zones=None,
                  calibration=None, speed_limit=80, seatbelt=False, progress_callback=None,
                  anpr_time_budget_s=ANPR_TIME_BUDGET_S):
    _ensure_cv()
    def _prog(pct, stage, msg):
        if progress_callback:
            try:
                progress_callback(int(pct), str(stage), str(msg)[:200])
            except Exception:
                pass
    _prog(2, "init", "Starting video analysis...")
    t0_total = time.perf_counter()
    print(f"[vd] worker/analyse_video start file={filename!r} max_frames={max_frames} video_source={video_source} scene_type={scene_type}", flush=True)
    suffix = Path(filename).suffix.lower()
    if suffix not in VIDEO_SUFFIXES:
        raise DetectionError(f"Unsupported video type '{suffix}'. Use MP4, AVI, MOV, MKV or WebM.")
    original, original_name = _store_upload(data, suffix)
    t_open0 = time.perf_counter()
    _prog(3, "init", "Opening video...")
    capture = cv2.VideoCapture(str(original))
    if not capture.isOpened():
        original.unlink(missing_ok=True)
        raise DetectionError("The uploaded video could not be opened. The codec may be unsupported.")
    fps = capture.get(cv2.CAP_PROP_FPS) or 24.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 360
    total_source = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total_source / fps if total_source and fps else 0.0
    if duration > MAX_VIDEO_SECONDS:
        capture.release()
        original.unlink(missing_ok=True)
        raise DetectionError(
            f"The clip is {duration:.0f}s; the limit is {MAX_VIDEO_SECONDS}s. Trim it and retry.",
        )
    limit = min(max_frames, total_source if total_source > 0 else max_frames, int(fps * MAX_VIDEO_SECONDS) or max_frames)
    print(f"[vd] video_opened in {time.perf_counter()-t_open0:.3f}s fps={fps:.3f} size={width}x{height} total_source={total_source} limit={limit} duration_s~{duration:.2f}", flush=True)
    _prog(5, "init", f"Video opened ({limit} frames to process)...")

    profile = PROFILE_ANIMATED if video_source == "animated" else PROFILE_REAL
    conf = float(confidence if confidence is not None else profile["conf"])

    paths.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    crops_dir = paths.PROCESSED_DIR / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)
    processed_name = f"detected_{Path(original_name).stem}.mp4"
    processed = paths.PROCESSED_DIR / processed_name
    writer = None
    output_fps = max(1.0, min(fps, 30.0))
    for codec in ("avc1", "H264", "mp4v"):
        candidate = cv2.VideoWriter(str(processed), cv2.VideoWriter_fourcc(*codec), output_fps, (width, height))
        if candidate.isOpened():
            writer = candidate
            break
        try:
            candidate.release()
        except Exception:
            pass
    if writer is None or not writer.isOpened():
        capture.release()
        raise DetectionError("The annotated video could not be written on this system.")

    # Model init (lazy) — measure explicitly
    t_model0 = time.perf_counter()
    _prog(6, "init", "Loading detection model...")
    _load_model()
    print(f"[vd] model_loaded in {time.perf_counter()-t_model0:.3f}s", flush=True)
    if seatbelt:
        try:
            from . import seatbelt as _sb
            _prog(7, "init", "Checking seatbelt model...")
            _sb.is_ready()
        except Exception:
            pass
    _prog(8, "processing", "Processing video frames...")

    tracks: dict[int, dict] = {}
    frames_processed = 0
    raw_detections = 0
    peak_simultaneous = 0
    confidence_values: list[float] = []
    zone_peak: dict[str, int] = defaultdict(int)
    zone_passed: dict[str, set] = defaultdict(set)
    prev_side: dict[tuple, float] = {}
    used_fallback = False

    t_read = 0.0
    t_infer = 0.0
    t_proc = 0.0
    t_cross = 0.0
    t_write = 0.0
    t_crop = 0.0
    _loop_t0 = time.perf_counter()
    _loop_last_log = _loop_t0

    try:
        while frames_processed < limit:
            t_r0 = time.perf_counter()
            ok, frame = capture.read()
            t_read += time.perf_counter() - t_r0
            if not ok:
                print(f"[vd] capture.read() returned False at frames_processed={frames_processed} (EOF or error)", flush=True)
                break
            t_i0 = time.perf_counter()
            detections = _predict(frame, conf, imgsz=profile["imgsz"], track=True)
            if video_source == "animated" and len(detections) < 2:
                fallback = _fallback_detect(frame)
                if fallback:
                    used_fallback = True
                    detections = fallback
            t_infer += time.perf_counter() - t_i0

            t_p0 = time.perf_counter()
            raw_detections += len(detections)
            confidence_values.extend(d["confidence"] for d in detections)
            peak_simultaneous = max(peak_simultaneous, len(detections))

            live_counts: dict[str, int] = defaultdict(int)
            has_motorcycle = any(d.get("label") == "motorcycle" for d in detections)
            persons_for_helmet = None
            helmet_dets_for_frame = None
            if has_motorcycle:
                try:
                    t_h0 = time.perf_counter()
                    persons_for_helmet = _predict_persons(frame, conf, imgsz=profile["imgsz"])
                    helmet_dets_for_frame = _predict_helmet(frame, imgsz=profile["imgsz"])
                    t_infer += (time.perf_counter() - t_h0)  # count extra predicts into infer bucket
                except Exception:
                    persons_for_helmet = None
                    helmet_dets_for_frame = []
            for detection in detections:
                tid = detection.get("track_id")
                if tid is None:
                    continue
                track = tracks.setdefault(tid, {"classes": Counter(), "frames": 0, "first": frames_processed,
                                                "last": frames_processed, "best_conf": 0.0, "bbox": detection["bbox"],
                                                "best_frame": frames_processed, "crop": None,
                                                "crossings": {}, "first_centroid": None, "last_centroid": None,
                                                "crop_path": None, "centroids": [], "first_bbox": detection["bbox"]})
                track["classes"][detection["label"]] += 1
                track["frames"] += 1
                track["last"] = frames_processed
                if detection["confidence"] > track["best_conf"]:
                    track["best_conf"] = detection["confidence"]
                    track["best_frame"] = frames_processed
                    x1, y1, x2, y2 = [int(v) for v in detection["bbox"]]
                    crop = frame[max(0, y1):max(1, y2), max(0, x1):max(1, x2)]
                    if crop.size:
                        t_c0 = time.perf_counter()
                        crop_name = f"track_{tid}.jpg"
                        cv2.imwrite(str(crops_dir / crop_name), crop)
                        t_crop += time.perf_counter() - t_c0
                        track["crop"] = f"/media/uploads/processed/crops/{crop_name}"
                        track["crop_path"] = str(crops_dir / crop_name)
                    if detection.get("label") == "motorcycle":
                        try:
                            track["helmet"] = _evaluate_helmet(detection["bbox"], persons_for_helmet, helmet_dets_for_frame, frame.shape)
                        except Exception:
                            track["helmet"] = track.get("helmet") or {"status":"Uncertain","confidence":0.0,"rider_association":"error","evidence":"helmet evaluation failed"}
                track["bbox"] = detection["bbox"]
                live_counts[detection["label"]] += 1

                cx, cy = _centroid(detection["bbox"])
                if track["first_centroid"] is None:
                    track["first_centroid"] = (cx, cy)
                track["last_centroid"] = (cx, cy)
                track.setdefault("centroids", []).append((frames_processed, cx, cy))
                if len(track["centroids"]) > 60:
                    track["centroids"] = track["centroids"][-60:]
            t_proc += time.perf_counter() - t_p0

            t_x0 = time.perf_counter()
            for detection in detections:
                tid = detection.get("track_id")
                if tid is None:
                    continue
                track = tracks[tid]
                cx, cy = _centroid(detection["bbox"])
                for zone in (zones or []):
                    pts = zone["points"]
                    if zone.get("kind") == "line" and len(pts) >= 2:
                        line_name = zone.get("name")
                        key = (tid, line_name)
                        a, b = pts[0], pts[1]
                        ref_pt = (cx, cy)
                        ref_dist = _signed_dist_to_line(ref_pt, a, b)
                        ref_t = _project_t_along_segment(ref_pt, a, b)
                        bbox_h = max(1.0, float(detection["bbox"][3]) - float(detection["bbox"][1]))
                        tol_px = _line_cross_tolerance_px(bbox_h)
                        bbox_intersects = _bbox_intersects_segment(detection["bbox"], a, b, 0.0)
                        bbox_near = bbox_intersects or _bbox_near_segment(detection["bbox"], a, b, tol_px)
                        road_pt = ((float(detection["bbox"][0]) + float(detection["bbox"][2])) / 2.0,
                                   float(detection["bbox"][3]))
                        road_dist = _signed_dist_to_line(road_pt, a, b)
                        road_t = _project_t_along_segment(road_pt, a, b)
                        on_seg_window = (-0.05 <= ref_t <= 1.05)
                        if not on_seg_window:
                            seg_d = _point_to_segment_dist(ref_pt[0], ref_pt[1], a[0], a[1], b[0], b[1])
                            on_seg_window = seg_d <= tol_px
                        road_on_seg_window = (-0.05 <= road_t <= 1.05)
                        if not road_on_seg_window:
                            road_seg_d = _point_to_segment_dist(road_pt[0], road_pt[1], a[0], a[1], b[0], b[1])
                            road_on_seg_window = road_seg_d <= tol_px
                        samples = track.setdefault("_line_samples", {}).setdefault(line_name, [])
                        samples.append({
                            "frame": frames_processed, "dist": ref_dist, "point": ref_pt,
                            "t": ref_t, "bbox_intersects": bbox_intersects, "bbox_near": bbox_near,
                            "road_dist": road_dist, "road_point": road_pt, "road_t": road_t,
                        })
                        if len(samples) > LINE_CROSS_MOTION_WINDOW + 4:
                            del samples[0]
                        # Diagnostic-only evidence (does not affect crossing decisions).
                        diag = track.setdefault("_line_diag", {}).setdefault(line_name, {
                            "min_abs_signed_dist": None,
                            "min_signed_dist": None,
                            "max_signed_dist": None,
                            "min_abs_dist_frame": None,
                            "bbox_intersected_ever": False,
                            "bbox_near_ever": False,
                            "centroid_crossed": False,
                            "centroid_cross_kind": None,
                            "road_contact_crossed": False,
                            "road_cross_kind": None,
                            "movement_gate_passed_ever": False,
                            "segment_intersection_centroid_ever": False,
                            "segment_intersection_road_ever": False,
                            "samples_seen": 0,
                            "first_sample_frame": None,
                            "last_sample_frame": None,
                        })
                        diag["samples_seen"] += 1
                        if diag["first_sample_frame"] is None:
                            diag["first_sample_frame"] = int(frames_processed)
                        diag["last_sample_frame"] = int(frames_processed)
                        ad = abs(float(ref_dist))
                        if diag["min_abs_signed_dist"] is None or ad < diag["min_abs_signed_dist"]:
                            diag["min_abs_signed_dist"] = float(ad)
                            diag["min_abs_dist_frame"] = int(frames_processed)
                        sd = float(ref_dist)
                        if diag["min_signed_dist"] is None or sd < diag["min_signed_dist"]:
                            diag["min_signed_dist"] = sd
                        if diag["max_signed_dist"] is None or sd > diag["max_signed_dist"]:
                            diag["max_signed_dist"] = sd
                        if bbox_intersects:
                            diag["bbox_intersected_ever"] = True
                        if bbox_near:
                            diag["bbox_near_ever"] = True
                        dpts = track.setdefault("_line_diag_points", {}).setdefault(line_name, [])
                        # Keep relevant samples: near/interesting frames + sparse context.
                        keep_point = bool(bbox_intersects or bbox_near or ad <= max(30.0, tol_px * 2.0) or (len(dpts) < 6) or (len(dpts) % 10 == 0))
                        if keep_point:
                            dpts.append({
                                "frame": int(frames_processed),
                                "t_s": round(float(frames_processed) / float(fps or 1.0), 4),
                                "ref_point": [round(float(ref_pt[0]), 2), round(float(ref_pt[1]), 2)],
                                "ref_dist": round(float(ref_dist), 3),
                                "road_point": [round(float(road_pt[0]), 2), round(float(road_pt[1]), 2)],
                                "road_dist": round(float(road_dist), 3),
                                "bbox_intersects": bool(bbox_intersects),
                                "bbox_near": bool(bbox_near),
                                "on_seg_window": bool(on_seg_window),
                                "road_on_seg_window": bool(road_on_seg_window),
                            })
                            if len(dpts) > 120:
                                # compact: keep first 10, last 80, and every 4th of middle
                                mid = dpts[10:-80]
                                mid = mid[::4]
                                dpts[:] = dpts[:10] + mid + dpts[-80:]
                        prev = prev_side.get(key)
                        crossed = False
                        cross_time = None
                        if line_name not in track["crossings"] and prev is not None:
                            prev_frame, prev_dist, prev_pt = prev[0], prev[1], prev[2]
                            prev_road_dist = prev[3] if len(prev) > 3 else None
                            total, crosswise, span = _crossing_motion(samples, a, b)
                            moved = (total >= LINE_CROSS_MIN_TRACK_MOTION_PX and
                                     crosswise >= LINE_CROSS_MIN_CROSSWISE_PX and span >= 2.0)
                            diag = track.setdefault("_line_diag", {}).setdefault(line_name, {})
                            if moved:
                                diag["movement_gate_passed_ever"] = True
                            if moved and on_seg_window:
                                if prev_dist * ref_dist < 0:
                                    cross_time = _interp_crossing_time(prev_frame, prev_dist, frames_processed, ref_dist)
                                    crossed = True
                                    diag["centroid_crossed"] = True
                                    diag["centroid_cross_kind"] = "signed_distance_interpolation"
                                elif ref_dist == 0 and prev_dist != 0:
                                    cross_time = float(frames_processed)
                                    crossed = True
                                    diag["centroid_crossed"] = True
                                    diag["centroid_cross_kind"] = "exact_zero"
                                # Segment intersection fallback: consecutive reference points may
                                # straddle the finite line segment even when signed-distance
                                # interpolation is ambiguous near endpoints.
                                elif (not crossed) and prev_pt is not None:
                                    if _segments_intersect(prev_pt, ref_pt, a, b):
                                        diag["segment_intersection_centroid_ever"] = True
                                        cross_time = float(frames_processed)
                                        crossed = True
                                        diag["centroid_crossed"] = True
                                        diag["centroid_cross_kind"] = "segment_intersection"
                                    else:
                                        # record that we checked when near? no-op
                                        pass
                            # Road-contact-point crossing (bottom-center of bbox). This catches
                            # cases where centroid reference misses but the vehicle's road contact
                            # clearly crosses the measurement line (perspective / bbox shape).
                            if (not crossed and line_name not in track["crossings"] and
                                    line_name not in track.get("_road_crossings", {}) and
                                    moved and road_on_seg_window and prev_road_dist is not None):
                                road_ok = bbox_near or on_seg_window or abs(road_dist) <= tol_px
                                if road_ok:
                                    if prev_road_dist * road_dist < 0:
                                        road_cross_time = _interp_crossing_time(prev_frame, prev_road_dist, frames_processed, road_dist)
                                        track.setdefault("_road_crossings", {})[line_name] = float(road_cross_time)
                                        diag["road_contact_crossed"] = True
                                        diag["road_cross_kind"] = "signed_distance_interpolation"
                                    elif road_dist == 0 and prev_road_dist != 0:
                                        track.setdefault("_road_crossings", {})[line_name] = float(frames_processed)
                                        diag["road_contact_crossed"] = True
                                        diag["road_cross_kind"] = "exact_zero"
                                    elif len(prev) > 4 and prev[4] is not None and _segments_intersect(prev[4], road_pt, a, b):
                                        diag["segment_intersection_road_ever"] = True
                                        track.setdefault("_road_crossings", {})[line_name] = float(frames_processed)
                                        diag["road_contact_crossed"] = True
                                        diag["road_cross_kind"] = "segment_intersection"
                        if crossed and cross_time is not None:
                            zone_passed[line_name].add(tid)
                            track["crossings"][line_name] = float(cross_time)
                        elif line_name not in track["crossings"]:
                            candidate = _provisional_crossing_time(samples, a, b, tol_px)
                            if candidate is not None:
                                track.setdefault("_provisional_crossings", {})[line_name] = float(candidate)
                                diag = track.setdefault("_line_diag", {}).setdefault(line_name, {})
                                diag["provisional_crossing_candidate"] = True
                        prev_side[key] = (frames_processed, ref_dist, ref_pt, road_dist, road_pt)
                        track["_prev_centroid_for_cross"] = (cx, cy)
                    elif zone.get("kind") == "zone":
                        if _point_in_polygon((cx, cy), pts):
                            zone_passed[zone.get("name")].add(tid)
            for zone in (zones or []):
                if zone.get("kind") == "zone":
                    inside = sum(1 for d in detections if _point_in_polygon(_centroid(d["bbox"]), zone["points"]))
                    zone_peak[zone.get("name")] = max(zone_peak[zone.get("name")], inside)
            t_cross += time.perf_counter() - t_x0

            t_w0 = time.perf_counter()
            writer.write(_draw(frame, detections, zones=zones, counts={k: len(v) for k, v in zone_passed.items()}))
            t_write += time.perf_counter() - t_w0
            frames_processed += 1
            if frames_processed % 50 == 0:
                now = time.perf_counter()
                dt = now - _loop_last_log
                elapsed = now - _loop_t0
                rate = 50.0 / dt if dt > 0 else 0.0
                avg = frames_processed / elapsed if elapsed > 0 else 0.0
                print(
                    f"[vd] progress frame={frames_processed}/{limit} (+50 in {dt:.2f}s, inst~{rate:.2f}fps, avg~{avg:.2f}fps) "
                    f"elapsed={elapsed:.1f}s tracks={len(tracks)} raw_det={raw_detections} "
                    f"stage_s read={t_read:.2f} infer={t_infer:.2f} proc={t_proc:.2f} cross={t_cross:.2f} write={t_write:.2f} crop={t_crop:.2f}",
                    flush=True,
                )
                if limit > 0:
                    # map 8..92 to frame processing range
                    frac = min(1.0, frames_processed / float(limit))
                    pct = int(8 + frac * 84)
                    _prog(pct, "processing", f"Processing frame {frames_processed}/{limit}...")
                _loop_last_log = now
    finally:
        capture.release()
        writer.release()
        if frames_processed == 0:
            processed.unlink(missing_ok=True)
            raise DetectionError("No video frames could be processed.")
        loop_elapsed = time.perf_counter() - _loop_t0
        print(
            f"[vd] loop_done frames={frames_processed} limit={limit} loop_elapsed_s={loop_elapsed:.2f} "
            f"avg_fps={frames_processed/loop_elapsed if loop_elapsed>0 else 0:.2f} "
            f"sums: read={t_read:.2f} infer={t_infer:.2f} proc={t_proc:.2f} cross={t_cross:.2f} write={t_write:.2f} crop={t_crop:.2f}",
            flush=True,
        )

    t_pair0 = time.perf_counter()
    _prog(92, "postprocess", "Finalizing tracks and crossings...")
    stitch_line_names = []
    if calibration and calibration.get("mode") == "two_line":
        stitch_line_names = list(calibration.get("lines") or [])[:2]
    for tid, track in tracks.items():
        final_crossings = dict(track["crossings"])
        for line_name, timestamp in (track.get("_road_crossings") or {}).items():
            final_crossings.setdefault(line_name, float(timestamp))
        for line_name, timestamp in (track.get("_provisional_crossings") or {}).items():
            final_crossings.setdefault(line_name, float(timestamp))
        track["_final_crossings"] = final_crossings
        for line_name in final_crossings:
            zone_passed[line_name].add(tid)
    paired_info = None
    if len(stitch_line_names) == 2:
        paired_info = _merge_fragment_crossings(tracks, stitch_line_names)

    # Diagnostic summary for speed/crossing coverage (evidence for debugging; does not affect counts).
    _speed_diag = {
        "tracks_total": len(tracks),
        "valid_tracks_ge_min_frames": sum(1 for t in tracks.values() if t.get("frames",0) >= MIN_TRACK_FRAMES),
        "line_names": stitch_line_names,
        "crossed_line_1": 0,
        "crossed_line_2": 0,
        "crossed_both": 0,
        "crossed_only_line_1": 0,
        "crossed_only_line_2": 0,
        "crossed_none": 0,
        "measured_speed_eligible": 0,
        "rejection_reasons": {},
    }
    _track_speed_diagnostics = []
    if len(stitch_line_names) == 2:
        ln1, ln2 = stitch_line_names
        for tid, track in tracks.items():
            if track.get("frames",0) < MIN_TRACK_FRAMES:
                continue
            crossings_for_speed = track.get("_paired_crossings") or track.get("_final_crossings") or track.get("crossings", {})
            has1 = ln1 in crossings_for_speed
            has2 = ln2 in crossings_for_speed
            if has1: _speed_diag["crossed_line_1"] += 1
            if has2: _speed_diag["crossed_line_2"] += 1
            reason = None
            classification = None
            if has1 and has2:
                _speed_diag["crossed_both"] += 1
                dt = abs(crossings_for_speed[ln2] - crossings_for_speed[ln1]) / fps if fps else 0
                sk = speed_kmh_fn(float(calibration.get("distance_m") or 0), dt) if calibration else None
                if sk is None:
                    reason = "invalid_elapsed_time_or_distance"
                    classification = "invalid_elapsed_time_or_distance"
                else:
                    reason = "measured"
                    classification = "valid_measured"
                    _speed_diag["measured_speed_eligible"] += 1
            elif has1 and not has2:
                _speed_diag["crossed_only_line_1"] += 1
                reason = "crossed_line_1_only_missing_line_2"
                classification = "crossed_line_1_only"
            elif has2 and not has1:
                _speed_diag["crossed_only_line_2"] += 1
                reason = "crossed_line_2_only_missing_line_1"
                classification = "crossed_line_2_only"
            else:
                _speed_diag["crossed_none"] += 1
                # Try to explain why: did it get near line samples?
                samples1 = (track.get("_line_samples") or {}).get(ln1) or []
                samples2 = (track.get("_line_samples") or {}).get(ln2) or []
                near1 = any(s.get("bbox_near") or s.get("bbox_intersects") or abs(float(s.get("dist", 9999))) <= 30 for s in samples1)
                near2 = any(s.get("bbox_near") or s.get("bbox_intersects") or abs(float(s.get("dist", 9999))) <= 30 for s in samples2)
                if not samples1 and not samples2:
                    reason = "no_line_samples_recorded"
                elif near1 or near2:
                    reason = "near_line_but_no_confirmed_crossing"
                else:
                    reason = "trajectory_never_reached_line_segment"
                classification = reason
            _speed_diag["rejection_reasons"][reason] = _speed_diag["rejection_reasons"].get(reason, 0) + 1

            def _line_evidence(_ln):
                d = (track.get("_line_diag") or {}).get(_ln) or {}
                samples = (track.get("_line_samples") or {}).get(_ln) or []
                pts = (track.get("_line_diag_points") or {}).get(_ln) or []
                # derive min/max signed dist from samples if diag missing
                dists = [float(s.get("dist")) for s in samples if s.get("dist") is not None]
                road_dists = [float(s.get("road_dist")) for s in samples if s.get("road_dist") is not None]
                return {
                    "min_abs_signed_dist": d.get("min_abs_signed_dist", min((abs(x) for x in dists), default=None)),
                    "min_abs_dist_frame": d.get("min_abs_dist_frame"),
                    "min_signed_dist": d.get("min_signed_dist", min(dists, default=None)),
                    "max_signed_dist": d.get("max_signed_dist", max(dists, default=None)),
                    "min_road_signed_dist": min(road_dists, default=None),
                    "max_road_signed_dist": max(road_dists, default=None),
                    "centroid_crossed": bool(d.get("centroid_crossed")),
                    "centroid_cross_kind": d.get("centroid_cross_kind"),
                    "road_contact_crossed": bool(d.get("road_contact_crossed")),
                    "road_cross_kind": d.get("road_cross_kind"),
                    "bbox_intersected_ever": bool(d.get("bbox_intersected_ever")),
                    "bbox_near_ever": bool(d.get("bbox_near_ever")),
                    "movement_gate_passed_ever": bool(d.get("movement_gate_passed_ever")),
                    "segment_intersection_centroid_ever": bool(d.get("segment_intersection_centroid_ever")),
                    "segment_intersection_road_ever": bool(d.get("segment_intersection_road_ever")),
                    "provisional_crossing_candidate": bool(d.get("provisional_crossing_candidate")),
                    "samples_seen": d.get("samples_seen", len(samples)),
                    "first_sample_frame": d.get("first_sample_frame"),
                    "last_sample_frame": d.get("last_sample_frame"),
                    "trajectory_samples": pts[-60:],  # bounded
                }

            _track_speed_diagnostics.append({
                "track_id": int(tid),
                "class": _majority_class(track),
                "first_frame": int(track.get("first", 0)),
                "last_frame": int(track.get("last", 0)),
                "frames_seen": int(track.get("frames", 0)),
                "crossed_lines": list(crossings_for_speed.keys()),
                "line_crossing_times_s": {k: round(float(v), 4) for k,v in crossings_for_speed.items()},
                "speed_kmh": None,  # filled below if measured
                "final_classification": classification,
                "rejection_reason": reason,
                "lines": {
                    ln1: _line_evidence(ln1),
                    ln2: _line_evidence(ln2),
                },
            })
        # fill measured speeds for diagnostics
        for td in _track_speed_diagnostics:
            tid = td["track_id"]
            track = tracks.get(tid)
            if not track: continue
            crossings_for_speed = track.get("_paired_crossings") or track.get("_final_crossings") or track.get("crossings", {})
            if len(stitch_line_names)==2 and stitch_line_names[0] in crossings_for_speed and stitch_line_names[1] in crossings_for_speed:
                dt = abs(crossings_for_speed[stitch_line_names[1]] - crossings_for_speed[stitch_line_names[0]]) / fps if fps else 0
                sk = speed_kmh_fn(float(calibration.get("distance_m") or 0), dt) if calibration else None
                td["speed_kmh"] = round(max(0.0, min(sk, 300.0)), 1) if sk is not None else None
                td["measured_elapsed_s"] = round(dt, 4)
    # Save diagnostic-only JSON (new timestamped file; never overwrite).
    _diag_path = None
    try:
        import json as _json, time as _time
        logs_dir = paths.DATA_DIR / 'logs'
        logs_dir.mkdir(parents=True, exist_ok=True)
        ts = _time.strftime('%Y%m%d_%H%M%S')
        _diag_path = logs_dir / f"speed_track_diagnostics_{ts}.json"
        # avoid overwrite
        if _diag_path.exists():
            _diag_path = logs_dir / f"speed_track_diagnostics_{ts}_{int(_time.time()*1000)%100000}.json"
        diag_payload = {
            "generated_at": _time.strftime('%Y-%m-%dT%H:%M:%SZ', _time.gmtime()),
            "source_video": str(filename),
            "calibration": calibration,
            "speed_limit": speed_limit,
            "fps": fps,
            "frames_processed": frames_processed,
            "line_names": stitch_line_names,
            "summary": _speed_diag,
            "tracks": _track_speed_diagnostics,
        }
        _diag_path.write_text(_json.dumps(diag_payload, ensure_ascii=False, indent=2), encoding='utf-8')
        _speed_diag["diagnostics_json"] = str(_diag_path)
        print(f"[vd] speed diagnostics saved {_diag_path} tracks={len(_track_speed_diagnostics)}", flush=True)
    except Exception as _diag_exc:
        _speed_diag["diagnostics_json_error"] = str(_diag_exc)[:300]
        print(f"[vd] speed diagnostics save failed: {_diag_exc}", flush=True)
    t_pair = time.perf_counter() - t_pair0
    print(f"[vd] postprocess fragment_pairing_s={t_pair:.3f} stitch_lines={stitch_line_names} paired_groups={len(paired_info) if paired_info else 0}", flush=True)

    valid_tracks = [t for t in tracks.values() if t["frames"] >= MIN_TRACK_FRAMES]
    valid_track_count = len(valid_tracks)
    final_tracks = []
    _post_t0 = time.perf_counter()
    _anpr_total = 0.0
    _seatbelt_total = 0.0
    _anpr_n = 0
    _anpr_skipped = 0
    _seatbelt_n = 0
    _anpr_budget_s = max(0.0, float(anpr_time_budget_s or 0.0))
    _anpr_deadline = _post_t0 + _anpr_budget_s if _anpr_budget_s > 0 else None
    print(f"[vd] postprocess tracks_total={len(tracks)} valid_tracks={valid_track_count} seatbelt_enabled={bool(seatbelt)} anpr_budget_s={_anpr_budget_s:g}", flush=True)
    _prog(93, "postprocess", f"Analyzing {valid_track_count} tracked vehicles...")
    for _i, (tid, track) in enumerate(tracks.items()):
        if track["frames"] < MIN_TRACK_FRAMES:
            continue
        if len(final_tracks) == 0:
            print(f"[vd] postprocess first_valid_track tid={tid}", flush=True)
        _analysed_now = len(final_tracks) + 1
        if _analysed_now % 5 == 0 or _analysed_now == valid_track_count:
            _progress_pct = 93 + min(3, int((_analysed_now / max(1, valid_track_count)) * 3))
            _progress_msg = f"Analyzing tracked vehicles ({_analysed_now}/{valid_track_count})..."
            if _anpr_deadline is not None and time.perf_counter() >= _anpr_deadline:
                _progress_msg += " Plate OCR time limit reached; remaining plates unavailable."
            _prog(_progress_pct, "postprocess", _progress_msg)
        majority = track["classes"].most_common(1)[0][0]
        speed_kmh = None
        measurement_status = "Unavailable"
        crossings_for_speed = track.get("_paired_crossings") or track.get("_final_crossings") or track["crossings"]
        if calibration:
            mode = calibration.get("mode")
            if mode == "two_line" and calibration.get("distance_m"):
                names = calibration.get("lines") or []
                if len(names) >= 2 and names[0] in crossings_for_speed and names[1] in crossings_for_speed:
                    # Speed is a magnitude: the gap between the two line crossings is the same
                    # whether the vehicle crosses line A then B or line B then A.
                    dt = abs(crossings_for_speed[names[1]] - crossings_for_speed[names[0]]) / fps if fps else 0
                    speed_kmh = speed_kmh_fn(float(calibration["distance_m"]), dt)
                    measurement_status = "Measured" if speed_kmh is not None else "Not enough data"
                else:
                    measurement_status = "Not enough data"
            elif mode == "pixel" and calibration.get("pixel_scale") and track["first_centroid"] and track["last_centroid"]:
                dx = track["last_centroid"][0] - track["first_centroid"][0]
                dy = track["last_centroid"][1] - track["first_centroid"][1]
                dist_m = (dx * dx + dy * dy) ** 0.5 * float(calibration["pixel_scale"])
                dt = (track["last"] - track["first"]) / fps if fps else 0
                speed_kmh = speed_kmh_fn(dist_m, dt)
                measurement_status = "Estimated" if speed_kmh is not None else "Not enough data"
            else:
                measurement_status = "Not enough data"
        if speed_kmh is not None:
            speed_kmh = round(max(0.0, min(speed_kmh, 300.0)), 1)
        plate = {"text": "No Plate Detected", "confidence": 0.0, "status": "No Plate Detected", "raw_text": ""}
        if track.get("crop_path"):
            if _anpr_deadline is not None and time.perf_counter() >= _anpr_deadline:
                _anpr_skipped += 1
                plate = {"text": "OCR Unavailable", "confidence": 0.0, "status": "OCR Unavailable", "raw_text": ""}
            else:
                try:
                    from . import anpr
                    _t = time.perf_counter()
                    plate = anpr.read_plate(track["crop_path"])
                    _anpr_total += (time.perf_counter() - _t)
                    _anpr_n += 1
                except Exception:
                    plate = {"text": "OCR Unavailable", "confidence": 0.0, "status": "OCR Unavailable", "raw_text": ""}
        seatbelt_result = {"status": "Not checked", "confidence": 0.0, "occupant": "n/a", "evidence": "Seatbelt check not enabled for this run"}
        if seatbelt:
            if track.get("crop_path"):
                try:
                    from . import seatbelt as seatbelt_mod
                    _t = time.perf_counter()
                    seatbelt_result = seatbelt_mod.check(track["crop_path"]) or seatbelt_result
                    _seatbelt_total += (time.perf_counter() - _t)
                    _seatbelt_n += 1
                except Exception:
                    seatbelt_result = {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "seatbelt check failed"}
            else:
                seatbelt_result = {"status": "Not Applicable", "confidence": 0.0, "occupant": "unknown", "evidence": "no vehicle crop available"}
        seatbelt_status = seatbelt_result.get("status", "Not checked")
        wrong_way = _evaluate_wrong_way(track, zones, fps)
        helmet = track.get('helmet') if majority == 'motorcycle' else None
        speed_verified, speed_violation_status, speed_violation_reason = _speed_violation_decision(
            speed_kmh=speed_kmh,
            measurement_status=measurement_status,
            speed_limit=speed_limit,
            track_frames=track["frames"],
            calibration_mode=(calibration or {}).get("mode") if calibration else None,
        )
        final_tracks.append({
            "track_id": tid, "class": majority, "frames": track["frames"],
            "best_conf": round(track["best_conf"], 4), "bbox": track["bbox"],
            "first_frame": track["first"], "last_frame": track["last"],
            "timestamp_s": round(track["last"] / fps, 2) if fps else 0.0,
            "crop": track.get("crop"),
            "crossed_lines": list(crossings_for_speed.keys()),
            "speed_kmh": speed_kmh,
            "measurement_status": measurement_status,
            "speed_violation_status": speed_violation_status,
            "speed_violation_reason": speed_violation_reason,
            "violation": bool(speed_verified),
            "plate": plate.get("text", "No Plate Detected"), "plate_conf": plate.get("confidence", 0.0), "plate_status": plate.get("status", "No Plate Detected"),
            "plate_raw": plate.get("raw_text", ""),
            "seatbelt": seatbelt_status,
            "seatbelt_status": seatbelt_result.get("status", seatbelt_status),
            "seatbelt_confidence": seatbelt_result.get("confidence"),
            "seatbelt_occupant": seatbelt_result.get("occupant"),
            "seatbelt_evidence": seatbelt_result.get("evidence", ""),
            "movement_direction": wrong_way["direction"],
            "allowed_direction": wrong_way["allowed_direction"],
            "wrong_way_status": wrong_way["status"],
            "wrong_way_confidence": wrong_way["confidence"],
            "wrong_way_zone": wrong_way["zone"],
            "wrong_way_evidence": wrong_way["evidence"],
            "helmet_status": (helmet or {}).get('status', 'Model Unavailable' if majority=='motorcycle' else 'N/A'),
            "helmet_confidence": (helmet or {}).get('confidence'),
            "helmet_rider_association": (helmet or {}).get('rider_association', 'n/a'),
            "helmet_evidence": (helmet or {}).get('evidence', ''),
        })
    _post_elapsed = time.perf_counter() - _post_t0
    print(f"[vd] postprocess tracks_done elapsed={_post_elapsed:.2f}s anpr_n={_anpr_n} anpr_s={_anpr_total:.2f} anpr_skipped={_anpr_skipped} seatbelt_n={_seatbelt_n} seatbelt_s={_seatbelt_total:.2f}", flush=True)
    _prog(96, "postprocess", "Building detection summary...")
    counts = _summarise_tracks(final_tracks)
    avg_conf = float(np.mean(confidence_values)) if confidence_values else 0.0
    reliability, reliability_note = _reliability(final_tracks, avg_conf)
    if frames_processed and not final_tracks:
        reliability = "Low"
        strict_hint = (
            f" The detection confidence threshold was {conf:.2f}, which is very strict; "
            "lower it or leave it blank for the default 0.35 and re-run."
            if conf >= 0.7 else ""
        )
        reliability_note = (
            f"0 vehicles counted: {raw_detections} raw detection(s) across {frames_processed} frames, "
            f"{len(tracks)} unique track ID(s), {valid_track_count} track(s) lasting the required "
            f"{MIN_TRACK_FRAMES}+ frames.{strict_hint}"
        )
    elif used_fallback:
        reliability = "Low"
        reliability_note = "OpenCV fallback detector was used (few YOLO detections); counts are lower reliability."

    duration_used = frames_processed / fps if fps else 0.0
    zones_report = []
    for zone in (zones or []):
        name = zone.get("name")
        passed = len(zone_passed.get(name, set()))
        flow_pcu_h = round(passed / (duration_used / 3600.0), 1) if duration_used else 0.0
        # Simple density by observed flow per lane (configurable later); keep transparent.
        lanes_n = max(1, int(zone.get("lanes", 1) or 1))
        vc = round((flow_pcu_h / (1800.0 * lanes_n)), 4)
        if vc < 0.3:
            density = "Low"
        elif vc < 0.6:
            density = "Medium"
        elif vc < 0.85:
            density = "High"
        else:
            density = "Very High"
        zones_report.append({
            "name": name, "kind": zone.get("kind"), "road": zone.get("road"), "lane": zone.get("lane"),
            "vehicles_passed": passed,
            "peak_waiting": zone_peak.get(name, 0),
            "class_breakdown": _summarise_tracks([t for t in final_tracks if t["track_id"] in zone_passed.get(name, set())]),
            "est_vehicles_per_hour": flow_pcu_h,
            "flow_pcu_h": flow_pcu_h,
            "vc": vc,
            "density": density,
        })

    overall = {
        "total_unique": sum(counts.values()), "by_class": counts,
        "peak_simultaneous": peak_simultaneous, "duration_s": round(duration_used, 2),
        "frames_processed": frames_processed,
        "raw_detections": raw_detections, "unique_track_ids": len(tracks),
        "valid_tracks": valid_track_count, "confidence_threshold": round(conf, 4),
        "anpr_time_budget_s": round(_anpr_budget_s, 1),
        "anpr_ocr_processed": _anpr_n, "anpr_ocr_skipped": _anpr_skipped,
        "speed_measurement_diagnostics": _speed_diag,
    }
    _anpr_note = ""
    if _anpr_skipped:
        _anpr_note = (
            f" Plate OCR safety time limit reached after {_anpr_budget_s:g}s; {_anpr_skipped} plate(s) marked unavailable."
        )
    summary = DetectionSummary(
        source_type="video",
        total_vehicles=sum(counts.values()),
        car_count=counts["car"], motorcycle_count=counts["motorcycle"],
        bus_count=counts["bus"], truck_count=counts["truck"], other_count=counts["other"],
        avg_confidence=round(avg_conf, 4), frames_processed=frames_processed,
        original_filename=filename, stored_path=str(original), processed_path=str(processed),
        media_url=f"/media/uploads/{original_name}",
        processed_url=f"/media/uploads/processed/{processed_name}",
        width=width, height=height, scene_type=scene_type, video_source=video_source,
        reliability=reliability, reliability_note=reliability_note,
        zones_report=zones_report, overall=overall, tracks=final_tracks,
        notes=(
            f"Unique tracked vehicles: {sum(counts.values())} (cars {counts['car']}, motorcycles "
            f"{counts['motorcycle']}, buses {counts['bus']}, trucks {counts['truck']}, other {counts['other']}). "
            f"Reliability: {reliability} — {reliability_note}{_anpr_note}"
        ),
    )
    total_s = time.perf_counter() - t0_total
    summary.processing_ms = round(total_s * 1000, 2)
    print(f"[vd] TOTAL analyse_video_s={total_s:.2f} (includes open/model/load overhead above)", flush=True)
    _prog(98, "finalizing", "Detection summary ready...")
    return summary