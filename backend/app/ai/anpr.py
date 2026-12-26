"""ANPR: license-plate OCR on vehicle crops using EasyOCR (offline, CPU).

Never invents text: unreadable/low-confidence results are labelled as such.
"""
from __future__ import annotations

import re
import time

_PLATE_RE = re.compile(r"^[A-Z0-9][A-Z0-9 \-]{3,11}$")
_READER = None
# Conservative early-exit: only skip remaining variants when OCR already found a
# valid plate candidate with confidence clearly above the existing "Readable"
# threshold (0.6). This avoids unnecessary readtext() calls on easy plates while
# keeping fallback variants for uncertain/noisy reads.
_STRONG_READ_CONFIDENCE = 0.85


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


def _prepare_crop(image_path: str):
    """Load image and return the lower-region crop used for OCR preprocessing.

    Kept separate from _preprocess() so callers/benchmarks can reuse the same
    base crop and so expensive variants can be generated lazily.
    """
    import cv2
    img = cv2.imread(image_path)
    if img is None:
        return None
    h, w = img.shape[:2]
    # focus on lower part where plate usually appears
    crop = img[int(h * 0.45):h, 0:w]
    if crop.size == 0:
        crop = img
    return crop


def _preprocess(image_path: str):
    """Return OCR variants in priority order.

    Order is evidence-based (saved Highway det-88 crop profiling): gray/thr are
    the most useful first-pass variants. crop/eq are kept as fallbacks for cases
    where earlier variants see no text or only uncertain candidates.
    """
    crop = _prepare_crop(image_path)
    if crop is None:
        return []
    return list(_iter_variants(crop))


def _iter_variants(crop):
    """Yield variants lazily to avoid unnecessary preprocessing/OCR work.

    The caller may stop early when there is no text signal or when a clearly
    readable plate has already been found.
    """
    import cv2
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    gray = cv2.bilateralFilter(gray, 7, 50, 50)
    yield ("gray", gray)

    eq = cv2.equalizeHist(gray)
    _, thr = cv2.threshold(eq, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    yield ("thr", thr)

    # Fallback variants (kept for uncertain/no-text edge cases).
    yield ("crop", crop)
    yield ("eq", eq)


def read_plate(image_path: str, *, early_exit: bool = True, return_stats: bool = False) -> dict:
    """Return {text, confidence, bbox, status, raw_text}.
    status: Readable | Low Confidence | Unreadable | No Plate Detected | OCR Unavailable
    """
    started = time.perf_counter()
    reader = _reader()
    if reader is None:
        result = {"text": "OCR Unavailable", "confidence": 0.0, "bbox": None, "status": "OCR Unavailable", "raw_text": ""}
        if return_stats:
            result["_stats"] = {"ocr_calls": 0, "variants_total": 0, "variants_used": 0, "early_exit": False, "ms": round((time.perf_counter() - started) * 1000, 2), "reason": "reader_unavailable"}
        return result
    try:
        crop = _prepare_crop(image_path)
    except Exception:
        crop = None

    best = None
    best_raw = ""
    saw_text = False
    ocr_calls = 0
    variants_used = 0
    early_exit_triggered = False
    early_exit_reason = ""
    if crop is None:
        variant_iter = [("image_path", image_path)]
        variants_total = 1
    else:
        variant_iter = _iter_variants(crop)
        variants_total = 4

    for name, img in variant_iter:
        variants_used += 1
        try:
            results = reader.readtext(img, detail=1)
            ocr_calls += 1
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
        # Conservative early exit: only when a valid plate candidate is already
        # clearly above the existing Readable threshold. Uncertain reads keep
        # trying remaining variants.
        if early_exit and best is not None and float(best[2]) >= _STRONG_READ_CONFIDENCE:
            early_exit_triggered = True
            early_exit_reason = f"strong_readable:{name}:{best[2]:.3f}"
            break
        # Evidence-based no-text skip: on saved Highway det-88 crops, when the
        # first two variants (gray, thr) produced no text boxes at all, later
        # variants also produced no text/valid candidates (0/44 cases). Stopping
        # here avoids wasting 2 extra EasyOCR calls on true no-plate crops while
        # preserving cases where any text was seen.
        if early_exit and (not saw_text) and variants_used >= 2:
            early_exit_triggered = True
            early_exit_reason = f"no_text_after_{variants_used}_variants:{name}"
            break
    if best is None:
        status = "Unreadable" if saw_text else "No Plate Detected"
        result = {"text": status, "confidence": 0.0, "bbox": None, "status": status, "raw_text": best_raw}
        if return_stats:
            result["_stats"] = {"ocr_calls": ocr_calls, "variants_total": variants_total, "variants_used": variants_used, "early_exit": early_exit_triggered, "ms": round((time.perf_counter() - started) * 1000, 2), "reason": early_exit_reason}
        return result
    cleaned, _score, conf, bbox = best
    status = "Readable" if conf >= 0.6 else "Low Confidence"
    result = {
        "text": cleaned if status == "Readable" else cleaned,
        "confidence": round(conf, 3),
        "bbox": bbox,
        "status": status,
        "raw_text": best_raw,
    }
    if return_stats:
        result["_stats"] = {"ocr_calls": ocr_calls, "variants_total": variants_total, "variants_used": variants_used, "early_exit": early_exit_triggered, "ms": round((time.perf_counter() - started) * 1000, 2), "reason": early_exit_reason}
    return result


__all__ = ["read_plate", "_preprocess", "_prepare_crop"]