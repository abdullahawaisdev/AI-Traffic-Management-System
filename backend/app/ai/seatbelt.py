"""Seatbelt detection (optional, evidence-based).

No seatbelt model is bundled by default. When a compatible YOLO seatbelt model
is configured and weights are present, this module runs inference on a vehicle
crop and returns an evidence-based status. It NEVER fabricates a result.

Statuses: Seatbelt Detected | Seatbelt Not Detected | Uncertain | Model Unavailable | Not Applicable
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core import paths
from ..core.config import settings

_MODEL: dict[str, Any] = {"name": None, "model": None, "loaded": False}

# Candidate model (verified in audit, not downloaded automatically here):
# raj5517/safedrive-model (MIT, YOLOv8n object detection)
# classes include seatbelt_on / seatbelt_off (also eye/phone/cigarette classes).
CANDIDATE = {
    "name": "yolo_safedrive.pt",
    "source": "https://huggingface.co/raj5517/safedrive-model",
    "license": "MIT (raj5517/safedrive-model)",
    "classes_expected": ["seatbelt_on", "seatbelt_off"],
    "task": "object-detection",
}


def _model_path() -> Path:
    name = getattr(settings, "seatbelt_model_name", CANDIDATE["name"])
    p = paths.MODELS_DIR / name
    if p.exists():
        return p
    alt = paths.MODELS_DIR / "yolo" / name
    if alt.exists():
        return alt
    return p


def model_status() -> dict:
    p = _model_path()
    return {
        "configured": True,
        "model_name": p.name,
        "model_path": str(p),
        "available": p.exists(),
        "candidate_source": CANDIDATE["source"],
        "license": CANDIDATE["license"],
        "expected_classes": CANDIDATE["classes_expected"],
        "note": "Seatbelt detection is evidence-based; not-visible seatbelt is reported as Uncertain when appropriate. No automatic violation.",
    }


def _load():
    name = getattr(settings, "seatbelt_model_name", CANDIDATE["name"])
    if _MODEL.get("loaded") and _MODEL.get("name") == name:
        return _MODEL.get("model")
    _MODEL.update({"name": name, "model": None, "loaded": True})
    p = _model_path()
    if not p.exists():
        return None
    try:
        from ultralytics import YOLO
        _MODEL["model"] = YOLO(str(p))
    except Exception:
        _MODEL["model"] = None
    return _MODEL.get("model")


def _norm(name: str) -> str:
    n = str(name).lower().strip().replace(" ", "_").replace("-", "_")
    if "seatbelt" in n or "seat_belt" in n:
        if any(x in n for x in ["off", "no", "without", "not", "unfastened"]):
            return "seatbelt_off"
        if any(x in n for x in ["on", "with", "fastened", "wear"]):
            return "seatbelt_on"
    return n


def check(crop_path: str | None) -> dict:
    """Return evidence-based seatbelt result for a vehicle/occupant crop."""
    if not crop_path:
        return {"status": "Not Applicable", "confidence": 0.0, "occupant": "unknown", "evidence": "no crop available"}
    model = _load()
    if model is None:
        return {"status": "Model Unavailable", "confidence": 0.0, "occupant": "unknown", "evidence": "Seatbelt model weights not available; result not inferred"}
    try:
        import cv2
        img = cv2.imread(str(crop_path))
    except Exception:
        img = None
    if img is None:
        return {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "crop image could not be read"}
    h, w = img.shape[:2]
    if h < 40 or w < 40:
        return {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "vehicle crop too small/distant for seatbelt assessment"}
    conf = float(getattr(settings, "seatbelt_confidence", 0.35))
    try:
        results = model.predict(img, conf=conf, verbose=False, device="cpu")
    except Exception:
        return {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "seatbelt inference failed"}
    if not results or results[0].boxes is None:
        return {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "no seatbelt prediction from model"}
    names = results[0].names or {}
    dets = []
    for box in results[0].boxes:
        cid = int(box.cls.item())
        label = _norm(names.get(cid, cid))
        score = float(box.conf.item())
        dets.append({"label": label, "confidence": score, "bbox": [round(v,1) for v in box.xyxy[0].tolist()]})
    seatbelt = [d for d in dets if d["label"] in ("seatbelt_on", "seatbelt_off")]
    if not seatbelt:
        # No visible belt cue; do NOT claim not worn (could be occluded/tinted/dark).
        return {"status": "Uncertain", "confidence": 0.0, "occupant": "unknown", "evidence": "no visible seatbelt cue detected (occlusion/tint/angle may hide belt)"}
    best = max(seatbelt, key=lambda d: d["confidence"])
    if best["confidence"] < conf:
        return {"status": "Uncertain", "confidence": round(best["confidence"],3), "occupant": "unknown", "evidence": "seatbelt prediction confidence too low"}
    if best["label"] == "seatbelt_on":
        return {"status": "Seatbelt Detected", "confidence": round(best["confidence"],3), "occupant": "occupant (model)", "evidence": "model detected visible seatbelt cue"}
    # off
    return {"status": "Seatbelt Not Detected", "confidence": round(best["confidence"],3), "occupant": "occupant (model)", "evidence": "model detected no-seatbelt cue (not a confirmed violation; visibility dependent)"}


__all__ = ["check", "model_status"]
