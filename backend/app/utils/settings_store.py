"""Small key/value settings helper backed by the app_settings table."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AppSetting

DEFAULT_DENSITY_THRESHOLDS = {"low_max": 20, "moderate_max": 45, "high_max": 80}

DEFAULT_SETTINGS: dict[str, Any] = {
    "density_thresholds": DEFAULT_DENSITY_THRESHOLDS,
    "default_map_provider": "openstreetmap",
    "realworld_routing_provider": "osrm",
    "signal_default_cycle_seconds": 90,
    "signal_min_green_seconds": 10,
    "signal_max_green_seconds": 90,
    "signal_yellow_seconds": 3,
    "signal_all_red_seconds": 2,
    "prediction_default_model": "auto",
    "traffic_sample_interval_minutes": 10,
    "allow_registration": True,
    "dashboard_refresh_seconds": 30,
}

DESCRIPTIONS = {
    "density_thresholds": "Vehicle-count cut-offs for low/moderate/high/critical density.",
    "default_map_provider": "Preferred provider when the Traffic Map opens.",
    "realworld_routing_provider": "Routing engine used for real-world routes.",
    "signal_default_cycle_seconds": "Fallback signal cycle length in seconds.",
    "signal_min_green_seconds": "Minimum permitted green interval.",
    "signal_max_green_seconds": "Maximum permitted green interval.",
    "signal_yellow_seconds": "Yellow clearance interval.",
    "signal_all_red_seconds": "All-red clearance interval.",
    "prediction_default_model": "Model used when 'auto' is requested.",
    "traffic_sample_interval_minutes": "Assumed sampling interval for density analysis.",
    "allow_registration": "Whether self-registration is enabled.",
    "dashboard_refresh_seconds": "Dashboard polling interval.",
}


def get_setting(db: Session, key: str, default: Any | None = None) -> Any:
    row = db.execute(select(AppSetting).where(AppSetting.key == key)).scalars().first()
    if row is None or row.value is None:
        return DEFAULT_SETTINGS.get(key, default)
    try:
        return json.loads(row.value)
    except (TypeError, ValueError):
        return row.value


def set_setting(db: Session, key: str, value: Any, description: str | None = None) -> AppSetting:
    row = db.execute(select(AppSetting).where(AppSetting.key == key)).scalars().first()
    serialised = json.dumps(value) if not isinstance(value, str) else json.dumps(value)
    if row is None:
        row = AppSetting(key=key, value=serialised, description=description or DESCRIPTIONS.get(key))
        db.add(row)
    else:
        row.value = serialised
        if description:
            row.description = description
    db.commit()
    return row


def ensure_default_settings(db: Session) -> None:
    existing = {key for (key,) in db.execute(select(AppSetting.key)).all()}
    for key, value in DEFAULT_SETTINGS.items():
        if key not in existing:
            db.add(
                AppSetting(
                    key=key,
                    value=json.dumps(value),
                    description=DESCRIPTIONS.get(key),
                )
            )
    db.commit()


def density_thresholds(db: Session) -> dict[str, float]:
    value = get_setting(db, "density_thresholds", DEFAULT_DENSITY_THRESHOLDS)
    if not isinstance(value, dict):
        return dict(DEFAULT_DENSITY_THRESHOLDS)
    merged = dict(DEFAULT_DENSITY_THRESHOLDS)
    merged.update({k: float(v) for k, v in value.items() if isinstance(v, (int, float))})
    return merged
