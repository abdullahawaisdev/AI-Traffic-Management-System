"""System administration: settings, logs, backups, notes and diagnostics."""
from __future__ import annotations

import platform
import sys
from datetime import datetime, timedelta
from importlib import metadata

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..core import paths
from ..core.config import settings
from ..core.database import Base, get_db
from ..core.deps import get_current_user, require_admin
from ..models import AdministratorNote, AppSetting, SystemLog, User
from ..schemas.system import (
    BackupOut,
    NoteCreate,
    NoteOut,
    SettingOut,
    SettingUpdate,
)
from ..services import backup as backup_service
from ..services.logging_service import log_info
from ..services.serializers import iso
from ..utils.settings_store import DEFAULT_SETTINGS, get_setting, set_setting

router = APIRouter(prefix="/api/system", tags=["System"])

PACKAGE_NAMES = (
    "fastapi",
    "uvicorn",
    "pydantic",
    "sqlalchemy",
    "alembic",
    "numpy",
    "pandas",
    "scikit-learn",
    "torch",
    "torchvision",
    "ultralytics",
    "opencv-python-headless",
    "PyJWT",
)


@router.get("/info")
def info(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    database_file = paths.DATABASE_PATH
    packages = {}
    for name in PACKAGE_NAMES:
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    return {
        "app": {
            "name": settings.app_name,
            "short_name": settings.app_short_name,
            "version": settings.version,
            "environment": settings.environment,
        },
        "runtime": {
            "python": sys.version.split()[0],
            "python_executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "database": {
            "engine": "SQLite",
            "path": paths.project_relative(database_file),
            "exists": database_file.exists(),
            "size_bytes": database_file.stat().st_size if database_file.exists() else 0,
        },
        "packages": packages,
        "paths": {
            "project_root": str(paths.PROJECT_ROOT),
            "data_dir": paths.project_relative(paths.DATA_DIR),
            "upload_dir": paths.project_relative(paths.UPLOAD_DIR),
            "backup_dir": paths.project_relative(paths.BACKUP_DIR),
            "model_dir": paths.project_relative(paths.MODELS_DIR),
        },
        "features": {
            "realworld_requires_internet": True,
            "local_graph_offline": True,
            "google_maps_key_configured": bool(settings.google_maps_api_key),
            "self_registration": settings.allow_self_registration,
        },
        "counts": {
            "users": int(db.execute(select(func.count(User.id))).scalar_one()),
            "logs": int(db.execute(select(func.count(SystemLog.id))).scalar_one()),
            "notes": int(db.execute(select(func.count(AdministratorNote.id))).scalar_one()),
        },
    }


@router.get("/database")
def database_stats(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    tables = []
    for table in Base.metadata.sorted_tables:
        try:
            count = db.execute(select(func.count()).select_from(table)).scalar_one()
        except Exception:  # pragma: no cover - diagnostic endpoint must not fail
            count = None
        tables.append({"table": table.name, "rows": int(count) if count is not None else None})
    return {
        "engine": "SQLite",
        "path": paths.project_relative(paths.DATABASE_PATH),
        "size_bytes": paths.DATABASE_PATH.stat().st_size if paths.DATABASE_PATH.exists() else 0,
        "tables": tables,
    }


# ------------------------------------------------------------------- settings
@router.get("/settings", response_model=list[SettingOut])
def list_settings(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(AppSetting).order_by(AppSetting.key)).scalars().all()
    return [
        {
            "key": row.key,
            "value": row.value,
            "description": row.description,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


@router.put("/settings/{key}", response_model=SettingOut)
def update_setting(
    key: str,
    payload: SettingUpdate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    if key not in DEFAULT_SETTINGS:
        raise HTTPException(status_code=404, detail=f"Unknown setting '{key}'")
    # Validate JSON before persisting so the UI cannot corrupt structured settings.
    import json

    try:
        parsed = json.loads(payload.value)
    except ValueError:
        parsed = payload.value
    if key == "density_thresholds":
        if not isinstance(parsed, dict):
            raise HTTPException(status_code=422, detail="density_thresholds must be a JSON object")
        required = {"low_max", "moderate_max", "high_max"}
        if not required.issubset(parsed):
            raise HTTPException(
                status_code=422,
                detail="density_thresholds needs low_max, moderate_max and high_max",
            )
        try:
            values = {name: float(parsed[name]) for name in required}
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Threshold values must be numeric") from exc
        if not values["low_max"] < values["moderate_max"] < values["high_max"]:
            raise HTTPException(
                status_code=422, detail="Thresholds must increase: low < moderate < high"
            )
        parsed = values
    if key == "allow_registration":
        parsed = payload.value.strip().lower() in ("true", "1", "yes", "on")
    row = set_setting(db, key, parsed)
    log_info("Setting updated", key=key, value=parsed, actor=user.username)
    return {
        "key": row.key,
        "value": row.value,
        "description": row.description,
        "updated_at": row.updated_at,
    }


# -------------------------------------------------------------------- backups
@router.get("/backups", response_model=list[BackupOut])
def list_backups(_: User = Depends(require_admin)) -> list[dict]:
    return backup_service.list_backups()


@router.post("/backups", response_model=BackupOut, status_code=201)
def create_backup(
    label: str | None = Query(default=None, max_length=40),
    user: User = Depends(require_admin),
) -> dict:
    result = backup_service.create_backup(label)
    log_info("Backup created", filename=result["filename"], actor=user.username)
    return result


@router.post("/backups/restore", response_model=dict)
def restore_backup(
    payload: dict,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    filename = (payload or {}).get("filename")
    if not filename:
        raise HTTPException(status_code=422, detail="A backup filename is required")
    result = backup_service.restore_backup(filename)
    log_info("Backup restored", filename=filename, actor=user.username)
    return result


@router.delete("/backups/{filename}", response_model=dict)
def delete_backup(
    filename: str,
    user: User = Depends(require_admin),
) -> dict:
    safe = paths.BACKUP_DIR / filename
    if safe.parent != paths.BACKUP_DIR or not safe.exists() or safe.suffix != ".db":
        raise HTTPException(status_code=404, detail="Backup file was not found")
    safe.unlink()
    log_info("Backup deleted", filename=filename, actor=user.username)
    return {"detail": "Backup deleted"}


# ---------------------------------------------------------------------- notes
@router.get("/notes", response_model=list[NoteOut])
def list_notes(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(
        select(AdministratorNote).order_by(AdministratorNote.created_at.desc())
    ).scalars().all()
    return [
        {
            "id": row.id,
            "title": row.title,
            "body": row.body,
            "author_id": row.author_id,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


@router.post("/notes", response_model=NoteOut, status_code=201)
def create_note(
    payload: NoteCreate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    note = AdministratorNote(title=payload.title, body=payload.body, author_id=user.id)
    db.add(note)
    db.commit()
    db.refresh(note)
    log_info("Administrator note created", note_id=note.id, actor=user.username)
    return {
        "id": note.id,
        "title": note.title,
        "body": note.body,
        "author_id": note.author_id,
        "created_at": note.created_at,
        "updated_at": note.updated_at,
    }


@router.delete("/notes/{note_id}", response_model=dict)
def delete_note(
    note_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    note = db.get(AdministratorNote, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")
    db.delete(note)
    db.commit()
    log_info("Administrator note deleted", note_id=note_id, actor=user.username)
    return {"detail": "Note deleted"}
