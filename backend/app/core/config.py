"""Application configuration.

Values are read from environment variables (prefix ``AITMS_``) and from an
optional ``.env`` file at the project root.  Nothing is hardcoded to a
developer's absolute path.
"""
from __future__ import annotations

from functools import lru_cache


from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from . import paths

INSECURE_DEFAULT_SECRET = "change-me-in-env-aitms-local-development-secret-key-2026"



class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AITMS_",
        env_file=str(paths.PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI-Based Intelligent Traffic Management System"
    app_short_name: str = "AITMS"
    version: str = "1.0.0"
    environment: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False

    # Security -----------------------------------------------------------------
    secret_key: str = Field(
        default=INSECURE_DEFAULT_SECRET,
        description="HMAC signing key for access tokens. Set AITMS_SECRET_KEY in .env (required in production).",
    )
    access_token_expire_minutes: int = 480
    algorithm: str = "HS256"
    allow_self_registration: bool = False
    allow_demo_credentials: bool = True  # local dev convenience only; blocked in production unless explicitly enabled
    seed_demo_data: bool = True
    # Privacy/retention (manual cleanup; no automatic deletion)
    media_auth_required: bool = True
    retention_days_detections: int = 0  # 0 = keep until manually removed
    retention_days_logs: int = 90
    redact_plate_text_for_viewer: bool = True

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        env = (self.environment or "").strip().lower()
        if env in {"production", "prod"}:
            if not self.secret_key or self.secret_key == INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
                raise ValueError(
                    "AITMS_SECRET_KEY must be set to a strong secret (>=32 chars) when AITMS_ENVIRONMENT=production."
                )
            # Secure production defaults
            self.allow_self_registration = False
            self.allow_demo_credentials = False
            self.seed_demo_data = False
            # Docs are off in production unless explicitly enabled.
            if not self.expose_docs_explicit:
                self.expose_docs = False
            # CORS must be explicitly configured in production (no wildcard).
            origins = [o.strip() for o in (self.cors_allowed_origins or "").split(",") if o.strip()]
            if not origins or "*" in origins:
                raise ValueError(
                    "AITMS_CORS_ALLOWED_ORIGINS must be set to explicit origins (no '*') when AITMS_ENVIRONMENT=production."
                )
        return self

    def cors_origins(self) -> list[str]:
        return [o.strip() for o in (self.cors_allowed_origins or "").split(",") if o.strip()]

    # Database -----------------------------------------------------------------
    database_url: str = f"sqlite:///{paths.DATABASE_PATH.as_posix()}"
    sql_echo: bool = False

    # Real-world map providers ------------------------------------------------
    osrm_base_url: str = "https://router.project-osrm.org"
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    http_user_agent: str = "AITMS-University-Project/1.0 (educational use)"
    provider_timeout_seconds: float = 12.0
    google_maps_api_key: str | None = None

    # AI -----------------------------------------------------------------------
    yolo_model_name: str = "yolov8n.pt"
    yolo_confidence: float = 0.35
    yolo_iou: float = 0.45
    max_upload_mb: int = 200
    allow_model_auto_download: bool = True
    helmet_model_name: str = "helmet_best.pt"
    helmet_model_url: str = "https://huggingface.co/sharathhhhh/safetyHelmet-detection-yolov8/resolve/main/best.pt"
    helmet_confidence: float = 0.35
    # Seatbelt (optional). Default points to a verified candidate; no auto-download during audit.
    seatbelt_model_name: str = "yolo_safedrive.pt"
    seatbelt_model_url: str = "https://huggingface.co/raj5517/safedrive-model/resolve/main/yolo_safedrive.pt"
    seatbelt_confidence: float = 0.35

    # Ranking constants --------------------------------------------------------
    congestion_multipliers: dict[str, float] = Field(
        default_factory=lambda: {
            "low": 1.0,
            "moderate": 1.25,
            "high": 1.7,
            "critical": 2.5,
        }
    )
    emergency_priority_factor: float = 0.75

    # CORS / docs -------------------------------------------------------------
    cors_allowed_origins: str = "http://127.0.0.1:8000,http://localhost:8000"
    expose_docs: bool = True  # auto-disabled in production unless explicitly true
    expose_docs_explicit: bool = False

    # Challan/violation verification ------------------------------------------
    # Safety margin added to speed limit before an overspeed challan is eligible.
    # Prevents false challans from small measurement noise. Set 0 to disable.
    speed_violation_margin_kmh: float = 3.0
    min_track_frames_for_violation: int = 5

    # Rate limiting (in-memory, single-process) --------------------------------
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = 10
    rate_limit_register_per_minute: int = 5
    rate_limit_api_per_minute: int = 120

    # Frontend ----------------------------------------------------------------
    log_level: str = "INFO"
    backup_retention: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
