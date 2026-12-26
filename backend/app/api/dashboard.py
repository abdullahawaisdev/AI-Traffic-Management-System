"""Dashboard summary and analytics aggregation endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai.traffic_analysis import DENSITY_LEVELS, density_overview
from ..core.config import settings
from ..core.database import get_db
from ..core.deps import get_current_user
from ..models import (
    AlgorithmResult,
    CustomMap,
    Intersection,
    TrafficRecord,
    User,
    VehicleDetection,
)
from ..services.serializers import iso
from ..utils.settings_store import density_thresholds

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


def _series(db: Session, hours: int, intersection_id: int | None = None) -> list[dict]:
    since = datetime.now() - timedelta(hours=hours)
    stmt = select(TrafficRecord).where(TrafficRecord.recorded_at >= since)
    if intersection_id is not None:
        stmt = stmt.where(TrafficRecord.intersection_id == intersection_id)
    rows = db.execute(stmt.order_by(TrafficRecord.recorded_at)).scalars().all()
    buckets: dict[str, dict] = {}
    for row in rows:
        key = row.recorded_at.strftime("%Y-%m-%d %H:00")
        bucket = buckets.setdefault(
            key,
            {"timestamp": key, "vehicles": 0, "records": 0, "simulated": 0, "measured": 0},
        )
        bucket["vehicles"] += row.vehicle_count
        bucket["records"] += 1
        if row.is_simulated:
            bucket["simulated"] += 1
        else:
            bucket["measured"] += 1
    return [
        {
            **bucket,
            "average": round(bucket["vehicles"] / bucket["records"], 2) if bucket["records"] else 0,
        }
        for bucket in buckets.values()
    ]


@router.get("/summary")
def summary(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    since_24h = datetime.now() - timedelta(hours=24)

    counts = {
        "users": int(db.execute(select(func.count(User.id))).scalar_one()),
        "maps": int(db.execute(select(func.count(CustomMap.id))).scalar_one()),
        "intersections": int(db.execute(select(func.count(Intersection.id))).scalar_one()),
        "detections": int(db.execute(select(func.count(VehicleDetection.id))).scalar_one()),
        "traffic_records": int(db.execute(select(func.count(TrafficRecord.id))).scalar_one()),
        "routes_calculated": int(db.execute(select(func.count(AlgorithmResult.id))).scalar_one()),
    }

    vehicles_24h = db.execute(
        select(func.coalesce(func.sum(TrafficRecord.vehicle_count), 0)).where(
            TrafficRecord.recorded_at >= since_24h
        )
    ).scalar_one()

    density = density_overview(db, density_thresholds(db))

    return {
        "generated_at": iso(datetime.now()),
        "app": {"name": settings.app_name, "version": settings.version},
        "counts": counts,
        "vehicles_last_24h": int(vehicles_24h or 0),
        "current_density": density["current_level"],
        "density": density,
        "series": _series(db, 24),
        "data_source_note": density["data_source_note"],
    }
