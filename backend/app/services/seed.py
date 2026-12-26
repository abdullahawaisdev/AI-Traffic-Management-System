"""Idempotent demonstration data seeding.

The seed uses clearly-labelled synthetic traffic history. Real user accounts,
custom maps and uploaded detections are never deleted or overwritten.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.database import utcnow
from ..core.security import hash_password
from ..models import (
    AdministratorNote,
    CustomMap,
    Intersection,
    MapNode,
    Role,
    TrafficRecord,
    User,
)
from ..utils.settings_store import DEFAULT_DENSITY_THRESHOLDS, density_thresholds, ensure_default_settings
from . import maps as map_service

ROLE_DEFINITIONS = {
    "admin": "Full access: users, maps, roads, signals, incidents, reports and settings.",
    "operator": "Day-to-day operations: monitoring, routing, incidents, signals and predictions.",
    "viewer": "Read-only access to dashboards, maps, analytics and algorithm results.",
}

DEMO_USERS = [
    ("admin", "admin@aitms.local", "Admin@123", "System Administrator", "admin"),
    ("operator", "operator@aitms.local", "Operator@123", "Traffic Operator", "operator"),
    ("viewer", "viewer@aitms.local", "Viewer@123", "Reports Viewer", "viewer"),
]

INTERSECTIONS = [
    ("City Center", "C01"),
    ("Central Market", "M01"),
    ("City Hospital", "H01"),
    ("University Junction", "U01"),
    ("Airport Road", "A01"),
    ("River Junction", "J06"),
]

def _profile(hour: int, weekday: int, intersection_index: int) -> float:
    """Deterministic daily traffic profile with morning and evening peaks."""
    morning = math.exp(-((hour - 8.5) ** 2) / 3.2)
    evening = math.exp(-((hour - 18.0) ** 2) / 4.0)
    midday = 0.55 * math.exp(-((hour - 13.0) ** 2) / 12.0)
    night = 0.12 if hour < 6 or hour >= 22 else 0.25
    weekend_factor = 0.72 if weekday >= 5 else 1.0
    base = (night + 0.85 * morning + 1.0 * evening + midday) * weekend_factor
    location_factor = [1.25, 1.1, 1.0, 0.92, 0.75, 0.85][intersection_index % 6]
    return base * location_factor


def seed_roles_and_users(db: Session) -> dict[str, User]:
    roles: dict[str, Role] = {}
    for name, description in ROLE_DEFINITIONS.items():
        role = db.execute(select(Role).where(Role.name == name)).scalars().first()
        if role is None:
            role = Role(name=name, description=description, created_at=utcnow())
            db.add(role)
            db.flush()
        roles[name] = role

    users: dict[str, User] = {}
    for username, email, password, full_name, role_name in DEMO_USERS:
        user = db.execute(select(User).where(User.username == username)).scalars().first()
        if user is None:
            from ..core.config import settings
            env = (settings.environment or "").lower()
            if env in {"production", "prod"} and not settings.allow_demo_credentials:
                continue
            user = User(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role_id=roles[role_name].id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        if user is not None:
            users[username] = user
    db.commit()
    return users


def seed_intersections(db: Session, custom_map: CustomMap) -> list[Intersection]:
    node_lookup = {node.key: node for node in custom_map.nodes}
    created: list[Intersection] = []
    for name, node_key in INTERSECTIONS:
        intersection = db.execute(
            select(Intersection).where(Intersection.name == name)
        ).scalars().first()
        if intersection is None:
            node = node_lookup.get(node_key)
            intersection = Intersection(
                name=name,
                lat=node.lat if node else None,
                lon=node.lon if node else None,
                map_id=custom_map.id,
                node_key=node_key,
                description=f"Signalised intersection: {name}",
            )
            db.add(intersection)
            db.flush()
        created.append(intersection)
    db.commit()
    return created


def seed_traffic_history(
    db: Session, intersections: list[Intersection], days: int = 30
) -> int:
    existing = db.execute(select(func.count(TrafficRecord.id))).scalar_one() or 0
    if existing > 0:
        return 0

    rng = random.Random(20260301)
    now = utcnow().replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(days=days)
    thresholds = DEFAULT_DENSITY_THRESHOLDS
    records: list[TrafficRecord] = []

    cursor = start
    while cursor <= now:
        weekday = cursor.weekday()
        for index, intersection in enumerate(intersections):
            base = _profile(cursor.hour, weekday, index)
            noise = rng.gauss(0, 0.09)
            count = max(3, int(round(48 * base + noise * 48)))
            cars = int(count * rng.uniform(0.56, 0.64))
            motorcycles = int(count * rng.uniform(0.22, 0.28))
            buses = int(count * rng.uniform(0.05, 0.08))
            trucks = max(0, count - cars - motorcycles - buses)
            from ..ai.traffic_analysis import classify_density, congestion_index, estimate_speed

            level = classify_density(count, thresholds)
            records.append(
                TrafficRecord(
                    intersection_id=intersection.id,
                    road_name=None,
                    road_type=["arterial", "collector", "local", "arterial", "highway", "collector"][index % 6],
                    source_type="simulated",
                    vehicle_count=count,
                    car_count=cars,
                    motorcycle_count=motorcycles,
                    bus_count=buses,
                    truck_count=trucks,
                    density_level=level,
                    congestion_index=congestion_index(count, thresholds),
                    avg_speed_kmh=estimate_speed(count),  # density-derived estimate (simulated record)
                    is_simulated=True,
                    notes="Synthetic hourly record generated for demonstration and model training.",
                    recorded_at=cursor,
                )
            )
        cursor += timedelta(hours=1)

    db.add_all(records)
    db.commit()
    return len(records)


def seed_notes(db: Session, admin_id: int | None) -> None:
    existing = db.execute(select(func.count(AdministratorNote.id))).scalar_one() or 0
    if existing:
        return
    db.add(
        AdministratorNote(
            title="Welcome to AITMS",
            body=(
                "This deployment ships with a synthetic city network and simulated hourly traffic "
                "history. Upload real images or video on the Live Traffic Monitoring page to create "
                "measured detection records. Signal plans are recommendations from a simulation, "
                "not live infrastructure control."
            ),
            author_id=admin_id,
        )
    )
    db.commit()


def seed_database(db: Session) -> dict:
    ensure_default_settings(db)
    users = seed_roles_and_users(db)
    admin = users.get("admin")
    custom_map = map_service.ensure_default_map(db, created_by=admin.id if admin else None)
    intersections = seed_intersections(db, custom_map)
    traffic_created = seed_traffic_history(db, intersections)
    seed_notes(db, admin.id if admin else None)

    return {
        "users": len(users),
        "map_id": custom_map.id,
        "intersections": len(intersections),
        "traffic_records_created": traffic_created,
    }
