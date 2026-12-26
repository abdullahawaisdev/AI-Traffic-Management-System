"""ANPR: license-plate OCR on vehicle crops using EasyOCR (offline, CPU).

Never invents text: unreadable/low-confidence results are labelled as such.
"""
from __future__ import annotations

import re

_PLATE_RE = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{3,11}$")
_READER = None


def _reader():
    global _READER
    if _READER is None:
        try:
            import easyocr  # imported lazily so detection works without OCR
        except Exception:
            return None
        _READER = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _READER


def _clean(text: str) -> str:
    return re.sub(r"[^A-Z0-9 ]", "", text.upper()).strip()


def _preprocess(image_path: str):
    import cv2
    img = cv2.imread(image_path)
    if img is None:
        return None
    h, w = img.shape[:2]
    # focus on lower part where plate usually appears
    crop = img[int(h * 0.45):h, 0:w]
    if crop.size == 0:
        crop = img
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    gray = cv2.bilateralFilter(gray, 7, 50, 50)
    eq = cv2.equalizeHist(gray)
    _, thr = cv2.threshold(eq, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return [crop, gray, eq, thr]


def read_plate(image_path: str) -> dict:
    """Return {text, confidence, bbox, status, raw_text}.
    status: Readable | Low Confidence | Unreadable | No Plate Detected | OCR Unavailable
    """
    reader = _reader()
    if reader is None:
        return {"text": "OCR Unavailable", "confidence": 0.0, "bbox": None, "status": "OCR Unavailable", "raw_text": ""}
    try:
        variants = _preprocess(image_path)
    except Exception:
        variants = None
    if not variants:
        variants = [image_path]

    best = None
    best_raw = ""
    saw_text = False
    for img in variants:
        try:
            results = reader.readtext(img, detail=1)
        except Exception:
            continue
        for item in results:
            bbox, text, conf = item[0], item[1], float(item[2])
            raw = str(text).strip()
            cleaned = _clean(raw)
            if raw:
                saw_text = True
            if not cleaned or len(cleaned) < 4:
                continue
            if not _PLATE_RE.match(cleaned):
                continue
            score = conf + (0.05 if any(ch.isdigit() for ch in cleaned) and any(ch.isalpha() for ch in cleaned) else 0)
            if best is None or score > best[1]:
                best = (cleaned, score, conf, bbox)
                best_raw = raw
    if best is None:
        status = "Unreadable" if saw_text else "No Plate Detected"
        return {"text": status, "confidence": 0.0, "bbox": None, "status": status, "raw_text": best_raw}
    cleaned, _score, conf, bbox = best
    status = "Readable" if conf >= 0.6 else "Low Confidence"
    return {
        "text": cleaned if status == "Readable" else cleaned,
        "confidence": round(conf, 3),
        "bbox": bbox,
        "status": status,
        "raw_text": best_raw,
    }


__all__ = ["read_plate"]