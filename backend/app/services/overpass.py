"""OpenStreetMap Overpass road-graph builder for real-world algorithm routing.

Robust fetcher: tries several public Overpass endpoints in order, retries with
exponential backoff, uses a long matching timeout, requests only drivable roads
with ``out geom`` (small payload), and keeps a disk cache of successful graphs
keyed by rounded bounding box.  If every server fails but a cached graph exists,
the cache is used and the caller is told.  No third-party pathfinding library is
used: the project's own algorithms run on the returned graph.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import httpx
from fastapi import HTTPException

from ..algorithms.graph import Graph, GraphEdge, GraphNode, haversine_km
from ..core import paths
from ..core.config import settings

# Endpoints (configurable via AITMS_OVERPASS_ENDPOINTS, comma-separated).
DEFAULT_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# Drivable roads only (keeps the payload small and the graph relevant).
_DRIVABLE = (
    "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street"
    "(motorway_link|trunk_link|primary_link|secondary_link|tertiary_link)?"
)

# Safety caps.
MAX_SPAN_DEG = 0.6      # reject a bounding box wider/taller than ~0.6 degrees
MAX_NODES = 25000       # reject graphs denser than this
REQUEST_TIMEOUT = 90.0  # seconds (matches the Overpass [timeout:90])
MAX_ATTEMPTS_PER_ENDPOINT = 2

_CACHE_DIR = paths.DATA_DIR / "cache" / "overpass"
_LOCK = threading.Lock()


def _endpoints() -> list[str]:
    raw = os.environ.get("AITMS_OVERPASS_ENDPOINTS", "").strip()
    if raw:
        return [url.strip() for url in raw.split(",") if url.strip()]
    return list(DEFAULT_ENDPOINTS)


def _cache_path(cache_key: str) -> Any:
    safe = cache_key.replace(",", "_").replace(".", "_")
    return _CACHE_DIR / f"{safe}.json"


def _cache_get(cache_key: str) -> Any | None:
    path = _cache_path(cache_key)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def _cache_set(cache_key: str, graph: Graph) -> None:
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "created_at": time.time(),
            "nodes": [
                {"key": n.key, "name": n.name, "lat": n.lat, "lon": n.lon}
                for n in graph.nodes.values()
            ],
            "edges": [
                {
                    "key": e.key, "source": e.source, "target": e.target, "name": e.name,
                    "distance_km": e.distance_km, "speed_limit_kmh": e.speed_limit_kmh,
                    "road_type": e.road_type,
                }
                for e in graph.edges.values()
            ],
        }
        with _cache_path(cache_key).open("w", encoding="utf-8") as handle:
            json.dump(payload, handle)
    except Exception:
        pass


def _graph_from_cache(payload: dict) -> Graph:
    nodes = [
        GraphNode(key=n["key"], name=n["name"], x=n["lon"], y=n["lat"], lat=n["lat"], lon=n["lon"], node_type="junction")
        for n in payload.get("nodes", [])
    ]
    edges = [
        GraphEdge(
            key=e["key"], source=e["source"], target=e["target"], name=e["name"],
            distance_km=e["distance_km"], speed_limit_kmh=e["speed_limit_kmh"],
            road_type=e["road_type"], traffic_condition="free", congestion_level="low",
            status="open", bidirectional=True,
        )
        for e in payload.get("edges", [])
    ]
    return Graph(nodes, edges)


def _build_graph(data: dict) -> Graph:
    elements = data.get("elements", []) if isinstance(data, dict) else []
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    counter = 0
    for element in elements:
        if element.get("type") != "way":
            continue
        tags = element.get("tags", {}) or {}
        highway = tags.get("highway") or ""
        if not highway:
            continue
        speed, road_type = _speed_for(highway)
        # Prefer inline geometry (out geom); fall back to node refs.
        geom = element.get("geometry") or []
        way_keys: list[str] = []
        if geom:
            for point in geom:
                lat, lon = point.get("lat"), point.get("lon")
                if lat is None or lon is None:
                    continue
                key = f"{lat:.5f},{lon:.5f}"
                way_keys.append(key)
                if key not in nodes:
                    nodes[key] = GraphNode(key=key, name=tags.get("name") or f"Node {len(nodes)+1}", x=lon, y=lat, lat=lat, lon=lon, node_type="junction")
        else:
            for ref in element.get("nodes", []):
                key = f"ref{ref}"
                way_keys.append(key)
        for index in range(len(way_keys) - 1):
            a, b = way_keys[index], way_keys[index + 1]
            if a == b or a not in nodes or b not in nodes:
                continue
            na, nb = nodes[a], nodes[b]
            distance = haversine_km(na.lat, na.lon, nb.lat, nb.lon)
            if distance <= 0:
                distance = 0.001
            counter += 1
            edges.append(GraphEdge(key=f"w{counter}", source=a, target=b, name=tags.get("name") or "Road",
                                   distance_km=distance, speed_limit_kmh=speed, road_type=road_type,
                                   traffic_condition="free", congestion_level="low", status="open", bidirectional=True))
    return Graph(nodes.values(), edges)


def _speed_for(highway: str) -> tuple[float, str]:
    base = highway.replace("_link", "")
    table = {
        "motorway": (110.0, "highway"), "trunk": (90.0, "highway"),
        "primary": (70.0, "arterial"), "secondary": (55.0, "arterial"),
        "tertiary": (45.0, "collector"), "residential": (35.0, "local"),
        "living_street": (20.0, "local"), "unclassified": (40.0, "collector"),
    }
    return table.get(base, (40.0, "collector"))


def build_graph_for_bbox(south: float, west: float, north: float, east: float) -> tuple[Graph, dict]:
    if north <= south or east <= west:
        raise HTTPException(status_code=422, detail="Invalid bounding box (north must exceed south, east must exceed west).")
    if (north - south) > MAX_SPAN_DEG or (east - west) > MAX_SPAN_DEG:
        raise HTTPException(
            status_code=422,
            detail=(
                "The selected area is too large for the OpenStreetMap graph builder. "
                "Pick a smaller area (a few kilometres across) and try again."
            ),
        )

    cache_key = f"{south:.4f},{west:.4f},{north:.4f},{east:.4f}"
    cached = _cache_get(cache_key)
    if cached is not None:
        graph = _graph_from_cache(cached)
        return graph, {"source": "cache", "cached_at": cached.get("created_at")}

    query = (
        f'[out:json][timeout:{int(REQUEST_TIMEOUT)}];'
        f'way["highway"~"^{_DRIVABLE}$"]({south},{west},{north},{east});out geom;'
    )

    last_error: Exception | None = None
    with _LOCK:
        cached = _cache_get(cache_key)
        if cached is not None:
            return _graph_from_cache(cached), {"source": "cache", "cached_at": cached.get("created_at")}

        for endpoint in _endpoints():
            for attempt in range(MAX_ATTEMPTS_PER_ENDPOINT):
                try:
                    with httpx.Client(
                        timeout=REQUEST_TIMEOUT,
                        headers={"User-Agent": settings.http_user_agent, "Accept": "application/json"},
                    ) as client:
                        response = client.post(endpoint, data={"data": query})
                        response.raise_for_status()
                        data = response.json()
                    graph = _build_graph(data)
                    if not graph.nodes or not graph.edges:
                        last_error = ValueError("empty graph")
                        break
                    if len(graph.nodes) > MAX_NODES:
                        raise HTTPException(
                            status_code=422,
                            detail=f"The selected area contains too many road nodes ({len(graph.nodes)}). Pick a smaller area.",
                        )
                    _cache_set(cache_key, graph)
                    return graph, {"source": "live", "endpoint": endpoint}
                except HTTPException:
                    raise
                except Exception as exc:  # network/parse errors -> retry / next endpoint
                    last_error = exc
                    if attempt < MAX_ATTEMPTS_PER_ENDPOINT - 1:
                        time.sleep(1.5 * (2 ** attempt))

    # All servers failed -> fall back to disk cache if present.
    cached = _cache_get(cache_key)
    if cached is not None:
        return _graph_from_cache(cached), {"source": "cache", "cached_at": cached.get("created_at")}

    raise HTTPException(
        status_code=503,
        detail=(
            "The OpenStreetMap Overpass service is unavailable right now. "
            "Check the internet connection, try a smaller area, or use OSRM / the Local Graph Map. "
            f"({last_error.__class__.__name__})"
        ),
    )


def nearest_node(graph: Graph, lat: float, lon: float) -> str | None:
    best: str | None = None
    best_distance = float("inf")
    for key, node in graph.nodes.items():
        if node.lat is None or node.lon is None:
            continue
        d = (node.lat - lat) ** 2 + (node.lon - lon) ** 2
        if d < best_distance:
            best_distance = d
            best = key
    return best


__all__ = ["build_graph_for_bbox", "nearest_node"]