"""Map persistence, graph assembly and validation services."""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..algorithms.graph import (
    INCIDENT_PENALTY_MINUTES,
    Graph,
    GraphEdge,
    GraphNode,
    GraphValidationError,
)
from ..core import paths
from ..models import CustomMap, Incident, MapEdge, MapNode

DEFAULT_MAP_FILE = paths.DEFAULT_MAP_JSON


# --------------------------------------------------------------------- loading
def load_map(db: Session, map_id: int | None = None) -> CustomMap:
    stmt = select(CustomMap).options(
        selectinload(CustomMap.nodes), selectinload(CustomMap.edges)
    )
    if map_id is not None:
        stmt = stmt.where(CustomMap.id == map_id)
    else:
        stmt = stmt.where(CustomMap.is_default.is_(True))
    custom_map = db.execute(stmt).scalars().first()
    if custom_map is None and map_id is not None:
        raise HTTPException(status_code=404, detail=f"Map {map_id} was not found")
    if custom_map is None:
        custom_map = db.execute(
            select(CustomMap)
            .options(selectinload(CustomMap.nodes), selectinload(CustomMap.edges))
            .order_by(CustomMap.id)
        ).scalars().first()
    if custom_map is None:
        raise HTTPException(status_code=404, detail="No map is available. Create a map first.")
    return custom_map


def get_map_by_id(db: Session, map_id: int) -> CustomMap:
    custom_map = db.execute(
        select(CustomMap)
        .options(selectinload(CustomMap.nodes), selectinload(CustomMap.edges))
        .where(CustomMap.id == map_id)
    ).scalars().first()
    if custom_map is None:
        raise HTTPException(status_code=404, detail=f"Map {map_id} was not found")
    return custom_map


def build_graph(
    db: Session,
    map_id: int | None = None,
    *,
    extra_blocked_edges: set[str] | None = None,
    include_incidents: bool = True,
) -> tuple[Graph, CustomMap]:
    custom_map = load_map(db, map_id)
    id_to_key = {node.id: node.key for node in custom_map.nodes}

    nodes = [
        GraphNode(
            key=node.key,
            name=node.name,
            x=node.x,
            y=node.y,
            lat=node.lat,
            lon=node.lon,
            node_type=node.node_type,
        )
        for node in custom_map.nodes
    ]

    blocked = set(extra_blocked_edges or set())
    penalties: dict[str, float] = {}
    if include_incidents:
        incidents = db.execute(
            select(Incident).where(
                Incident.map_id == custom_map.id,
                Incident.edge_key.is_not(None),
                Incident.status.in_(("open", "in_progress")),
            )
        ).scalars().all()
        for incident in incidents:
            if incident.edge_key and incident.blocks_road:
                blocked.add(incident.edge_key)
            if incident.edge_key:
                penalty = INCIDENT_PENALTY_MINUTES.get(incident.severity, 2.0)
                penalties[incident.edge_key] = max(penalties.get(incident.edge_key, 0.0), penalty)

    edges: list[GraphEdge] = []
    for edge in custom_map.edges:
        source_key = id_to_key.get(edge.source_node_id)
        target_key = id_to_key.get(edge.target_node_id)
        if not source_key or not target_key:
            continue
        edges.append(
            GraphEdge(
                key=edge.key,
                source=source_key,
                target=target_key,
                name=edge.name or edge.key,
                distance_km=edge.distance_km,
                speed_limit_kmh=edge.speed_limit_kmh,
                road_type=edge.road_type,
                traffic_condition=edge.traffic_condition,
                congestion_level=edge.congestion_level,
                status=edge.status,
                bidirectional=edge.is_bidirectional,
                lanes=edge.lanes,
            )
        )

    try:
        graph = Graph(nodes, edges, blocked_edge_keys=blocked, incident_penalties=penalties)
    except GraphValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Stored map is invalid: {exc}") from exc
    return graph, custom_map


# ------------------------------------------------------------------ serialising
def serialize_map(custom_map: CustomMap) -> dict[str, Any]:
    key_by_id = {node.id: node.key for node in custom_map.nodes}
    nodes = sorted(custom_map.nodes, key=lambda node: (node.key, node.id))
    edges = sorted(custom_map.edges, key=lambda edge: (edge.key or "", edge.id))

    node_payload = [
        {
            "id": node.id,
            "key": node.key,
            "name": node.name,
            "x": node.x,
            "y": node.y,
            "lat": node.lat,
            "lon": node.lon,
            "node_type": node.node_type,
        }
        for node in nodes
    ]
    edge_payload = [
        {
            "id": edge.id,
            "key": edge.key,
            "name": edge.name,
            "source_key": key_by_id.get(edge.source_node_id, ""),
            "target_key": key_by_id.get(edge.target_node_id, ""),
            "distance_km": edge.distance_km,
            "speed_limit_kmh": edge.speed_limit_kmh,
            "road_type": edge.road_type,
            "traffic_condition": edge.traffic_condition,
            "congestion_level": edge.congestion_level,
            "status": edge.status,
            "is_bidirectional": edge.is_bidirectional,
            "lanes": edge.lanes,
        }
        for edge in edges
    ]

    adjacency: dict[str, set[str]] = {node["key"]: set() for node in node_payload}
    blocked = 0
    total_km = 0.0
    for edge in edge_payload:
        total_km += edge["distance_km"]
        if edge["status"] == "blocked":
            blocked += 1
            continue
        adjacency[edge["source_key"]].add(edge["target_key"])
        if edge["is_bidirectional"]:
            adjacency[edge["target_key"]].add(edge["source_key"])
    connected = True
    if node_payload:
        seen = {node_payload[0]["key"]}
        stack = [node_payload[0]["key"]]
        while stack:
            current = stack.pop()
            for neighbour in adjacency.get(current, set()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
        connected = len(seen) == len(node_payload)

    return {
        "id": custom_map.id,
        "name": custom_map.name,
        "description": custom_map.description,
        "is_default": custom_map.is_default,
        "canvas_width": custom_map.canvas_width,
        "canvas_height": custom_map.canvas_height,
        "nodes": node_payload,
        "edges": edge_payload,
        "stats": {
            "node_count": len(node_payload),
            "edge_count": len(edge_payload),
            "blocked_count": blocked,
            "total_length_km": round(total_km, 2),
            "connected": connected,
            "road_types": dict(Counter(edge["road_type"] for edge in edge_payload)),
        },
    }


def map_summary(custom_map: CustomMap) -> dict[str, Any]:
    return {
        "id": custom_map.id,
        "name": custom_map.name,
        "description": custom_map.description,
        "is_default": custom_map.is_default,
        "canvas_width": custom_map.canvas_width,
        "canvas_height": custom_map.canvas_height,
        "node_count": len(custom_map.nodes),
        "edge_count": len(custom_map.edges),
    }


# ------------------------------------------------------------------- validation
def validate_payload(nodes: list[dict], edges: list[dict]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    keys = [node["key"] for node in nodes]
    if len(keys) != len(set(keys)):
        errors.append("Node keys must be unique.")
    known = set(keys)
    if len(nodes) < 2:
        warnings.append("A routable map normally needs at least two locations.")
    if not edges:
        warnings.append("No roads have been defined yet.")

    for edge in edges:
        label = edge.get("key") or f"{edge.get('source_key')}->{edge.get('target_key')}"
        if edge["source_key"] not in known or edge["target_key"] not in known:
            errors.append(f"Road {label} references a node that does not exist.")
        if edge["source_key"] == edge["target_key"]:
            errors.append(f"Road {label} connects a location to itself.")
        if edge["distance_km"] <= 0:
            errors.append(f"Road {label} must have a positive distance.")
        if edge["speed_limit_kmh"] <= 0:
            errors.append(f"Road {label} must have a positive speed limit.")

    adjacency: dict[str, set[str]] = {key: set() for key in known}
    for edge in edges:
        if edge["source_key"] in known and edge["target_key"] in known:
            if edge.get("status") == "blocked":
                continue
            adjacency[edge["source_key"]].add(edge["target_key"])
            if edge.get("is_bidirectional", True):
                adjacency[edge["target_key"]].add(edge["source_key"])
    connected = True
    if nodes:
        seen = {nodes[0]["key"]}
        stack = [nodes[0]["key"]]
        while stack:
            current = stack.pop()
            for neighbour in adjacency.get(current, set()):
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append(neighbour)
        connected = len(seen) == len(known)
        if not connected:
            warnings.append("The network is not fully connected; some pairs will have no route.")

    for key, neighbours in adjacency.items():
        if not neighbours:
            warnings.append(f"Location {key} has no open road connection.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "connected": connected,
    }


# -------------------------------------------------------------------- mutation
def replace_graph(db: Session, custom_map: CustomMap, nodes: list, edges: list) -> CustomMap:
    """Replace a map's nodes and roads with a validated payload."""
    keys = [node.key for node in nodes]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=422, detail="Node keys must be unique")
    known = set(keys)
    for edge in edges:
        if edge.source_key not in known or edge.target_key not in known:
            raise HTTPException(
                status_code=422,
                detail=f"Road {edge.key or '(new)'} references an unknown location",
            )

    db.query(MapEdge).filter(MapEdge.map_id == custom_map.id).delete(synchronize_session=False)
    db.query(MapNode).filter(MapNode.map_id == custom_map.id).delete(synchronize_session=False)
    db.flush()
    db.expire(custom_map, ["nodes", "edges"])

    node_by_key: dict[str, MapNode] = {}
    for item in nodes:
        node = MapNode(
            map_id=custom_map.id,
            key=item.key,
            name=item.name,
            x=item.x,
            y=item.y,
            lat=item.lat,
            lon=item.lon,
            node_type=item.node_type,
        )
        db.add(node)
        node_by_key[item.key] = node
    db.flush()

    for index, item in enumerate(edges, start=1):
        edge = MapEdge(
            map_id=custom_map.id,
            key=item.key or f"RD-{index:03d}",
            name=item.name,
            source_node_id=node_by_key[item.source_key].id,
            target_node_id=node_by_key[item.target_key].id,
            distance_km=item.distance_km,
            speed_limit_kmh=item.speed_limit_kmh,
            road_type=item.road_type,
            traffic_condition=item.traffic_condition,
            congestion_level=item.congestion_level,
            status=item.status,
            is_bidirectional=item.is_bidirectional,
            lanes=item.lanes,
        )
        db.add(edge)
    db.commit()
    return get_map_by_id(db, custom_map.id)


def export_payload(custom_map: CustomMap) -> dict[str, Any]:
    payload = serialize_map(custom_map)
    return {
        "format": "aitms-map",
        "version": 1,
        "name": payload["name"],
        "description": payload["description"],
        "canvas_width": payload["canvas_width"],
        "canvas_height": payload["canvas_height"],
        "nodes": [
            {
                "key": node["key"],
                "name": node["name"],
                "x": node["x"],
                "y": node["y"],
                "lat": node["lat"],
                "lon": node["lon"],
                "node_type": node["node_type"],
            }
            for node in payload["nodes"]
        ],
        "edges": [
            {
                "key": edge["key"],
                "name": edge["name"],
                "source_key": edge["source_key"],
                "target_key": edge["target_key"],
                "distance_km": edge["distance_km"],
                "speed_limit_kmh": edge["speed_limit_kmh"],
                "road_type": edge["road_type"],
                "traffic_condition": edge["traffic_condition"],
                "congestion_level": edge["congestion_level"],
                "status": edge["status"],
                "is_bidirectional": edge["is_bidirectional"],
                "lanes": edge["lanes"],
            }
            for edge in payload["edges"]
        ],
    }


def load_default_payload() -> dict[str, Any]:
    if not DEFAULT_MAP_FILE.exists():
        raise HTTPException(
            status_code=500,
            detail="Default map data is missing. Run scripts/init_database.py to restore it.",
        )
    return json.loads(DEFAULT_MAP_FILE.read_text(encoding="utf-8"))


def ensure_default_map(db: Session, created_by: int | None = None) -> CustomMap:
    """Create (never overwrite) the default city map if it is absent."""
    existing = db.execute(
        select(CustomMap).where(CustomMap.is_default.is_(True))
    ).scalars().first()
    if existing:
        return get_map_by_id(db, existing.id)

    payload = load_default_payload()
    custom_map = CustomMap(
        name=payload["name"],
        description=payload["description"],
        is_default=True,
        created_by=created_by,
        canvas_width=payload["canvas_width"],
        canvas_height=payload["canvas_height"],
    )
    db.add(custom_map)
    db.flush()

    node_by_key: dict[str, MapNode] = {}
    for item in payload["nodes"]:
        node = MapNode(map_id=custom_map.id, **item)
        db.add(node)
        node_by_key[item["key"]] = node
    db.flush()
    for item in payload["edges"]:
        item = dict(item)
        source = node_by_key[item.pop("source_key")]
        target = node_by_key[item.pop("target_key")]
        db.add(
            MapEdge(
                map_id=custom_map.id,
                source_node_id=source.id,
                target_node_id=target.id,
                **item,
            )
        )
    db.commit()
    return get_map_by_id(db, custom_map.id)


def reset_default_map(db: Session, custom_map: CustomMap) -> CustomMap:
    if not custom_map.is_default:
        raise HTTPException(status_code=400, detail="Only the default map can be reset")
    payload = load_default_payload()

    from ..schemas.maps import EdgeIn, NodeIn

    nodes = [NodeIn(**item) for item in payload["nodes"]]
    edges = [EdgeIn(**item) for item in payload["edges"]]
    return replace_graph(db, custom_map, nodes, edges)
