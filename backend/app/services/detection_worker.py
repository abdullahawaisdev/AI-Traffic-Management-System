"""Detection worker: runs YOLO/ANPR/seat-belt in a SEPARATE process.

Invoked as: python detection_worker.py <input_json> <output_json>
Writes a JSON result (ok + summary, or error + traceback). A native crash in
torch/OpenCV/ultralytics/easyocr kills only this process, never the web server.
"""
from __future__ import annotations

import dataclasses
import json
import os
import sys
import time
import traceback
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _write_progress(path: str | None, payload: dict) -> None:
    if not path:
        return
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass


def main() -> int:
    input_json, output_json = sys.argv[1], sys.argv[2]
    opts = json.load(open(input_json, encoding="utf-8"))
    progress_path = opts.get("progress_path")
    job_id = opts.get("job_id")
    try:
        _write_progress(progress_path, {
            "job_id": job_id,
            "status": "running",
            "stage": "init",
            "percent": 2,
            "message": "Starting detection...",
            "updated_at": time.time(),
        })
        # Ensure OpenCV can find OpenH264 for H.264 output (best-effort, no install).
        try:
            from app.core import paths as _paths
            _dll = _paths.PROJECT_ROOT / "openh264-2.7.0-win64.dll"
            if _dll.exists():
                os.environ.setdefault("OPENH264_LIBRARY", str(_dll))
                # OpenCV's FFmpeg backend looks in the process CWD; worker cwd is backend/.
                _cwd_dll = Path.cwd() / _dll.name
                if not _cwd_dll.exists():
                    import shutil as _shutil
                    _shutil.copy2(_dll, _cwd_dll)
        except Exception:
            pass
        from app.ai import vehicle_detection as vd

        data = Path(opts["data_path"]).read_bytes()
        kind = opts["kind"]

        def _progress_cb(pct: int, stage: str, message: str) -> None:
            _write_progress(progress_path, {
                "job_id": job_id,
                "status": "running",
                "stage": stage,
                "percent": max(2, min(98, int(pct))),
                "message": message,
                "updated_at": time.time(),
            })

        if kind == "image":
            _progress_cb(10, "processing", "Processing image...")
            summary = vd.analyse_image(
                data, opts["filename"], confidence=opts.get("confidence"),
                scene_type=opts.get("scene_type", "intersection"),
                video_source=opts.get("video_source", "real"),
                zones=opts.get("zones"),
            )
            _progress_cb(95, "finalizing", "Finalizing results...")
        else:
            summary = vd.analyse_video(
                data, opts["filename"], confidence=opts.get("confidence"),
                scene_type=opts.get("scene_type", "intersection"),
                video_source=opts.get("video_source", "real"),
                zones=opts.get("zones"), calibration=opts.get("calibration"),
                speed_limit=opts.get("speed_limit", 80), seatbelt=opts.get("seatbelt", False),
                progress_callback=_progress_cb,
                anpr_time_budget_s=opts.get("anpr_time_budget_s", vd.ANPR_TIME_BUDGET_S),
            )
            _progress_cb(95, "finalizing", "Finalizing results...")
        payload = dataclasses.asdict(summary)
        payload["detections"] = payload.get("detections", [])[:500]
        _write_progress(progress_path, {
            "job_id": job_id,
            "status": "running",
            "stage": "finalizing",
            "percent": 98,
            "message": "Saving results...",
            "updated_at": time.time(),
        })
        json.dump({"ok": True, "summary": payload}, open(output_json, "w", encoding="utf-8"))
        _write_progress(progress_path, {
            "job_id": job_id,
            "status": "completed",
            "stage": "done",
            "percent": 100,
            "message": "Complete.",
            "updated_at": time.time(),
        })
        return 0
    except Exception as exc:
        _write_progress(progress_path, {
            "job_id": job_id,
            "status": "failed",
            "stage": "error",
            "percent": -1,
            "message": str(exc)[:300],
            "updated_at": time.time(),
            "error": str(exc)[:500],
        })
        json.dump(
            {"ok": False, "error": str(exc), "traceback": traceback.format_exc()},
            open(output_json, "w", encoding="utf-8"),
        )
        return 0


if __name__ == "__main__":
    sys.exit(main())