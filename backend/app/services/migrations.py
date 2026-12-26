"""Schema creation and Alembic migration bootstrap."""
from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from ..core import paths
from ..core.config import settings
from ..core.database import Base, engine

LOGGER = logging.getLogger("aitms.migrations")


def _alembic_config() -> Config:
    config = Config(str(paths.PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(paths.BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    return config


def ensure_schema() -> str:
    """Bring the SQLite schema up to the latest Alembic revision.

    Returns a short description of the action taken. If Alembic cannot run
    (for example because the migrations folder was removed from a copy), the
    service falls back to SQLAlchemy metadata creation so the application still
    starts, and records that fallback in the log.
    """
    paths.ensure_runtime_directories()
    config = _alembic_config()
    try:
        existing = set(inspect(engine).get_table_names())
        if not existing:
            command.upgrade(config, "head")
            return "alembic upgrade created the schema"
        if "alembic_version" not in existing:
            Base.metadata.create_all(bind=engine)
            command.stamp(config, "head")
            return "existing schema stamped at head"
        command.upgrade(config, "head")
        return "alembic upgrade checked for pending revisions"
    except Exception as exc:  # pragma: no cover - defensive startup path
        LOGGER.warning("Alembic migration failed (%s); using metadata fallback", exc)
        Base.metadata.create_all(bind=engine)
        try:
            command.stamp(config, "head")
        except Exception:  # pragma: no cover
            pass
        return f"metadata fallback used after: {exc}"
