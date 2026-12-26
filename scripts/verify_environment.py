"""Verify that the local environment can run AITMS."""
from __future__ import annotations

import importlib
import os
import platform
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

REQUIRED_MODULES = [
    "fastapi",
    "uvicorn",
    "pydantic",
    "pydantic_settings",
    "sqlalchemy",
    "alembic",
    "numpy",
    "pandas",
    "scipy",
    "sklearn",
    "joblib",
    "cv2",
    "torch",
    "torchvision",
    "ultralytics",
    "jwt",
    "httpx",
    "multipart",
    "email_validator",
    "psutil",
]


def main() -> int:
    failures = 0
    print("AITMS environment verification")
    print("=" * 52)
    print(f"Project root : {PROJECT_ROOT}")
    print(f"Python       : {sys.version.split()[0]}")
    print(f"Executable   : {sys.executable}")
    print(f"Platform     : {platform.platform()}")
    print(f"Virtual env  : {os.environ.get('VIRTUAL_ENV') or '(not active)'}")
    print()

    major, minor = sys.version_info[:2]
    if (major, minor) < (3, 11):
        print(f"[FAIL] Python {major}.{minor} is too old; 3.11+ is required (3.14 recommended).")
        failures += 1
    else:
        print(f"[PASS] Python {major}.{minor} is supported.")

    if sys.version_info[:2] != (3, 14):
        print("[WARN] This project targets Python 3.14; other versions are not the tested baseline.")

    for name in REQUIRED_MODULES:
        try:
            module = importlib.import_module(name)
            version = getattr(module, "__version__", "")
            print(f"[PASS] {name:<20} {version}")
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {name:<20} {exc.__class__.__name__}: {exc}")
            failures += 1

    print()
    try:
        from app.core import paths as app_paths

        app_paths.ensure_runtime_directories()
        print("[PASS] Runtime directories are present.")
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] Runtime directories: {exc}")
        failures += 1

    frontend = PROJECT_ROOT / "frontend" / "index.html"
    if frontend.exists():
        print("[PASS] Frontend entry point exists.")
    else:
        print("[FAIL] frontend/index.html is missing.")
        failures += 1

    if sys.version_info >= (3, 8):
        try:
            import sqlite3

            print(f"[PASS] SQLite {sqlite3.sqlite_version}")
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] SQLite: {exc}")
            failures += 1

    print()
    if failures:
        print(f"RESULT: {failures} problem(s) found.")
        return 1
    print("RESULT: environment looks ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
