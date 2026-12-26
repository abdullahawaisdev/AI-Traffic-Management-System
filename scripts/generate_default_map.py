"""Generate the default city network used by the Local Graph Map mode.

Distances are derived from the synthetic coordinates so that the straight-line
heuristic is always admissible (road distance >= great-circle distance).
Run:  python scripts/generate_default_map.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.algorithms.graph import haversine_km  # noqa: E402

CANVAS_W, CANVAS_H = 1200, 800
BASE_LAT, BASE_LON = 33.6844, 73.0479
DEG_PER_PX = 0.000052


def to_latlon(x: float, y: float) -> tuple[float, float]:
    return round(BASE_LAT - (y - 300) * DEG_PER_PX, 6), round(BASE_LON + (x - 600) * DEG_PER_PX, 6)


NODES = [
    ("U01", "University", 150, 120, "university"),
    ("H01", "City Hospital", 330, 180, "hospital"),
    ("M01", "Central Market", 560, 280, "market"),
    ("G01", "Government Office", 720, 150, "government"),
    ("A01", "Airport", 1080, 110, "airport"),
    ("P01", "Police Station", 420, 400, "police"),
    ("R01", "Railway Station", 640, 450, "railway"),
    ("B01", "Bus Terminal", 800, 360, "bus_terminal"),
    ("S01", "Shopping Mall", 940, 450, "mall"),
    ("C01", "City Center", 600, 330, "center"),
    ("J01", "Oak Junction", 250, 300, "junction"),
    ("J02", "Cedar Junction", 430, 270, "junction"),
    ("J03", "Pine Junction", 650, 220, "junction"),
    ("J04", "Elm Junction", 830, 250, "junction"),
    ("J05", "Maple Junction", 980, 300, "junction"),
    ("J06", "River Junction", 740, 540, "junction"),
    ("J07", "Hill Junction", 200, 500, "junction"),
    ("F01", "Fire Station", 340, 540, "fire_station"),
    ("D01", "Residential Area", 520, 640, "residential"),
    ("I01", "Industrial Area", 880, 650, "industrial"),
]

# source, target, name, road_type, speed, congestion, traffic_condition, status, lanes, detour
EDGES = [
    ("U01", "J01", "University Avenue", "arterial", 50, "low", "free", "open", 2, 1.22),
    ("U01", "J02", "Campus Link Road", "collector", 40, "moderate", "light", "open", 2, 1.30),
    ("U01", "J07", "Hill Approach", "local", 30, "low", "free", "open", 2, 1.25),
    ("J01", "J02", "Oak-Cedar Link", "arterial", 50, "moderate", "moderate", "open", 2, 1.18),
    ("J01", "H01", "Hospital Road", "arterial", 40, "high", "heavy", "open", 2, 1.26),
    ("J01", "J07", "Hill Valley Road", "collector", 40, "low", "free", "open", 2, 1.20),
    ("J02", "H01", "Cedar Hospital Street", "local", 30, "moderate", "light", "open", 2, 1.24),
    ("J02", "M01", "Market Approach", "arterial", 40, "high", "heavy", "open", 2, 1.19),
    ("J02", "J03", "Cedar-Pine Boulevard", "arterial", 60, "moderate", "moderate", "open", 4, 1.16),
    ("J02", "P01", "Police Link Road", "collector", 40, "moderate", "light", "open", 2, 1.28),
    ("H01", "P01", "Hospital-Police Street", "local", 30, "high", "heavy", "open", 2, 1.27),
    ("M01", "C01", "Market Street", "local", 30, "critical", "jammed", "open", 2, 1.15),
    ("M01", "P01", "Market-Police Road", "collector", 40, "moderate", "moderate", "open", 2, 1.21),
    ("M01", "J03", "Pine Market Road", "arterial", 50, "moderate", "light", "open", 2, 1.18),
    ("M01", "R01", "Station Approach", "collector", 40, "high", "heavy", "open", 2, 1.30),
    ("C01", "J03", "City Centre North", "arterial", 50, "moderate", "moderate", "open", 4, 1.17),
    ("C01", "R01", "Station Road", "arterial", 40, "high", "heavy", "open", 2, 1.20),
    ("C01", "P01", "Civic Avenue", "arterial", 50, "moderate", "light", "open", 2, 1.24),
    ("J03", "G01", "Government Boulevard", "arterial", 60, "low", "free", "open", 4, 1.15),
    ("J03", "J04", "Pine-Elm Corridor", "arterial", 60, "moderate", "moderate", "open", 4, 1.16),
    ("G01", "A01", "Airport Expressway", "highway", 100, "low", "free", "open", 6, 1.14),
    ("G01", "J04", "Government Link", "collector", 50, "low", "light", "open", 2, 1.22),
    ("J04", "A01", "Elm Airport Road", "highway", 90, "moderate", "light", "open", 4, 1.13),
    ("J04", "J05", "Elm-Maple Avenue", "arterial", 60, "low", "free", "open", 4, 1.17),
    ("J04", "B01", "Bus Terminal Link", "arterial", 50, "moderate", "moderate", "open", 2, 1.19),
    ("J05", "A01", "Maple Airport Link", "highway", 80, "low", "free", "open", 4, 1.16),
    ("J05", "S01", "Maple Mall Road", "arterial", 50, "high", "heavy", "open", 2, 1.18),
    ("S01", "B01", "Mall-Bus Street", "collector", 40, "moderate", "moderate", "open", 2, 1.21),
    ("S01", "I01", "Industrial Access Road", "arterial", 50, "moderate", "light", "open", 2, 1.26),
    ("B01", "R01", "Terminal-Station Road", "arterial", 50, "moderate", "moderate", "open", 2, 1.20),
    ("B01", "J06", "River Terminal Road", "collector", 40, "low", "light", "open", 2, 1.28),
    ("R01", "P01", "Station-Police Street", "local", 30, "high", "heavy", "open", 2, 1.23),
    ("R01", "J06", "River Station Road", "arterial", 50, "moderate", "light", "open", 2, 1.18),
    ("J06", "S01", "Riverside Boulevard", "arterial", 60, "low", "free", "open", 4, 1.22),
    ("J06", "I01", "Industrial River Road", "arterial", 60, "moderate", "moderate", "open", 4, 1.20),
    ("J06", "D01", "Riverside Residential Link", "collector", 40, "low", "light", "open", 2, 1.27),
    ("P01", "F01", "Fire Station Road", "collector", 40, "moderate", "light", "open", 2, 1.20),
    ("F01", "D01", "Fire-Residential Street", "local", 30, "low", "free", "open", 2, 1.24),
    ("F01", "J07", "Hill Fire Road", "collector", 40, "low", "free", "open", 2, 1.26),
    ("D01", "M01", "Residential Market Road", "collector", 40, "moderate", "moderate", "open", 2, 1.32),
    ("D01", "I01", "Industrial Bypass", "highway", 70, "low", "light", "open", 4, 1.18),
    ("J07", "H01", "Hill Hospital Road", "collector", 40, "high", "heavy", "blocked", 2, 1.29),
]


def build() -> dict:
    node_lookup = {}
    nodes_payload = []
    for key, name, x, y, node_type in NODES:
        lat, lon = to_latlon(x, y)
        node_lookup[key] = (x, y, lat, lon)
        nodes_payload.append(
            {
                "key": key,
                "name": name,
                "x": x,
                "y": y,
                "lat": lat,
                "lon": lon,
                "node_type": node_type,
            }
        )

    edges_payload = []
    for index, row in enumerate(EDGES, start=1):
        src, dst, name, rtype, speed, congestion, condition, status, lanes, detour = row
        x1, y1, lat1, lon1 = node_lookup[src]
        x2, y2, lat2, lon2 = node_lookup[dst]
        straight = haversine_km(lat1, lon1, lat2, lon2)
        distance = round(max(straight * detour, 0.25), 2)
        edges_payload.append(
            {
                "key": f"RD-{index:02d}",
                "name": name,
                "source_key": src,
                "target_key": dst,
                "distance_km": distance,
                "speed_limit_kmh": speed,
                "road_type": rtype,
                "traffic_condition": condition,
                "congestion_level": congestion,
                "status": status,
                "is_bidirectional": True,
                "lanes": lanes,
            }
        )

    return {
        "format": "aitms-map",
        "version": 1,
        "name": "Default City Network",
        "description": (
            "Synthetic 20-location city graph used for algorithm demonstrations. "
            "Coordinates are fictional but geometrically consistent; traffic data is simulated."
        ),
        "canvas_width": CANVAS_W,
        "canvas_height": CANVAS_H,
        "nodes": nodes_payload,
        "edges": edges_payload,
    }


if __name__ == "__main__":
    payload = build()
    target = ROOT / "data" / "maps" / "default_city_map.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {target} with {len(payload['nodes'])} nodes and {len(payload['edges'])} roads")
