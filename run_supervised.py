"""Supervisor: keep AITMS alive and auto-select a working uvicorn config.

If a healthy backend already serves PORT, this supervisor exits cleanly instead
of starting a duplicate that would exit rc=3 on the occupied port. Otherwise it
tries several configurations, keeps the first that stays up, then restarts with
it. Logs to data/logs/supervisor.log.
"""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
LOG = BACKEND.parent / "data" / "logs" / "supervisor.log"
PORT = "8000"
BASE = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", PORT]

CONFIGS = [
    ["--loop", "asyncio"],
    ["--loop", "none"],
    ["--http", "h11"],
    ["--loop", "none", "--http", "h11"],
    [],
]


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now().isoformat()}  {msg}\n")


def backend_healthy() -> bool:
    """Return True when an AITMS server already serves the configured port."""
    try:
        url = f"http://127.0.0.1:{PORT}/api/health"
        with urllib.request.urlopen(url, timeout=3) as response:
            if getattr(response, "status", 200) != 200:
                return False
            return b'"status":"ok"' in response.read()
    except Exception:
        return False


def try_config(args: list[str]):
    """Start uvicorn; return Popen if alive after 10s, else None."""
    proc = subprocess.Popen(BASE + args, cwd=str(BACKEND))
    time.sleep(10)
    if proc.poll() is None:
        return proc
    log(f"config {args} exited rc={proc.returncode}")
    return None


def main() -> int:
    log("supervisor start")
    if backend_healthy():
        log("existing healthy backend detected; not starting another uvicorn")
        print("[supervisor] AITMS is already running and healthy; leaving the existing server alone.\n")
        return 0
    chosen = None
    for args in CONFIGS:
        # A server may have been started by another launcher while we were probing.
        if backend_healthy():
            log("backend became healthy during config selection; not starting another uvicorn")
            print("[supervisor] AITMS became healthy; leaving the existing server alone.\n")
            return 0
        proc = try_config(args)
        if proc is not None:
            chosen = args
            log(f"working config: {args}")
            print(f"[supervisor] using working config: {args or ['(default)']}\n")
            break
    if chosen is None:
        msg = (
            "no uvicorn config stayed up; check whether another AITMS server already owns "
            f"port {PORT}. Run diagnose_imports.py only when /api/health is down."
        )
        log(msg)
        print(msg)
        return 3

    crashes = 0
    while True:
        rc = proc.wait()
        log(f"uvicorn exited rc={rc}")
        if rc == 0:
            log("clean shutdown")
            return 0
        crashes += 1
        if crashes >= 10:
            log(f"10 crashes with config {chosen}; stopping")
            return rc
        print(f"[supervisor] exited {rc}; restart {crashes}/10 in 2s ...\n")
        time.sleep(2)
        proc = subprocess.Popen(BASE + chosen, cwd=str(BACKEND))


if __name__ == "__main__":
    sys.exit(main())