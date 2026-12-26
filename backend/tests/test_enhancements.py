"""Tests for the two enhancements:

1. Real-World Map algorithm selection (BFS/Dijkstra/A*) genuinely executing on
   a road graph built from OSRM geometry.
2. Local Graph Map alternative routes returned by /api/routes/find.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402
from app.algorithms.registry import run_search  # noqa: E402
from app.services.alternatives import compute_alternatives  # noqa: E402
from app.services import maps as map_service  # noqa: E402
from app.services.realworld import _graph_from_osrm  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)


def _admin_token() -> str:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "Admin@123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


# ---------------------------------------------------------------- requirement 2
def test_alternatives_are_distinct_and_unique():
    db = SessionLocal()
    try:
        graph, _ = map_service.build_graph(db, 1)
        primary = run_search("dijkstra", graph, "U01", "A01", route_type="shortest_distance")
        assert primary["status"] == "success"
        alts = compute_alternatives(
            graph, "U01", "A01", "dijkstra", "shortest_distance", primary["path"], max_alternatives=4
        )
        primary_sig = tuple(primary["path"])
        seen = {primary_sig}
        for alt in alts:
            sig = tuple(alt["path"])
            assert sig != primary_sig, "alternative must differ from the primary path"
            assert sig not in seen, "alternatives must be unique"
            seen.add(sig)
            assert alt["total_distance_km"] > 0
    finally:
        db.close()


def test_find_route_returns_alternatives():
    token = _admin_token()
    resp = client.post(
        "/api/routes/find",
        json={
            "map_id": 1,
            "start": "U01",
            "destination": "A01",
            "algorithm": "dijkstra",
            "route_type": "shortest_distance",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    assert "alternatives" in body
    assert isinstance(body["alternatives"], list)


# ---------------------------------------------------------------- requirement 1
def test_realworld_graph_runs_selected_algorithms():
    # Synthetic OSRM payload: two routes sharing endpoints (a branching graph).
    payload = {
        "routes": [
            {"geometry": {"coordinates": [[0.0, 0.0], [0.001, 0.0], [0.002, 0.0], [0.003, 0.0]]}},
            {"geometry": {"coordinates": [[0.0, 0.0], [0.001, 0.001], [0.002, 0.001], [0.003, 0.0]]}},
        ]
    }
    graph, start_key, end_key = _graph_from_osrm(payload)
    assert start_key is not None and end_key is not None
    assert len(graph.nodes) >= 4
    for algo in ("bfs", "dijkstra", "astar"):
        result = run_search(algo, graph, start_key, end_key, route_type="shortest_distance", event_limit=0)
        assert result["status"] == "success", f"{algo} failed"
        assert result["path"][0] == start_key
        assert result["path"][-1] == end_key
        assert result["total_distance_km"] > 0