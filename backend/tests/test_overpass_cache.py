"""Unit tests for Overpass graph building and disk cache round-trip."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import overpass  # noqa: E402


def test_build_graph_from_out_geom():
    data = {
        "elements": [
            {
                "type": "way",
                "tags": {"highway": "primary", "name": "Main St"},
                "geometry": [
                    {"lat": 0.0, "lon": 0.0},
                    {"lat": 0.0, "lon": 0.001},
                    {"lat": 0.0, "lon": 0.002},
                ],
            }
        ]
    }
    graph = overpass._build_graph(data)
    assert len(graph.nodes) == 3
    assert len(graph.edges) == 2
    for edge in graph.edges.values():
        assert edge.distance_km > 0
        assert edge.speed_limit_kmh > 0


def test_cache_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(overpass, "_CACHE_DIR", tmp_path)
    data = {
        "elements": [
            {
                "type": "way",
                "tags": {"highway": "residential"},
                "geometry": [{"lat": 1.0, "lon": 1.0}, {"lat": 1.0, "lon": 1.001}],
            }
        ]
    }
    graph = overpass._build_graph(data)
    key = "1.0000,1.0000,1.0010,1.0010"
    overpass._cache_set(key, graph)
    cached = overpass._cache_get(key)
    assert cached is not None
    restored = overpass._graph_from_cache(cached)
    assert len(restored.nodes) == len(graph.nodes)
    assert len(restored.edges) == len(graph.edges)