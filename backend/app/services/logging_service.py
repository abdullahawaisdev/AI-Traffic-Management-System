"""Database-backed application logging."""
from __future__ import annotations

import json
import logging
import re
import traceback
from typing import Any

from ..core.database import SessionLocal
from ..models import SystemLog

_SENSITIVE_KEYS = {
    "password", "new_password", "current_password", "token", "access_token", "refresh_token",
    "authorization", "secret", "secret_key", "api_key", "apikey", "bearer",
}
_PLATE_LIKE = re.compile(r"\b[A-Z]{2,4}[- ]?\d{1,4}[- ]?[A-Z0-9]{0,4}\b")

def _redact_value(key: str | None, value: Any) -> Any:
    k = (key or "").lower()
    if k in _SENSITIVE_KEYS or any(s in k for s in ("password", "token", "secret", "authorization")):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {str(kk): _redact_value(str(kk), vv) for kk, vv in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_value(None, v) for v in value]
    if isinstance(value, str):
        # redact bearer tokens / long secrets
        if "bearer " in value.lower():
            return "[REDACTED]"
        # avoid logging full plate-like values in structured context
        if k in {"plate", "plate_text", "registration", "registration_number"}:
            return "[REDACTED_PLATE]"
        return value
    return value

def _safe_context(context: dict[str, Any] | None) -> dict[str, Any] | None:
    if not context:
        return None
    try:
        return _redact_value(None, context)  # type: ignore[return-value]
    except Exception:
        return {"redaction": "failed"}

APP_LOGGER_NAME = "aitms"

LOGGER = logging.getLogger(APP_LOGGER_NAME)


class DatabaseLogHandler(logging.Handler):
    """Persist log records to the system_logs table without recursion."""

    def __init__(self, level: int = logging.INFO) -> None:
        super().__init__(level=level)
        self._busy = False

    def emit(self, record: logging.LogRecord) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            context: dict[str, Any] | None = None
            if record.exc_info:
                context = {"traceback": "".join(traceback.format_exception(*record.exc_info))[-8000:]}
            elif isinstance(getattr(record, "context", None), dict):
                context = _safe_context(record.context)
            with SessionLocal() as db:
                db.add(
                    SystemLog(
                        level=record.levelname,
                        logger=record.name,
                        message=str(_redact_value("message", record.getMessage()))[:8000],
                        module=f"{record.module}:{record.lineno}",
                        context_json=context,
                    )
                )
                db.commit()
        except Exception:  # pragma: no cover - logging must never raise
            pass
        finally:
            self._busy = False


def configure_logging(level: str = "INFO") -> None:
    if getattr(LOGGER, "_aitms_configured", False):
        return
    LOGGER.setLevel(getattr(logging, level.upper(), logging.INFO))
    LOGGER.propagate = False

    console = logging.StreamHandler()
    console.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    LOGGER.addHandler(console)

    db_handler = DatabaseLogHandler(logging.INFO)
    LOGGER.addHandler(db_handler)
    LOGGER._aitms_configured = True  # type: ignore[attr-defined]


def log_info(message: str, **context: Any) -> None:
    LOGGER.info(message, extra={"context": context or None})


def log_warning(message: str, **context: Any) -> None:
    LOGGER.warning(message, extra={"context": context or None})


def log_error(message: str, **context: Any) -> None:
    LOGGER.error(message, extra={"context": context or None})
