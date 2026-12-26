"""SQLite backup and restore helpers."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException

from ..core import paths
from ..core.config import settings
from ..core.database import engine


def _db_file() -> Path:
    url = settings.database_url
    if url.startswith("sqlite:///"):
        return Path(url.removeprefix("sqlite:///"))
    return paths.DATABASE_PATH


def create_backup(label: str | None = None) -> dict:
    source = _db_file()
    if not source.exists():
        raise HTTPException(status_code=404, detail="The database file does not exist yet")
    paths.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = f"_{label}" if label else ""
    target = paths.BACKUP_DIR / f"traffic_management_{stamp}{suffix}.db"

    source_conn = sqlite3.connect(str(source))
    try:
        target_conn = sqlite3.connect(str(target))
        try:
            source_conn.backup(target_conn)
        finally:
            target_conn.close()
    finally:
        source_conn.close()

    _prune_backups()
    return {
        "filename": target.name,
        "size_bytes": target.stat().st_size,
        "created_at": datetime.now(),
    }


def _prune_backups() -> None:
    backups = sorted(paths.BACKUP_DIR.glob("traffic_management_*.db"), key=lambda p: p.stat().st_mtime)
    while len(backups) > settings.backup_retention:
        oldest = backups.pop(0)
        try:
            oldest.unlink()
        except OSError:
            pass


def list_backups() -> list[dict]:
    if not paths.BACKUP_DIR.exists():
        return []
    items = []
    for file in sorted(
        paths.BACKUP_DIR.glob("traffic_management_*.db"), key=lambda p: p.stat().st_mtime, reverse=True
    ):
        items.append(
            {
                "filename": file.name,
                "size_bytes": file.stat().st_size,
                "created_at": datetime.fromtimestamp(file.stat().st_mtime),
            }
        )
    return items


def restore_backup(filename: str) -> dict:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.endswith(".db"):
        raise HTTPException(status_code=400, detail="Invalid backup filename")
    source = paths.BACKUP_DIR / safe_name
    if not source.exists():
        raise HTTPException(status_code=404, detail="Backup file was not found")

    # Validate the backup before replacing the live database.
    try:
        check = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        try:
            check.execute("PRAGMA foreign_key_check").fetchall()
            tables = check.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()
            if not tables or tables[0] < 5:
                raise sqlite3.DatabaseError("Backup does not contain an AITMS schema")
        finally:
            check.close()
    except sqlite3.Error as exc:
        raise HTTPException(status_code=400, detail=f"Backup validation failed: {exc}") from exc

    target = _db_file()
    engine.dispose()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(target) + suffix)
        if sidecar.exists():
            sidecar.unlink()
    shutil.copy2(source, target)
    engine.dispose()
    return {"restored": True, "filename": safe_name, "size_bytes": target.stat().st_size}
