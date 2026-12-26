"""Canonical project paths.

All paths are derived from the location of this file so that the project can be
moved or copied to another Windows computer without any machine-specific
configuration.  Environment variables may override the data directory for
testing, but the defaults always remain relative to the project root.
"""
from __future__ import annotations

import os
from pathlib import Path

# backend/app/core/paths.py -> backend/app/core -> backend/app -> backend -> project root
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]

BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"

DATA_DIR = Path(os.environ.get("AITMS_DATA_DIR", PROJECT_ROOT / "data")).resolve()
DATABASE_DIR = DATA_DIR / "database"
BACKUP_DIR = DATA_DIR / "backups"
UPLOAD_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = UPLOAD_DIR / "processed"
LOG_DIR = DATA_DIR / "logs"
MAP_DATA_DIR = DATA_DIR / "maps"
SAMPLE_DIR = DATA_DIR / "samples"

MODELS_DIR = PROJECT_ROOT / "models"
YOLO_DIR = MODELS_DIR / "yolo"
PREDICTION_DIR = MODELS_DIR / "prediction"

DATABASE_PATH = DATABASE_DIR / "traffic_management.db"
DEFAULT_MAP_JSON = MAP_DATA_DIR / "default_city_map.json"

DOCS_DIR = PROJECT_ROOT / "docs"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
TESTS_DIR = PROJECT_ROOT / "tests"
OFFLINE_WHEELHOUSE = PROJECT_ROOT / "offline_packages" / "wheelhouse"


def ensure_runtime_directories() -> None:
    """Create every runtime directory required by the application."""
    for directory in (
        DATA_DIR,
        DATABASE_DIR,
        BACKUP_DIR,
        UPLOAD_DIR,
        PROCESSED_DIR,
        LOG_DIR,
        MAP_DATA_DIR,
        SAMPLE_DIR,
        MODELS_DIR,
        YOLO_DIR,
        PREDICTION_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def project_relative(path: Path) -> str:
    """Return a POSIX-style path relative to the project root when possible."""
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)
