"""FastAPI application entry point for AITMS."""
from __future__ import annotations

import faulthandler
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

# Crash diagnostics: dump all-thread tracebacks on native fatal signals (abort/segv).
_CRASH_LOG = Path(__file__).resolve().parent.parent / "logs" / "crash.log"
try:
    _CRASH_LOG.parent.mkdir(parents=True, exist_ok=True)
    faulthandler.enable(file=open(_CRASH_LOG, "a", encoding="utf-8"), all_threads=True)
except Exception:
    pass

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .api import (
    auth,
    challan,
    dashboard,
    maps,
    realworld,
    routes,
    system,
    traffic,
)
from .core import paths
from .core.config import settings
from .core.database import SessionLocal, engine, get_db, utcnow
from .core.deps import get_current_user
from .models import User
from .services import maps as map_service
from .services.logging_service import configure_logging, log_error, log_info
from .services.migrations import ensure_schema
from .utils.settings_store import ensure_default_settings

STARTED_AT = time.time()


def _initialise_database() -> None:
    paths.ensure_runtime_directories()
    action = ensure_schema()
    configure_logging(settings.log_level)
    log_info("Database schema ready", action=action)
    with SessionLocal() as db:
        ensure_default_settings(db)
        user_count = db.execute(select(func.count(User.id))).scalar_one() or 0
        env = (settings.environment or "").lower()
        allow_demo = bool(settings.seed_demo_data) and not (env in {"production", "prod"} and not settings.allow_demo_credentials)
        if user_count == 0 and allow_demo:
            from .services.seed import seed_database

            summary = seed_database(db)
            log_info("Demonstration data seeded (non-production)", **summary)
        elif user_count == 0:
            log_info("No users found; demo seeding disabled by secure settings")
        else:
            map_service.ensure_default_map(db)
    log_info("Database ready", path=paths.project_relative(paths.DATABASE_PATH))


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ANN201
    paths.ensure_runtime_directories()
    _initialise_database()
    configure_logging(settings.log_level)
    print()
    print("  " + "=" * 66)
    print(f"  {settings.app_name}")
    print(f"  Version {settings.version} | http://{settings.host}:{settings.port}")
    print(f"  AITMS is ready. Press Ctrl+C to stop the server.")
    print("  " + "=" * 66)
    print()
    yield
    log_info("AITMS shutting down")
    engine.dispose()


def _docs_enabled() -> bool:
    env = (settings.environment or "").lower()
    if env in {"production", "prod"}:
        return bool(getattr(settings, "expose_docs", False)) and bool(getattr(settings, "expose_docs_explicit", False))
    return bool(getattr(settings, "expose_docs", True))

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description=(
        "AI-Based Intelligent Traffic Management and Intelligent Route Finding System. "
        "Includes offline graph routing with six search algorithms, the real-world "
        "OpenStreetMap mode, YOLO vehicle detection, signal optimisation, prediction and "
        "explainable recommendations. Simulated data is always labelled as such."
    ),
    lifespan=lifespan,
    docs_url="/docs" if _docs_enabled() else None,
    redoc_url="/redoc" if _docs_enabled() else None,
    openapi_url="/openapi.json" if _docs_enabled() else None,
)

# CORS: explicit origins (no wildcard in production; validated by config).
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins() or ["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class _RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory fixed-window rate limiter (single-process, free/no deps)."""
    def __init__(self, app):  # noqa: ANN001
        super().__init__(app)
        self._hits: dict[str, tuple[int, int]] = {}

    def _allow(self, key: str, limit: int, window: int = 60) -> tuple[bool, int]:
        now = int(time.time())
        bucket = now // window
        k = f"{key}:{bucket}"
        count, _ = self._hits.get(k, (0, bucket))
        count += 1
        self._hits[k] = (count, bucket)
        # opportunistic cleanup
        if len(self._hits) > 5000:
            stale = [kk for kk, (_, b) in self._hits.items() if b < bucket - 1]
            for kk in stale:
                self._hits.pop(kk, None)
        remaining = max(0, limit - count)
        return (count <= limit, remaining)

    async def dispatch(self, request: Request, call_next):  # noqa: ANN001
        if not getattr(settings, "rate_limit_enabled", True):
            return await call_next(request)
        path = request.url.path or ""
        # Let CORS preflight pass; browser controls OPTIONS.
        if request.method.upper() == "OPTIONS":
            return await call_next(request)
        if not path.startswith("/api/"):
            return await call_next(request)
        ip = (request.client.host if request.client else "unknown") or "unknown"
        # tighter limits for auth endpoints
        if path.startswith("/api/auth/login"):
            limit = int(getattr(settings, "rate_limit_login_per_minute", 10))
            key = f"login:{ip}"
        elif path.startswith("/api/auth/register"):
            limit = int(getattr(settings, "rate_limit_register_per_minute", 5))
            key = f"register:{ip}"
        else:
            limit = int(getattr(settings, "rate_limit_api_per_minute", 120))
            key = f"api:{ip}"
        allowed, remaining = self._allow(key, limit)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please wait and try again."},
                headers={"Retry-After": "60", "X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": "0"},
            )
        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(limit))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response

app.add_middleware(_RateLimitMiddleware)

for router in (
    auth.router,
    auth.users_router,
    maps.router,
    routes.router,
    traffic.router,
    dashboard.router,
    challan.router,
    realworld.router,
    system.router,
):
    app.include_router(router)


@app.get("/api/health", tags=["System"])
def health(db: Session = Depends(get_db)) -> dict:
    database = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover - health probe
        database = f"error: {exc.__class__.__name__}"
        log_error("Health check database failure", reason=str(exc))
    writable = True
    try:
        probe = paths.LOG_DIR / ".health"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        writable = False
    return {
        "status": "ok" if database == "ok" and writable else "degraded",
        "version": settings.version,
        "database": database,
        "data_directory_writable": writable,
        "uptime_seconds": round(time.time() - STARTED_AT, 1),
        "timestamp": utcnow().isoformat() + "Z",
    }


@app.exception_handler(404)
async def not_found(request: Request, exc):  # noqa: ANN001
    if request.url.path.startswith(("/api/", "/media/", "/assets/", "/docs", "/redoc", "/openapi.json")):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    index = paths.FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse(status_code=404, content={"detail": "User interface files are missing"})


# -------------------------------------------------------------------- frontend
if (paths.FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=paths.FRONTEND_DIR / "assets"), name="assets")
# Sensitive uploads/processed evidence are served via authenticated API routes (see /api/traffic/media/*).
paths.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@app.get("/media/uploads/{file_path:path}", include_in_schema=False)
def legacy_media_compat(
    file_path: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Backward-compat for stored /media/uploads/... URLs. Bearer auth required (no query token)."""
    _ = user
    raw = (file_path or "").replace("\\", "/").lstrip("/")
    if not raw or ".." in Path(raw).parts:
        return JSONResponse(status_code=404, content={"detail": "Media not found"})
    base = paths.UPLOAD_DIR.resolve()
    candidate = (base / raw).resolve()
    if base not in candidate.parents and candidate != base:
        return JSONResponse(status_code=404, content={"detail": "Media not found"})
    if not candidate.exists() or not candidate.is_file():
        return JSONResponse(status_code=404, content={"detail": "Media not found"})
    return FileResponse(candidate, filename=candidate.name)


@app.get("/login.html", include_in_schema=False)
def login_page() -> FileResponse:
    target = paths.FRONTEND_DIR / "login.html"
    if not target.exists():
        return FileResponse(paths.FRONTEND_DIR / "index.html")
    return FileResponse(target)


@app.get("/", include_in_schema=False)
def index_page() -> FileResponse:
    return FileResponse(paths.FRONTEND_DIR / "index.html")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str) -> FileResponse:
    if full_path.startswith(("api/", "media/", "assets/")):
        return JSONResponse(status_code=404, content={"detail": "Not found"})  # type: ignore[return-value]
    candidate = paths.FRONTEND_DIR / full_path
    if candidate.is_file() and paths.FRONTEND_DIR in candidate.resolve().parents:
        return FileResponse(candidate)
    return FileResponse(paths.FRONTEND_DIR / "index.html")


def run() -> None:  # pragma: no cover - invoked by scripts/launch.py
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":  # pragma: no cover
    run()
