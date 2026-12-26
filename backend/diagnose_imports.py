"""Import bisection: find which module aborts (exit 3) on this machine.

Run:  backend\\.venv\\Scripts\\python.exe diagnose_imports.py
Prints PASS/FAIL(abort) for each module. The one with rc=3 is the culprit.
"""
from __future__ import annotations

import subprocess
import sys

PY = sys.executable
MODULES = [
    "fastapi",
    "pydantic",
    "pydantic_core",
    "sqlalchemy",
    "alembic",
    "httpx",
    "h11",
    "anyio",
    "jwt",
    "cv2",
    "numpy",
    "torch",
    "ultralytics",
    "easyocr",
    "reportlab",
    "app.core.config",
    "app.core.database",
    "app.models",
    "app.api.auth",
    "app.api.maps",
    "app.api.routes",
    "app.api.traffic",
    "app.api.dashboard",
    "app.api.challan",
    "app.api.realworld",
    "app.api.system",
    "app.main",
]

print(f"venv python: {PY}\n")
for mod in MODULES:
    r = subprocess.run([PY, "-c", f"import {mod}"], capture_output=True, text=True)
    status = "PASS" if r.returncode == 0 else f"FAIL rc={r.returncode}"
    err = (r.stderr or "").strip().splitlines()
    tail = err[-1] if err else ""
    print(f"{status:10s} {mod}  {tail[:80]}")