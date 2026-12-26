"""OpenStreetMap-based real-world routing proxy.

The browser never calls third-party services directly: every request is proxied
so that a correct User-Agent is sent, responses can be normalised, and provider
outages degrade gracefully without affecting the offline Local Graph Map.
"""
from __future__ import annotations

import math
import time
from datetime import datetime
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..algorithms.graph import Graph, GraphEdge, GraphNode, haversine_km
from ..algorithms.registry import ALGORITHM_INFO, run_search
from ..core.config import settings
from ..models import Incident, Intersection, TrafficSignal
from ..schemas.system import RealRouteRequest
from . import overpass

_CACHE: dict[str, tuple[float, Any]] = {}
_CACHE_TTL_SECONDS = 120.0
_LAST_NOMINATIM_CALL = 0.0
_NOMINATIM_MIN_INTERVAL = 1.1


def _cache_get(key: str) -> Any | None:
    entry = _CACHE.get(key)
    if not entry:
        return None
    created, value = entry
    if time.time() - created > _CACHE_TTL_SECONDS:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    if len(_CACHE) > 200:
        _CACHE.clear()
    _CACHE[key] = (time.time(), value)


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.provider_timeout_seconds,
        headers={"User-Agent": settings.http_user_agent, "Accept": "application/json"},
        follow_redirects=True,
    )


def geocode(query: str, limit: int = 6) -> list[dict]:
    global _LAST_NOMINATIM_CALL
    query = query.strip()
    if len(query) < 2:
        raise HTTPException(status_code=422, detail="Enter at least two characters to search")
    cache_key = f"geocode:{query.lower()}:{limit}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    wait = _NOMINATIM_MIN_INTERVAL - (time.time() - _LAST_NOMINATIM_CALL)
    if wait > 0:
        time.sleep(wait)

    try:
        with _client() as client:
            response = client.get(
                f"{settings.nominatim_url}/search",
                params={
                    "q": query,
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "limit": limit,
                },
            )
            _LAST_NOMINATIM_CALL = time.time()
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "The OpenStreetMap location service is unavailable right now. "
                "Check the internet connection or use the Local Graph Map, which works offline. "
                f"({exc.__class__.__name__})"
            ),
        ) from exc

    results = []
    for item in payload if isinstance(payload, list) else []:
        try:
            results.append(
                {
                    "display_name": item.get("display_name", ""),
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                    "type": item.get("type", ""),
                    "category": item.get("category", ""),
                    "importance": item.get("importance", 0),
                }
            )
        except (KeyError, TypeError, ValueError):
            continue
    _cache_set(cache_key, results)
    return results


def reverse_geocode(lat: float, lon: float) -> dict:
    cache_key = f"reverse:{lat:.5f},{lon:.5f}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    global _LAST_NOMINATIM_CALL
    wait = _NOMINATIM_MIN_INTERVAL - (time.time() - _LAST_NOMINATIM_CALL)
    if wait > 0:
        time.sleep(wait)
    try:
        with _client() as client:
            response = client.get(
                f"{settings.nominatim_url}/reverse",
                params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 18},
            )
            _LAST_NOMINATIM_CALL = time.time()
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="Reverse geocoding is unavailable") from exc
    result = {
        "display_name": payload.get("display_name", f"{lat:.5f}, {lon:.5f}"),
        "lat": lat,
        "lon": lon,
    }
    _cache_set(cache_key, result)
    return result


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


def _point_to_polyline_km(lat: float, lon: float, coords: list[list[float]]) -> float:
    best = float("inf")
    for index in range(len(coords) - 1):
        lat1, lon1 = coords[index][0], coords[index][1]
        lat2, lon2 = coords[index + 1][0], coords[index + 1][1]
        # Local planar approximation is adequate at street scale.
        scale_x = 111.32 * math.cos(math.radians(lat))
        ax, ay = lon1 * scale_x, lat1 * 110.57
        bx, by = lon2 * scale_x, lat2 * 110.57
        px, py = lon * scale_x, lat * 110.57
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            distance = math.hypot(px - ax, py - ay)
        else:
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
            distance = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        best = min(best, distance)
    return best


def _peak_factor(when: datetime | None = None) -> tuple[float, bool]:
    when = when or datetime.now()
    hour = when.hour + when.minute / 60
    weekday = when.weekday()
    is_peak = (7.0 <= hour <= 10.0 or 16.5 <= hour <= 19.5) and weekday < 5
    if is_peak:
        return 1.35, True
    if weekday >= 5 and 10.0 <= hour <= 20.0:
        return 1.15, False
    return 1.05, False


def _incidents_for_route(db: Session, coords: list[list[float]]) -> list[dict]:
    if not coords:
        return []
    incidents = db.execute(
        select(Incident).where(Incident.status.in_(("open", "in_progress")))
    ).scalars().all()
    matches = []
    for incident in incidents:
        if incident.lat is None or incident.lon is None:
            continue
        distance = _point_to_polyline_km(incident.lat, incident.lon, coords)
        if distance <= 0.12:
            matches.append(
                {
                    "id": incident.id,
                    "title": incident.title,
                    "severity": incident.severity,
                    "type": incident.incident_type,
                    "blocks_road": incident.blocks_road,
                    "distance_m": round(distance * 1000, 1),
                    "approximate": True,
                    "note": (
                        "Incident coordinates are approximate and may not match the exact road "
                        "geometry; verify before relying on the reroute."
                    ),
                }
            )
    return matches


def _signal_priority(db: Session, coords: list[list[float]]) -> list[dict]:
    intersections = db.execute(select(Intersection)).scalars().all()
    signals = {signal.intersection_id: signal for signal in db.execute(select(TrafficSignal)).scalars().all()}
    nearby = []
    for intersection in intersections:
        if intersection.lat is None or intersection.lon is None:
            continue
        distance = _point_to_polyline_km(intersection.lat, intersection.lon, coords)
        if distance <= 0.25:
            signal = signals.get(intersection.id)
            nearby.append(
                {
                    "intersection": intersection.name,
                    "intersection_id": intersection.id,
                    "signal_id": signal.id if signal else None,
                    "signal": signal.name if signal else None,
                    "distance_m": round(distance * 1000, 1),
                    "recommended_action": "Hold green for the emergency approach where safe to do so",
                }
            )
    nearby.sort(key=lambda item: item["distance_m"])
    return nearby


def _graph_from_osrm(payload: dict) -> tuple[Graph, str | None, str | None]:
    """Build a weighted road graph from OSRM route geometries.

    Nodes are unique (lat, lon) points; edges are consecutive segments with
    great-circle distance weights.  Overlapping alternatives merge on shared
    points, producing a genuine branching road-network graph derived from the
    real-world polylines.  The graph is compatible with the project's Python
    search algorithms (BFS/DFS/UCS/Dijkstra/Greedy/A*).
    """
    nodes: dict[str, GraphNode] = {}
    edges: list[GraphEdge] = []
    edge_counter = 0
    first_key: str | None = None
    last_key: str | None = None

    def key_for(lat: float, lon: float) -> str:
        return f"{lat:.5f},{lon:.5f}"

    for route in payload.get("routes", []):
        coords = route.get("geometry", {}).get("coordinates", [])
        route_keys: list[str] = []
        for point in coords:
            lon, lat = point[0], point[1]
            key = key_for(lat, lon)
            route_keys.append(key)
            if key not in nodes:
                nodes[key] = GraphNode(
                    key=key,
                    name=f"Point {len(nodes) + 1}",
                    x=lon,
                    y=lat,
                    lat=lat,
                    lon=lon,
                    node_type="junction",
                )
        for index in range(len(route_keys) - 1):
            a, b = route_keys[index], route_keys[index + 1]
            if a == b:
                continue
            na, nb = nodes[a], nodes[b]
            distance = haversine_km(na.lat, na.lon, nb.lat, nb.lon)
            if distance <= 0:
                distance = 0.001
            edge_counter += 1
            edges.append(
                GraphEdge(
                    key=f"seg{edge_counter}",
                    source=a,
                    target=b,
                    name="Road segment",
                    distance_km=distance,
                    speed_limit_kmh=50.0,
                    road_type="arterial",
                    traffic_condition="free",
                    congestion_level="low",
                    status="open",
                    bidirectional=True,
                )
            )
        if route_keys:
            if first_key is None:
                first_key = route_keys[0]
            last_key = route_keys[-1]

    graph = Graph(nodes.values(), edges)
    return graph, first_key, last_key


def _geometry_length_km(coords: list[list[float]]) -> float:
    total = 0.0
    for index in range(len(coords) - 1):
        lat1, lon1 = coords[index][0], coords[index][1]
        lat2, lon2 = coords[index + 1][0], coords[index + 1][1]
        total += haversine_km(lat1, lon1, lat2, lon2)
    return total


def _route_with_overpass(db: Session, request: RealRouteRequest) -> dict:
    """Run a project algorithm on an Overpass (OpenStreetMap) road graph."""
    margin = 0.02
    south = max(-90.0, min(request.start_lat, request.end_lat) - margin)
    north = min(90.0, max(request.start_lat, request.end_lat) + margin)
    west = max(-180.0, min(request.start_lon, request.end_lon) - margin)
    east = min(180.0, max(request.start_lon, request.end_lon) + margin)

    graph, meta = overpass.build_graph_for_bbox(south, west, north, east)

    start_key = overpass.nearest_node(graph, request.start_lat, request.start_lon)
    end_key = overpass.nearest_node(graph, request.end_lat, request.end_lon)
    if not start_key or not end_key:
        raise HTTPException(status_code=422, detail="Could not snap the chosen points to the road graph.")
    if start_key == end_key:
        raise HTTPException(
            status_code=422,
            detail="The chosen start and destination map to the same road node. Pick points further apart.",
        )

    algo = request.algorithm or "dijkstra"
    result = run_search(algo, graph, start_key, end_key, route_type=request.route_type, event_limit=0)
    if result.get("status") != "success":
        raise HTTPException(
            status_code=422,
            detail=result.get("message") or "The selected algorithm could not find a path in the road graph.",
        )

    path_keys = result["path"]
    path_geom = [[graph.nodes[key].lat, graph.nodes[key].lon] for key in path_keys]
    path_edges = {leg["edge_key"] for leg in result.get("legs", [])}

    # Explored edges (visited/relaxed but not on the final path) as segments.
    explored_segments: list[list[list[float]]] = []
    seen_edges: set[str] = set()
    for event in result.get("events", []):
        edge_key = event.get("edge")
        if not edge_key or edge_key in path_edges or edge_key in seen_edges:
            continue
        edge = graph.edges.get(edge_key)
        if not edge:
            continue
        seen_edges.add(edge_key)
        a, b = graph.nodes[edge.source], graph.nodes[edge.target]
        explored_segments.append([[a.lat, a.lon], [b.lat, b.lon]])

    distance_km = _geometry_length_km(path_geom)
    free_min = distance_km / 50.0 * 60.0
    peak_factor, is_peak = _peak_factor()
    adjusted = free_min * peak_factor
    incidents = _incidents_for_route(db, path_geom)
    if request.route_type == "traffic_aware":
        for incident in incidents:
            if incident["blocks_road"]:
                adjusted += 8.0
            elif incident["severity"] == "critical":
                adjusted += 5.0
            elif incident["severity"] == "high":
                adjusted += 2.5
            else:
                adjusted += 1.0
    if request.emergency:
        adjusted *= 0.92

    label = ALGORITHM_INFO.get(algo, {}).get("label", algo)
    route = {
        "id": 0,
        "summary": f"Algorithm path ({label}) over OpenStreetMap roads",
        "distance_km": round(distance_km, 3),
        "duration_min": round(free_min, 2),
        "adjusted_duration_min": round(adjusted, 2),
        "geometry": path_geom,
        "steps": [],
        "incidents": incidents,
        "traffic_note": (
            f"Path computed by {label} on an OpenStreetMap road graph. "
            + (
                f"Simulated peak factor x{peak_factor:.2f} and recorded-incident penalties applied to the ETA."
                if request.route_type == "traffic_aware"
                else "Free-flow estimate; no live traffic feed is connected."
            )
        ),
        "priority_note": (
            "Emergency ETA applies a 0.92 signal-priority factor and is an estimate only."
            if request.emergency
            else None
        ),
        "is_recommended": True,
        "rank_metric": "algorithm_cost",
    }

    warnings = [
        "The road graph comes from OpenStreetMap data via the Overpass API. "
        "Algorithm results can differ from OSRM's road-routing results.",
        f"{label} genuinely executed over {len(graph.nodes)} nodes / {len(graph.edges)} road segments "
        f"({result['explored_count']} explored, {result['discovered_count']} discovered, "
        f"{result['execution_ms']:.2f} ms).",
        "BFS/DFS are unweighted (optimal by number of edges, not by weighted cost). "
        "Dijkstra/UCS/A* use distance or travel-time weights.",
    ]
    if meta.get("source") == "cache":
        cached_at = meta.get("cached_at")
        when = cached_at and datetime.utcfromtimestamp(cached_at).strftime("%Y-%m-%d %H:%M UTC")
        warnings.append(f"Using cached road data from {when} (all Overpass servers were unreachable).")
    if request.route_type == "traffic_aware":
        warnings.append(
            "Traffic-aware ETA uses a simulated time-of-day factor plus recorded-incident penalties; "
            "it is not a live traffic feed."
        )

    return {
        "provider": {
            "tiles": "OpenStreetMap",
            "geocoding": "Nominatim",
            "routing": f"Overpass road graph + {label}",
            "attribution": "© OpenStreetMap contributors",
        },
        "data_source": "live_road_network",
        "traffic_data_source": "simulated" if request.route_type == "traffic_aware" else "none",
        "route_type": request.route_type,
        "emergency": request.emergency,
        "algorithm": algo,
        "algorithm_label": label,
        "algorithm_metrics": {
            "status": result.get("status"),
            "is_optimal": result.get("is_optimal"),
            "explored_count": result.get("explored_count"),
            "discovered_count": result.get("discovered_count"),
            "execution_ms": result.get("execution_ms"),
            "total_cost": result.get("total_cost"),
            "hops": result.get("hops"),
            "graph_nodes": len(graph.nodes),
            "graph_edges": len(graph.edges),
            "optimality_note": result.get("optimality_note"),
        },
        "routes": [route],
        "explored_segments": explored_segments,
        "signal_priority": _signal_priority(db, path_geom) if request.emergency else [],
        "warnings": warnings,
        "request": request.model_dump(),
    }


def route_realworld(db: Session, request: RealRouteRequest) -> dict:
    # Non-OSRM algorithms run on an OpenStreetMap (Overpass) road graph.
    if request.algorithm and request.algorithm != "osrm":
        return _route_with_overpass(db, request)

    coords = f"{request.start_lon},{request.start_lat};{request.end_lon},{request.end_lat}"
    cache_key = f"route:{coords}:{request.alternatives}:{request.algorithm}"
    cached = _cache_get(cache_key)
    if cached is not None:
        payload = cached
    else:
        try:
            with _client() as client:
                response = client.get(
                    f"{settings.osrm_base_url}/route/v1/driving/{coords}",
                    params={
                        "alternatives": "3" if (request.alternatives or request.algorithm) else "false",
                        "overview": "full",
                        "geometries": "geojson",
                        "steps": "true",
                        "annotations": "false",
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=503,
                detail=(
                    "The real-world routing service (OSRM) is unavailable. Internet access or the "
                    "provider may be down. The Local Graph Map continues to work offline. "
                    f"({exc.__class__.__name__})"
                ),
            ) from exc
        _cache_set(cache_key, payload)

    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise HTTPException(
            status_code=422,
            detail=payload.get("message") or "No driving route could be found between these points.",
        )

    peak_factor, is_peak = _peak_factor()
    routes = []
    for index, route in enumerate(payload["routes"]):
        geometry = route.get("geometry", {}).get("coordinates", [])
        latlon = [[lat, lon] for lon, lat in geometry]
        distance_km = route["distance"] / 1000.0
        duration_min = route["duration"] / 60.0
        incidents = _incidents_for_route(db, latlon)

        adjusted = duration_min * peak_factor
        if request.route_type == "traffic_aware":
            for incident in incidents:
                if incident["blocks_road"]:
                    adjusted += 8.0
                elif incident["severity"] == "critical":
                    adjusted += 5.0
                elif incident["severity"] == "high":
                    adjusted += 2.5
                else:
                    adjusted += 1.0
        if request.emergency:
            # Priority does not physically shorten the road; this estimate only
            # models reduced signal waiting and is labelled accordingly.
            adjusted *= 0.92

        steps = []
        for leg in route.get("legs", []):
            for step in leg.get("steps", []):
                maneuver = step.get("maneuver", {})
                steps.append(
                    {
                        "name": step.get("name") or "Unnamed road",
                        "distance_m": round(step.get("distance", 0), 1),
                        "duration_s": round(step.get("duration", 0), 1),
                        "type": maneuver.get("type"),
                        "modifier": maneuver.get("modifier"),
                        "instruction": _instruction(maneuver, step.get("name")),
                    }
                )

        routes.append(
            {
                "id": index,
                "summary": _summary(route),
                "distance_km": round(distance_km, 3),
                "duration_min": round(duration_min, 2),
                "adjusted_duration_min": round(adjusted, 2),
                "geometry": latlon,
                "steps": steps,
                "incidents": incidents,
                "traffic_note": (
                    f"Simulated peak factor x{peak_factor:.2f} applied"
                    + (" (weekday peak window)" if is_peak else "")
                    + ". OSRM does not provide live traffic speeds."
                )
                if request.route_type == "traffic_aware"
                else "Free-flow duration from OSRM road-network data; no live traffic feed is connected.",
                "priority_note": (
                    "Emergency ETA applies a 0.92 signal-priority factor and is an estimate only."
                    if request.emergency
                    else None
                ),
            }
        )

    if request.algorithm and request.algorithm != "osrm":
        graph, start_key, end_key = _graph_from_osrm(payload)
        if not start_key or not end_key or start_key == end_key:
            raise HTTPException(
                status_code=422,
                detail="A road graph could not be constructed from the provider geometry for these points.",
            )
        algo = request.algorithm
        algo_result = run_search(
            algo, graph, start_key, end_key, route_type=request.route_type, event_limit=0
        )
        if algo_result.get("status") != "success":
            raise HTTPException(
                status_code=422,
                detail=algo_result.get("message") or "The selected algorithm could not find a path.",
            )

        algo_geom = [
            [graph.nodes[key].lat, graph.nodes[key].lon] for key in algo_result["path"]
        ]
        algo_distance = _geometry_length_km(algo_geom)
        algo_duration = algo_distance / 50.0 * 60.0
        peak_factor, is_peak = _peak_factor()
        algo_adjusted = algo_duration * peak_factor

        algorithm_route = {
            "id": 0,
            "summary": f"Algorithm path ({ALGORITHM_INFO.get(algo, {}).get('label', algo)})",
            "distance_km": round(algo_distance, 3),
            "duration_min": round(algo_duration, 2),
            "adjusted_duration_min": round(algo_adjusted, 2),
            "geometry": algo_geom,
            "steps": [],
            "incidents": _incidents_for_route(db, algo_geom),
            "traffic_note": (
                f"Path computed by the {ALGORITHM_INFO.get(algo, {}).get('label', algo)} algorithm "
                "over a road-network graph built from the provider's real-world route geometry. "
                + (f"Simulated peak factor x{peak_factor:.2f} applied." if request.route_type == "traffic_aware" else "")
            ),
            "priority_note": (
                "Emergency ETA applies a 0.92 signal-priority factor and is an estimate only."
                if request.emergency
                else None
            ),
            "is_recommended": True,
            "rank_metric": "algorithm_cost",
        }

        alternatives = []
        for index, route in enumerate(routes):
            alternatives.append(
                {
                    "id": index + 1,
                    "summary": route["summary"],
                    "distance_km": route["distance_km"],
                    "duration_min": route["duration_min"],
                    "adjusted_duration_min": route["adjusted_duration_min"],
                    "geometry": route["geometry"],
                    "steps": route["steps"],
                    "incidents": route["incidents"],
                    "traffic_note": route["traffic_note"],
                    "priority_note": None,
                    "is_recommended": False,
                    "rank_metric": "osrm_reference",
                }
            )

        all_routes = [algorithm_route] + alternatives
        best = algorithm_route
        signal_priority = _signal_priority(db, best["geometry"]) if request.emergency else []
        warnings = [
            "Real-world routing uses the public OSRM demo server and OpenStreetMap data. "
            "Do not use it for navigation-critical or emergency dispatch decisions.",
            f"The selected {ALGORITHM_INFO.get(algo, {}).get('label', algo)} algorithm genuinely executed over a "
            "road-network graph constructed from the provider's real-world route geometry "
            f"({algo_result['explored_count']} nodes explored, {algo_result['discovered_count']} discovered, "
            f"{algo_result['execution_ms']:.2f} ms).",
            "BFS minimises the number of road segments; Dijkstra and A* minimise travelled distance. "
            "The provider's own routes are shown as dashed references.",
        ]
        return {
            "provider": {
                "tiles": "OpenStreetMap",
                "geocoding": "Nominatim",
                "routing": "OSRM public demo server (graph source)",
                "attribution": "© OpenStreetMap contributors, routing by OSRM, geocoding by Nominatim",
            },
            "data_source": "live_road_network",
            "traffic_data_source": "simulated" if request.route_type == "traffic_aware" else "none",
            "route_type": request.route_type,
            "emergency": request.emergency,
            "algorithm": algo,
            "algorithm_label": ALGORITHM_INFO.get(algo, {}).get("label", algo),
            "algorithm_metrics": {
                "status": algo_result.get("status"),
                "is_optimal": algo_result.get("is_optimal"),
                "explored_count": algo_result.get("explored_count"),
                "discovered_count": algo_result.get("discovered_count"),
                "execution_ms": algo_result.get("execution_ms"),
                "total_cost": algo_result.get("total_cost"),
                "hops": algo_result.get("hops"),
                "graph_nodes": len(graph.nodes),
                "graph_edges": len(graph.edges),
            },
            "routes": all_routes,
            "signal_priority": signal_priority,
            "warnings": warnings,
            "request": request.model_dump(),
        }

    if request.route_type == "shortest_distance":
        routes.sort(key=lambda item: item["distance_km"])
        metric = "distance_km"
    else:
        routes.sort(key=lambda item: item["adjusted_duration_min"])
        metric = "adjusted_duration_min"
    for index, route in enumerate(routes):
        route["id"] = index
        route["is_recommended"] = index == 0
        route["rank_metric"] = metric

    warnings = [
        "Real-world routing uses the public OSRM demo server and OpenStreetMap data. "
        "Do not use it for navigation-critical or emergency dispatch decisions.",
        "Traffic-aware adjustments are simulated from time-of-day factors and stored incidents, "
        "not a live traffic feed.",
    ]
    if any(route["incidents"] for route in routes):
        warnings.append(
            "One or more recorded incidents lie near these routes. OSRM cannot automatically "
            "exclude them, so review the flagged segments before relying on the route."
        )

    best = routes[0]
    signal_priority = _signal_priority(db, best["geometry"]) if request.emergency else []
    return {
        "provider": {
            "tiles": "OpenStreetMap",
            "geocoding": "Nominatim",
            "routing": "OSRM public demo server",
            "attribution": "© OpenStreetMap contributors, routing by OSRM, geocoding by Nominatim",
        },
        "data_source": "live_road_network",
        "traffic_data_source": "simulated" if request.route_type == "traffic_aware" else "none",
        "route_type": request.route_type,
        "emergency": request.emergency,
        "routes": routes,
        "signal_priority": signal_priority,
        "warnings": warnings,
        "request": request.model_dump(),
    }


def _instruction(maneuver: dict, name: str | None) -> str:
    mtype = (maneuver.get("type") or "").replace("_", " ")
    modifier = maneuver.get("modifier")
    road = name or "the road"
    if mtype:
        return f"{mtype.title()}{(' ' + modifier) if modifier else ''} onto {road}"
    return f"Continue on {road}"


def _summary(route: dict) -> str:
    names = []
    for leg in route.get("legs", []):
        for step in leg.get("steps", []):
            name = step.get("name")
            if name and name not in names:
                names.append(name)
            if len(names) >= 3:
                break
    return " via ".join(names) if names else "Direct route"


def provider_status() -> dict:
    """Lightweight diagnostic for the Settings page."""
    status = {"osrm": "unknown", "nominatim": "unknown", "checked_at": datetime.now().isoformat()}
    try:
        with _client() as client:
            response = client.get(f"{settings.osrm_base_url}/route/v1/driving/0,0;0.001,0.001")
            status["osrm"] = "online" if response.status_code < 500 else f"http_{response.status_code}"
    except httpx.HTTPError:
        status["osrm"] = "offline"
    try:
        with _client() as client:
            response = client.get(
                f"{settings.nominatim_url}/search", params={"q": "test", "format": "jsonv2", "limit": 1}
            )
            status["nominatim"] = "online" if response.status_code < 500 else f"http_{response.status_code}"
    except httpx.HTTPError:
        status["nominatim"] = "offline"
    return status
