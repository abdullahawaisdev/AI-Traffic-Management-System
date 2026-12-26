"""Traffic density analysis and classification."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Intersection, TrafficRecord
from ..utils.settings_store import DEFAULT_DENSITY_THRESHOLDS

DENSITY_LEVELS = ("low", "moderate", "high", "critical")

DENSITY_COLORS = {
    "low": "#22C55E",
    "moderate": "#FACC15",
    "high": "#F97316",
    "critical": "#EF4444",
}


def classify_density(vehicle_count: int | float, thresholds: dict | None = None) -> str:
    cutoffs = dict(DEFAULT_DENSITY_THRESHOLDS)
    if thresholds:
        cutoffs.update(thresholds)
    if vehicle_count <= cutoffs["low_max"]:
        return "low"
    if vehicle_count <= cutoffs["moderate_max"]:
        return "moderate"
    if vehicle_count <= cutoffs["high_max"]:
        return "high"
    return "critical"


def congestion_index(vehicle_count: int | float, thresholds: dict | None = None) -> float:
    """Normalised 0..1 congestion indicator (relative to the critical cut-off)."""
    cutoffs = dict(DEFAULT_DENSITY_THRESHOLDS)
    if thresholds:
        cutoffs.update(thresholds)
    critical = max(1.0, float(cutoffs["high_max"]))
    # Values beyond the critical cut-off continue to grow but are capped at 1.
    return round(min(1.0, float(vehicle_count) / (critical * 1.25)), 4)


def estimate_speed(vehicle_count: int | float, free_flow_speed: float = 60.0) -> float:
    """Density-derived speed estimate (not a measured vehicle speed)."""
    index = congestion_index(vehicle_count)
    return round(max(8.0, free_flow_speed * (1 - 0.62 * index)), 1)


def analyse_counts(
    total: int,
    cars: int = 0,
    motorcycles: int = 0,
    buses: int = 0,
    trucks: int = 0,
    thresholds: dict | None = None,
) -> dict:
    level = classify_density(total, thresholds)
    index = congestion_index(total, thresholds)
    return {
        "total_vehicles": total,
        "car_count": cars,
        "motorcycle_count": motorcycles,
        "bus_count": buses,
        "truck_count": trucks,
        "density_level": level,
        "congestion_index": index,
        # Density-derived estimate only; never a measured vehicle speed.
        "avg_speed_kmh": estimate_speed(total),
        "avg_speed_source": "density_estimate",
        "is_simulated": False,
    }


def density_overview(db: Session, thresholds: dict | None = None) -> dict:
    cutoffs = dict(DEFAULT_DENSITY_THRESHOLDS)
    if thresholds:
        cutoffs.update(thresholds)

    total_records = db.execute(select(func.count(TrafficRecord.id))).scalar_one() or 0
    total_vehicles = db.execute(select(func.coalesce(func.sum(TrafficRecord.vehicle_count), 0))).scalar_one() or 0
    average = float(total_vehicles) / total_records if total_records else 0.0

    bucket_rows = db.execute(
        select(TrafficRecord.density_level, func.count(TrafficRecord.id)).group_by(
            TrafficRecord.density_level
        )
    ).all()
    bucket_map = {level: count for level, count in bucket_rows}
    buckets = []
    for level in DENSITY_LEVELS:
        count = int(bucket_map.get(level, 0))
        buckets.append(
            {
                "level": level,
                "count": count,
                "percentage": round(count / total_records * 100, 2) if total_records else 0.0,
            }
        )

    by_intersection_rows = db.execute(
        select(
            Intersection.id,
            Intersection.name,
            func.count(TrafficRecord.id),
            func.coalesce(func.avg(TrafficRecord.vehicle_count), 0),
        )
        .join(TrafficRecord, TrafficRecord.intersection_id == Intersection.id)
        .group_by(Intersection.id, Intersection.name)
        .order_by(func.avg(TrafficRecord.vehicle_count).desc())
    ).all()
    by_intersection = [
        {
            "intersection_id": row[0],
            "name": row[1],
            "records": int(row[2]),
            "average_vehicles": round(float(row[3]), 2),
            "level": classify_density(float(row[3]), cutoffs),
        }
        for row in by_intersection_rows
    ]

    latest = db.execute(
        select(TrafficRecord).order_by(TrafficRecord.recorded_at.desc()).limit(1)
    ).scalars().first()
    latest_level = latest.density_level if latest else "low"

    return {
        "total_records": int(total_records),
        "total_vehicles": int(total_vehicles),
        "average_vehicles": round(average, 2),
        "current_level": latest_level,
        "thresholds": cutoffs,
        "buckets": buckets,
        "by_intersection": by_intersection,
        "latest_record_at": latest.recorded_at if latest else None,
        "data_source_note": (
            "Counts recorded from uploaded media are measured detections. Historical series marked "
            "as simulated are synthetic demonstration data."
        ),
    }


def record_traffic(
    db: Session,
    *,
    total: int,
    cars: int = 0,
    motorcycles: int = 0,
    buses: int = 0,
    trucks: int = 0,
    intersection_id: int | None = None,
    road_name: str | None = None,
    source_type: str = "detection",
    detection_id: int | None = None,
    road_type: str = "arterial",
    is_simulated: bool = False,
    notes: str | None = None,
    recorded_at: datetime | None = None,
    thresholds: dict | None = None,
) -> TrafficRecord:
    analysis = analyse_counts(total, cars, motorcycles, buses, trucks, thresholds)
    record = TrafficRecord(
        intersection_id=intersection_id,
        road_name=road_name,
        road_type=road_type,
        source_type=source_type,
        detection_id=detection_id,
        vehicle_count=total,
        car_count=cars,
        motorcycle_count=motorcycles,
        bus_count=buses,
        truck_count=trucks,
        density_level=analysis["density_level"],
        congestion_index=analysis["congestion_index"],
        avg_speed_kmh=analysis["avg_speed_kmh"],
        is_simulated=is_simulated,
        notes=notes,
        recorded_at=recorded_at or datetime.utcnow(),
    )
    db.add(record)
    return record
