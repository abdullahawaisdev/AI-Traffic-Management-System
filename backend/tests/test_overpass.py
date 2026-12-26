"""Tests for the Overpass road-graph real-world algorithm mode (Feature 2)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import SessionLocal  # noqa: E402
from app.schemas.system import RealRouteRequest  # noqa: E402
from app.services import realworld  # noqa: E402
from app.services import overpass  # noqa: E402
from app.algorithms.graph import Graph, GraphEdge, GraphNode  # noqa: E402


def _synthetic_graph() -> Graph:
    # A small branching grid: A-B-C-D and A-E-D (two distinct paths).
    coords = {
        "A": (0.0, 0.0),
        "B": (0.0, 0.001),
        "C": (0.0, 0.002),
        "D": (0.0, 0.003),
        "E": (0.001, 0.0015),
    }
    nodes = [GraphNode(key=k, name=k, x=lon, y=lat, lat=lat, lon=lon) for k, (lat, lon) in coords.items()]
    edges = [
        GraphEdge(key="AB", source="A", target="B", distance_km=0.111, speed_limit_kmh=50),
        GraphEdge(key="BC", source="B", target="C", distance_km=0.111, speed_limit_kmh=50),
        GraphEdge(key="CD", source="C", target="D", distance_km=0.111, speed_limit_kmh=50),
        GraphEdge(key="AE", source="A", target="E", distance_km=0.167, speed_limit_kmh=40),
        GraphEdge(key="ED", source="E", target="D", distance_km=0.167, speed_limit_kmh=40),
    ]
    return Graph(nodes, edges)


def test_overpass_route_runs_selected_algorithm(monkeypatch):
    graph = _synthetic_graph()
    monkeypatch.setattr(realworld.overpass, "build_graph_for_bbox", lambda *a, **k: (graph, {}))

    db = SessionLocal()
    try:
        req = RealRouteRequest(
            start_lat=0.0, start_lon=0.0, end_lat=0.0, end_lon=0.003,
            route_type="shortest_distance", algorithm="dijkstra",
        )
        out = realworld.route_realworld(db, req)
        assert out["algorithm"] == "dijkstra"
        assert out["algorithm_metrics"]["graph_nodes"] == 5
        assert out["routes"][0]["is_recommended"] is True
        assert "explored_segments" in out
        # Geometry endpoints match the requested points.
        geom = out["routes"][0]["geometry"]
        assert geom[0] == [0.0, 0.0] and geom[-1] == [0.0, 0.003]
    finally:
        db.close()


def test_overpass_oversized_area_rejected():
    # Span check happens before any network call.
    with pytest.raises(HTTPException) as exc:
        overpass.build_graph_for_bbox(0.0, 0.0, 5.0, 5.0)
    assert exc.value.status_code == 422


def test_osrm_default_unchanged(monkeypatch):
    # algorithm "osrm" must NOT touch the overpass builder.
    called = {"hit": False}
    monkeypatch.setattr(realworld.overpass, "build_graph_for_bbox", lambda *a, **k: called.__setitem__("hit", True) or (None, None))

    osrm_payload = {
        "code": "Ok",
        "routes": [
            {"distance": 100.0, "duration": 10.0,
             "geometry": {"coordinates": [[0.0, 0.0], [0.001, 0.0]]},
             "legs": [{"steps": []}]},
        ],
    }
    monkeypatch.setattr(realworld, "_cache_get", lambda key: osrm_payload)

    db = SessionLocal()
    try:
        req = RealRouteRequest(
            start_lat=0.0, start_lon=0.0, end_lat=0.0, end_lon=0.001,
            route_type="fastest_time", algorithm="osrm",
        )
        out = realworld.route_realworld(db, req)
        assert called["hit"] is False, "OSRM mode must not call the Overpass builder"
        assert "algorithm" not in out or out.get("algorithm") in (None, "osrm")
    finally:
        db.close()