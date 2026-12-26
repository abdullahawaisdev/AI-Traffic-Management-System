"""Supervisor: keep AITMS alive and auto-select a working uvicorn config.

If a healthy backend already serves the configured port, this supervisor exits
cleanly instead of starting a duplicate that would exit rc=3 on the occupied
port. Otherwise it tries several configurations in the foreground, keeps the
first that stays up, forwards backend logs to the same CMD window, then
restarts with it. Logs supervisor events to data/logs/supervisor.log.

Ctrl+C: when this supervisor started and owns the uvicorn child, it requests a
graceful shutdown, waits for FastAPI/Uvicorn cleanup, and confirms exit. It
never terminates an independently owned pre-existing backend.
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
LOG = BACKEND.parent / "data" / "logs" / "supervisor.log"
DEFAULT_PORT = 8000
DEFAULT_HOST = "127.0.0.1"

CONFIGS = [
    ["--loop", "asyncio"],
    ["--loop", "none"],
    ["--http", "h11"],
    ["--loop", "none", "--http", "h11"],
    [],
]

_CHILD_PROC: subprocess.Popen | None = None
_CHILD_OWNED = False
_STOP_REQUESTED = False


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now().isoformat()}  {msg}\n")


def _health_url(host: str, port: int) -> str:
    return f"http://{host}:{port}/api/health"


def backend_healthy(host: str, port: int) -> bool:
    """Return True when an AITMS server already serves the configured port."""
    try:
        with urllib.request.urlopen(_health_url(host, port), timeout=3) as response:
            if getattr(response, "status", 200) != 200:
                return False
            return b'"status":"ok"' in response.read()
    except Exception:
        return False


def _popen_kwargs() -> dict:
    # Foreground/live logs in the same CMD window. Keep child in same console
    # so Ctrl+C naturally reaches uvicorn; supervisor handles ownership/cleanup.
    return {
        "cwd": str(BACKEND),
        "stdout": None,
        "stderr": None,
    }


def _start_uvicorn(host: str, port: int, args: list[str]) -> subprocess.Popen:
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        host,
        "--port",
        str(port),
        *args,
    ]
    log(f"starting uvicorn pid_pending cmd={' '.join(cmd)}")
    return subprocess.Popen(cmd, **_popen_kwargs())


def _wait_for_exit(proc: subprocess.Popen, timeout_s: float) -> int | None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        rc = proc.poll()
        if rc is not None:
            return rc
        time.sleep(0.25)
    return proc.poll()


def _graceful_stop(proc: subprocess.Popen, *, reason: str) -> int | None:
    """Gracefully stop a managed child started by this supervisor only."""
    global _STOP_REQUESTED
    _STOP_REQUESTED = True
    if proc.poll() is not None:
        return proc.returncode

    print(f"[supervisor] {reason}")
    print("[supervisor] Stopping backend gracefully...")
    log(f"graceful stop requested reason={reason} pid={proc.pid}")

    # The child runs in the same console, so Ctrl+C usually reaches it directly.
    # Give it a moment to exit cleanly before sending any extra signal.
    rc = _wait_for_exit(proc, timeout_s=3)
    if rc is not None:
        log(f"child exited during grace window rc={rc} pid={proc.pid}")
        return rc

    signal_sent = False
    try:
        if os.name == "nt":
            # CTRL_BREAK can only target a child started in a new process group.
            # Our managed child shares the console so Ctrl+C is the normal path;
            # do not use taskkill or other global process termination.
            if proc.poll() is None:
                # Best-effort: some Python builds accept CTRL_C_EVENT for same-group
                # children; ignore if unsupported.
                try:
                    proc.send_signal(getattr(signal, "CTRL_C_EVENT", signal.SIGINT))
                    signal_sent = True
                except Exception:
                    signal_sent = False
        else:
            proc.send_signal(signal.SIGINT)
            signal_sent = True
    except Exception as e:
        log(f"graceful signal failed pid={proc.pid} err={e!r}")
    if signal_sent:
        log(f"graceful signal sent pid={proc.pid}")
    else:
        log(f"no extra signal sent; waiting for managed child pid={proc.pid} to exit")

    print("[supervisor] Waiting for backend cleanup/shutdown...")
    rc = _wait_for_exit(proc, timeout_s=20)
    if rc is not None:
        log(f"child exited after graceful shutdown rc={rc} pid={proc.pid}")
        return rc

    # Last resort only after timeout; scoped to the managed child PID.
    print("[supervisor] Graceful shutdown timed out; sending last-resort terminate to managed backend process only...")
    log(f"graceful timeout; terminating managed child pid={proc.pid}")
    try:
        proc.terminate()
    except Exception as e:
        log(f"terminate failed pid={proc.pid} err={e!r}")
    rc = _wait_for_exit(proc, timeout_s=5)
    if rc is not None:
        return rc

    print("[supervisor] Managed backend still did not exit; sending final kill to managed child only...")
    log(f"terminate timeout; killing managed child pid={proc.pid}")
    try:
        proc.kill()
    except Exception as e:
        log(f"kill failed pid={proc.pid} err={e!r}")
    return _wait_for_exit(proc, timeout_s=5)


def _port_release_hint(host: str, port: int) -> str:
    if backend_healthy(host, port):
        return f"port {port} is still serving /api/health (another process may own it)."
    return f"port {port} is no longer serving /api/health."


def try_config(host: str, port: int, args: list[str]):
    """Start uvicorn; return Popen if alive after 10s, else None."""
    global _CHILD_PROC, _CHILD_OWNED
    proc = _start_uvicorn(host, port, args)
    _CHILD_PROC = proc
    _CHILD_OWNED = True
    log(f"started candidate config={args} pid={proc.pid}")
    try:
        for _ in range(20):
            time.sleep(0.5)
            rc = proc.poll()
            if rc is not None:
                log(f"config {args} exited rc={rc} pid={proc.pid}")
                _CHILD_PROC = None
                _CHILD_OWNED = False
                return None
        # 10s elapsed and still alive
        return proc
    except KeyboardInterrupt:
        _graceful_stop(proc, reason="Ctrl+C received during startup probe.")
        raise


def _install_signal_handlers() -> None:
    def _handle(signum, _frame):
        global _STOP_REQUESTED
        _STOP_REQUESTED = True
        # Convert to KeyboardInterrupt flow for consistent cleanup.
        raise KeyboardInterrupt()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _handle)
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    global _CHILD_PROC, _CHILD_OWNED
    _install_signal_handlers()
    parser = argparse.ArgumentParser(description="Run AITMS uvicorn under a small supervisor.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    ns = parser.parse_args(argv)
    host = ns.host
    port = ns.port

    log(f"supervisor start host={host} port={port}")
    print(f"[supervisor] AITMS supervisor starting for http://{host}:{port}")
    print(f"[supervisor] Supervisor log: {LOG}")

    if backend_healthy(host, port):
        msg = (
            f"AITMS is already running and healthy at {_health_url(host, port)}. "
            "This supervisor will not start another uvicorn, does not own that backend, "
            "and Ctrl+C in this window will NOT stop it. "
            "To see live backend logs, use the CMD window that originally started that backend "
            f"or inspect {LOG} / data/logs for historical supervisor events."
        )
        log("existing healthy backend detected; not starting another uvicorn; ownership not claimed")
        print(f"[supervisor] {msg}\n")
        return 0

    chosen = None
    proc = None
    try:
        for args in CONFIGS:
            # A server may have been started by another launcher while we were probing.
            if backend_healthy(host, port):
                log("backend became healthy during config selection; not starting another uvicorn")
                print("[supervisor] AITMS became healthy during startup checks; leaving the existing server alone.\n")
                print("[supervisor] This supervisor does not own that backend and will not stop it on Ctrl+C.")
                return 0
            proc = try_config(host, port, args)
            if proc is not None:
                chosen = args
                log(f"working config: {args} pid={proc.pid}")
                print(f"[supervisor] Using working config: {args or ['(default)']}")
                print(f"[supervisor] Managed backend PID: {proc.pid}")
                print("[supervisor] Backend logs are live in this CMD window. Press Ctrl+C for graceful shutdown.\n")
                break
    except KeyboardInterrupt:
        print("[supervisor] Startup interrupted by Ctrl+C.")
        print(f"[supervisor] {_port_release_hint(host, port)}")
        return 130

    if chosen is None or proc is None:
        msg = (
            "No uvicorn config stayed up; check whether another AITMS server already owns "
            f"port {port}. Run diagnose_imports.py only when /api/health is down."
        )
        log(msg)
        print(msg)
        return 3

    crashes = 0
    try:
        while True:
            rc = proc.wait()
            _CHILD_PROC = None
            _CHILD_OWNED = False
            log(f"uvicorn exited rc={rc}")
            if _STOP_REQUESTED:
                print("[supervisor] Backend stopped.")
                print(f"[supervisor] {_port_release_hint(host, port)}")
                return 0 if rc == 0 else rc
            if rc == 0:
                log("clean shutdown")
                print("[supervisor] Backend exited cleanly.")
                return 0
            crashes += 1
            if crashes >= 10:
                log(f"10 crashes with config {chosen}; stopping")
                print(f"[supervisor] Backend crashed {crashes} times; stopping supervisor.")
                return rc
            print(f"[supervisor] Backend exited {rc}; restart {crashes}/10 in 2s ...\n")
            time.sleep(2)
            if backend_healthy(host, port):
                log("healthy backend detected before restart; not starting duplicate")
                print("[supervisor] A healthy backend was detected before restart; leaving it alone.")
                print("[supervisor] This supervisor does not own that backend.")
                return 0
            proc = _start_uvicorn(host, port, chosen)
            _CHILD_PROC = proc
            _CHILD_OWNED = True
            log(f"restarted uvicorn pid={proc.pid} config={chosen}")
            print(f"[supervisor] Restarted managed backend PID: {proc.pid}")
    except KeyboardInterrupt:
        if proc is not None and _CHILD_OWNED:
            rc = _graceful_stop(proc, reason="Ctrl+C / stop signal received. Shutdown requested by user.")
            print("[supervisor] Backend stopped." if rc is not None else "[supervisor] Backend stop requested; process state unknown.")
            print(f"[supervisor] {_port_release_hint(host, port)}")
            log(f"supervisor exit after ctrl+c rc={rc}")
            return 0
        print("[supervisor] Stop requested, but no managed backend child is owned by this supervisor.")
        print("[supervisor] No backend process was terminated.")
        log("stop received with no owned child; no action")
        return 130
    finally:
        # Safety: only touch the child we started.
        if _CHILD_PROC is not None and _CHILD_OWNED and _CHILD_PROC.poll() is None and not _STOP_REQUESTED:
            log(f"supervisor finalizing with owned child still running pid={_CHILD_PROC.pid}; leaving running (no forced kill)")
            print("[supervisor] Warning: supervisor exiting unexpectedly; owned child state was not force-killed.")


if __name__ == "__main__":
    sys.exit(main())
