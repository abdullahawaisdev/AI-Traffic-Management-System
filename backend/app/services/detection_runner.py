"""Run a detection job in a separate worker process (crash isolation)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from ..ai import vehicle_detection
from ..core import paths

BACKEND_DIR = Path(__file__).resolve().parents[2]
WORKER = Path(__file__).resolve().parent / "detection_worker.py"
DIAG_DIR = Path(tempfile.gettempdir()) / "aitms_diag"
PROGRESS_DIR = Path(tempfile.gettempdir()) / "aitms_progress"


def _safe_key(value: str | None) -> str:
    raw = str(value or "").strip()
    # progress keys are filenames like '<jobid>.json'
    if raw.lower().endswith(".json"):
        raw = raw[:-5]
    return "".join(ch for ch in raw if ch.isalnum() or ch in ("-", "_"))[:80]


def progress_path_for(key: str) -> Path:
    safe = _safe_key(key)
    return (PROGRESS_DIR / f"{safe}.json").resolve()


def _write_progress(path: Path, payload: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def read_progress(key: str) -> dict:
    raw = str(key or "").strip()
    candidates = []
    safe = _safe_key(raw)
    if safe:
        candidates.append(progress_path_for(safe))
    # Backward/compat: accept raw basename like '<id>.json' and also '<id>json' legacy bug.
    if raw.lower().endswith('.json'):
        safe2 = _safe_key(raw[:-5])
        if safe2:
            candidates.append(progress_path_for(safe2))
    # As a last resort, allow direct safe filename under PROGRESS_DIR.
    base = PROGRESS_DIR.resolve()
    for name in (raw, os.path.basename(raw)):
        name = _safe_key(name)
        if name:
            candidates.append((PROGRESS_DIR / f"{name}.json").resolve())
    seen = set()
    for p in candidates:
        try:
            rp = str(p)
            if rp in seen:
                continue
            seen.add(rp)
            if base not in p.parents and p != base:
                continue
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {"status": "running", "stage": "unknown", "percent": -1, "message": "Reading progress..."}
    return {"status": "unknown", "stage": "unknown", "percent": -1, "message": "No progress yet"}


def _tail_file(path: Path, limit: int = 8000) -> str:
    try:
        if path.exists():
            data = path.read_bytes()
            return data[-limit:].decode("utf-8", errors="replace")
    except Exception:
        pass
    return ""


def _monitor(proc: subprocess.Popen[bytes], *, started: float, timeout_s: int, progress_path: Path, progress_key: str,
             input_json: Path, output_json: Path, data_path: Path, meta_json: Path, stdout_path: Path, stderr_path: Path) -> None:
    try:
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            elapsed = time.perf_counter() - started
            diag_kept = None
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=10)
            except Exception:
                pass
            try:
                DIAG_DIR.mkdir(parents=True, exist_ok=True)
                tag = time.strftime("%Y%m%d_%H%M%S")
                diag_kept = DIAG_DIR / f"timeout_{tag}_{progress_key[:8]}"
                diag_kept.mkdir(parents=True, exist_ok=True)
                for src, name in ((input_json, "input.json"), (output_json, "output_partial.json"), (progress_path, "progress.json"), (meta_json, "meta.json"), (stdout_path, "worker_stdout.txt"), (stderr_path, "worker_stderr.txt")):
                    try:
                        if src.exists():
                            shutil.copy2(src, diag_kept / name)
                    except Exception:
                        pass
                (diag_kept / "note.txt").write_text(
                    f"Worker timed out after {timeout_s}s (elapsed {elapsed:.1f}s).\n",
                    encoding="utf-8",
                )
            except Exception:
                diag_kept = None
            stderr_tail = _tail_file(stderr_path)
            msg = f"Detection worker timed out after {timeout_s} seconds."
            if diag_kept:
                msg += f" Diagnostic files preserved in {diag_kept}."
            _write_progress(progress_path, {
                "status": "failed", "stage": "timeout", "percent": -1,
                "message": msg, "updated_at": time.time(), "progress_key": progress_key,
                "error": (stderr_tail[-500:] or msg),
            })
            return

        prog = read_progress(progress_key)
        if prog.get("status") in ("completed", "failed"):
            return
        if proc.returncode != 0:
            stderr_tail = _tail_file(stderr_path)
            _write_progress(progress_path, {
                "status": "failed", "stage": "error", "percent": -1,
                "message": f"Detection worker exited with code {proc.returncode}.",
                "updated_at": time.time(), "progress_key": progress_key,
                "error": (stderr_tail[-500:] or f"exit code {proc.returncode}"),
            })
            return
        if not output_json.exists():
            # finalize() removes both the output and progress files immediately
            # after a successful save. If that cleanup already happened, do not
            # recreate a misleading failed progress record.
            if not progress_path.exists():
                return
            latest = read_progress(progress_key)
            if latest.get("status") in ("completed", "failed"):
                return
            stderr_tail = _tail_file(stderr_path)
            _write_progress(progress_path, {
                "status": "failed", "stage": "error", "percent": -1,
                "message": "Detection worker exited without producing output.",
                "updated_at": time.time(), "progress_key": progress_key,
                "error": (stderr_tail[-500:] or "no output"),
            })
    except Exception:
        try:
            _write_progress(progress_path, {
                "status": "failed", "stage": "error", "percent": -1,
                "message": "Detection worker monitor failed.", "updated_at": time.time(), "progress_key": progress_key,
            })
        except Exception:
            pass


def start(kind: str, data: bytes, filename: str, options: dict, meta: dict | None = None) -> dict:
    suffix = Path(filename).suffix.lower()
    paths.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    opts = dict(options or {})
    job_id = _safe_key(opts.get("job_id")) or uuid.uuid4().hex
    data_path = paths.UPLOAD_DIR / f"job_{job_id}{suffix}"
    data_path.write_bytes(data)
    input_json = Path(tempfile.gettempdir()) / f"aitms_job_{job_id}.json"
    output_json = Path(tempfile.gettempdir()) / f"aitms_job_{job_id}.out.json"
    meta_json = Path(tempfile.gettempdir()) / f"aitms_jobmeta_{job_id}.json"
    stdout_path = Path(tempfile.gettempdir()) / f"aitms_job_{job_id}.stdout.log"
    stderr_path = Path(tempfile.gettempdir()) / f"aitms_job_{job_id}.stderr.log"
    PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
    progress_path = PROGRESS_DIR / f"{job_id}.json"
    progress_key = progress_path.name

    opts["progress_path"] = str(progress_path)
    opts["job_id"] = job_id
    payload = {"kind": kind, "data_path": str(data_path), "filename": filename, **opts}
    input_json.write_text(json.dumps(payload), encoding="utf-8")

    meta_payload = {
        "job_id": job_id,
        "kind": kind,
        "filename": filename,
        "data_path": str(data_path),
        "input_json": str(input_json),
        "output_json": str(output_json),
        "progress_path": str(progress_path),
        "progress_key": progress_key,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
        "meta": meta or {},
        "started_at": time.time(),
    }
    meta_json.write_text(json.dumps(meta_payload), encoding="utf-8")
    _write_progress(progress_path, {
        "job_id": job_id, "status": "running", "stage": "init", "percent": 1,
        "message": "Queued...", "updated_at": time.time(), "progress_key": progress_key,
    })

    dll = paths.PROJECT_ROOT / "openh264-2.7.0-win64.dll"
    backend_dll = paths.BACKEND_DIR / dll.name
    if dll.exists() and not backend_dll.exists():
        try:
            shutil.copy2(dll, backend_dll)
        except Exception:
            pass
    env = {**os.environ, "OPENH264_LIBRARY": os.environ.get("OPENH264_LIBRARY") or str(dll)}
    stdout_f = open(stdout_path, "w", encoding="utf-8", errors="replace")
    stderr_f = open(stderr_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(
        [sys.executable, str(WORKER), str(input_json), str(output_json)],
        cwd=str(BACKEND_DIR),
        stdout=stdout_f,
        stderr=stderr_f,
        env=env,
    )
    try:
        stdout_f.close()
    except Exception:
        pass
    try:
        stderr_f.close()
    except Exception:
        pass

    t = threading.Thread(
        target=_monitor,
        kwargs=dict(proc=proc, started=time.perf_counter(), timeout_s=1800, progress_path=progress_path, progress_key=progress_key,
                    input_json=input_json, output_json=output_json, data_path=data_path, meta_json=meta_json,
                    stdout_path=stdout_path, stderr_path=stderr_path),
        daemon=True,
    )
    t.start()
    return {"job_id": job_id, "progress_key": progress_key, "meta_key": meta_json.name}


def finalize(meta_key: str) -> dict:
    if not meta_key or "/" in meta_key or "\\" in meta_key or ".." in meta_key:
        raise vehicle_detection.DetectionError("Invalid job reference.", status_code=400)
    meta_json_path = (Path(tempfile.gettempdir()) / meta_key).resolve()
    base = Path(tempfile.gettempdir()).resolve()
    if base not in meta_json_path.parents and meta_json_path != base:
        raise vehicle_detection.DetectionError("Invalid job reference.", status_code=400)
    if not meta_json_path.exists():
        raise vehicle_detection.DetectionError("Detection job not found or expired.", status_code=404)

    meta = json.loads(meta_json_path.read_text(encoding="utf-8"))
    progress_path = Path(meta["progress_path"])
    progress_key = meta.get("progress_key") or progress_path.name
    output_json = Path(meta["output_json"])
    input_json = Path(meta["input_json"])
    data_path = Path(meta["data_path"])

    prog = read_progress(progress_key)
    status = str(prog.get("status") or "")
    if status == "failed":
        msg = str(prog.get("message") or prog.get("error") or "Detection failed")
        for p in (input_json, data_path, meta_json_path):
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass
        raise vehicle_detection.DetectionError(msg, status_code=500)

    if not output_json.exists():
        if status == "completed":
            raise vehicle_detection.DetectionError("Detection output missing after completion.", status_code=500)
        raise vehicle_detection.DetectionError("Detection is not complete yet.", status_code=409)

    result = json.loads(output_json.read_text(encoding="utf-8"))
    if not result.get("ok"):
        msg = str(result.get("error") or "Detection failed")
        for p in (input_json, data_path, output_json, meta_json_path):
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass
        raise vehicle_detection.DetectionError(f"Detection failed: {msg}", status_code=500)

    summary = result["summary"]
    summary["_progress_key"] = progress_key
    summary["_job_id"] = meta.get("job_id")
    summary["_meta"] = meta.get("meta") or {}

    for p in (input_json, data_path, output_json, meta_json_path):
        try:
            p.unlink(missing_ok=True)
        except Exception:
            pass
    return summary


def cleanup_progress(progress_key: str) -> None:
    safe = _safe_key(progress_key)
    if not safe:
        return
    try:
        (PROGRESS_DIR / f"{safe}.json").unlink(missing_ok=True)
    except Exception:
        pass


# Backward-compatible blocking run (legacy callers/tests/scripts)
def run(kind: str, data: bytes, filename: str, options: dict) -> dict:
    info = start(kind, data, filename, options)
    meta_key = info["meta_key"]
    progress_key = info["progress_key"]
    deadline = time.time() + 1800
    while time.time() < deadline:
        time.sleep(0.5)
        prog = read_progress(progress_key)
        if prog.get("status") in ("completed", "failed"):
            break
    return finalize(meta_key)


__all__ = ["start", "finalize", "cleanup_progress", "run", "read_progress", "progress_path_for", "PROGRESS_DIR"]
