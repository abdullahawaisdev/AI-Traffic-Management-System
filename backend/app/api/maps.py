"""Map, node and road management endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.deps import get_current_user, require_admin, require_operator
from ..models import CustomMap, Incident, MapEdge, MapNode, User
from ..schemas.maps import (
    EdgeIn,
    GraphPayload,
    MapCreate,
    MapDetail,
    MapExport,
    MapImport,
    MapSummary,
    MapUpdate,
    MapValidationOut,
    NodeIn,
)
from ..services import maps as map_service
from ..services.logging_service import log_info
from ..services.serializers import incident_payload

router = APIRouter(prefix="/api/maps", tags=["Maps"])


def _detail(db: Session, map_id: int) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    return map_service.serialize_map(custom_map)


def _refresh(db: Session, map_id: int) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    return map_service.serialize_map(custom_map)


def _require_editable(custom_map: CustomMap) -> None:
    if custom_map.is_default:
        # The default map may be edited but it can be reset by an administrator.
        return


def _next_edge_key(custom_map: CustomMap) -> str:
    existing = {edge.key for edge in custom_map.edges}
    index = 1
    while f"RD-{index:03d}" in existing:
        index += 1
    return f"RD-{index:03d}"


@router.get("", response_model=list[MapSummary])
def list_maps(
    _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict]:
    maps = db.execute(select(CustomMap).order_by(CustomMap.is_default.desc(), CustomMap.name)).scalars().all()
    return [map_service.map_summary(custom_map) for custom_map in maps]


@router.post("", response_model=MapDetail, status_code=201)
def create_map(
    payload: MapCreate,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    clash = db.execute(select(CustomMap).where(CustomMap.name == payload.name)).scalars().first()
    if clash:
        raise HTTPException(status_code=409, detail="A map with that name already exists")
    custom_map = CustomMap(
        name=payload.name,
        description=payload.description,
        is_default=False,
        created_by=user.id,
        canvas_width=payload.canvas_width,
        canvas_height=payload.canvas_height,
    )
    db.add(custom_map)
    db.commit()
    log_info("Map created", map=payload.name, actor=user.username)
    return _detail(db, custom_map.id)


@router.get("/{map_id}", response_model=MapDetail)
def get_map(
    map_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    return _detail(db, map_id)


@router.put("/{map_id}", response_model=MapDetail)
def update_map(
    map_id: int,
    payload: MapUpdate,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    if payload.name and payload.name != custom_map.name:
        clash = db.execute(
            select(CustomMap).where(CustomMap.name == payload.name, CustomMap.id != map_id)
        ).scalars().first()
        if clash:
            raise HTTPException(status_code=409, detail="A map with that name already exists")
        custom_map.name = payload.name
    if payload.description is not None:
        custom_map.description = payload.description
    if payload.canvas_width is not None:
        custom_map.canvas_width = payload.canvas_width
    if payload.canvas_height is not None:
        custom_map.canvas_height = payload.canvas_height
    db.commit()
    return _detail(db, map_id)


@router.delete("/{map_id}", response_model=dict)
def delete_map(
    map_id: int, user: User = Depends(require_admin), db: Session = Depends(get_db)
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    if custom_map.is_default:
        raise HTTPException(
            status_code=400,
            detail="The default demonstration map cannot be deleted. Create another map instead.",
        )
    name = custom_map.name
    db.delete(custom_map)
    db.commit()
    log_info("Map deleted", map=name, actor=user.username)
    return {"detail": f"Map '{name}' deleted"}


@router.post("/{map_id}/duplicate", response_model=MapDetail, status_code=201)
def duplicate_map(
    map_id: int,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    source = map_service.get_map_by_id(db, map_id)
    payload = map_service.export_payload(source)
    base_name = f"{source.name} (copy)"
    name = base_name
    index = 2
    while db.execute(select(CustomMap).where(CustomMap.name == name)).scalars().first():
        name = f"{base_name} {index}"
        index += 1
    custom_map = CustomMap(
        name=name,
        description=source.description,
        is_default=False,
        created_by=user.id,
        canvas_width=source.canvas_width,
        canvas_height=source.canvas_height,
    )
    db.add(custom_map)
    db.flush()
    nodes = [NodeIn(**item) for item in payload["nodes"]]
    edges = [EdgeIn(**item) for item in payload["edges"]]
    map_service.replace_graph(db, custom_map, nodes, edges)
    log_info("Map duplicated", source=source.name, target=name, actor=user.username)
    return _detail(db, custom_map.id)


# ------------------------------------------------------------------ nodes
@router.post("/{map_id}/nodes", response_model=dict, status_code=201)
def add_node(
    map_id: int,
    payload: NodeIn,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    if any(node.key == payload.key for node in custom_map.nodes):
        raise HTTPException(status_code=409, detail="That node key already exists on this map")
    node = MapNode(
        map_id=map_id,
        key=payload.key,
        name=payload.name,
        x=payload.x,
        y=payload.y,
        lat=payload.lat,
        lon=payload.lon,
        node_type=payload.node_type,
    )
    db.add(node)
    db.commit()
    log_info("Node added", map=custom_map.name, node=payload.key, actor=user.username)
    return _refresh(db, map_id)


@router.put("/{map_id}/nodes/{node_id}", response_model=dict)
def update_node(
    map_id: int,
    node_id: int,
    payload: NodeIn,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    node = db.get(MapNode, node_id)
    if node is None or node.map_id != map_id:
        raise HTTPException(status_code=404, detail="Node not found on this map")
    if payload.key != node.key and any(item.key == payload.key for item in custom_map.nodes):
        raise HTTPException(status_code=409, detail="That node key already exists on this map")
    node.key = payload.key
    node.name = payload.name
    node.x = payload.x
    node.y = payload.y
    node.lat = payload.lat
    node.lon = payload.lon
    node.node_type = payload.node_type
    db.commit()
    return _refresh(db, map_id)


@router.delete("/{map_id}/nodes/{node_id}", response_model=dict)
def delete_node(
    map_id: int,
    node_id: int,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    node = db.get(MapNode, node_id)
    if node is None or node.map_id != map_id:
        raise HTTPException(status_code=404, detail="Node not found on this map")
    if len(custom_map.nodes) <= 1:
        raise HTTPException(status_code=400, detail="A map must keep at least one location")
    node_key = node.key
    db.query(MapEdge).filter(
        MapEdge.map_id == map_id,
        (MapEdge.source_node_id == node_id) | (MapEdge.target_node_id == node_id),
    ).delete(synchronize_session=False)
    db.delete(node)
    db.commit()
    log_info("Node deleted", map=custom_map.name, node=node_key, actor=user.username)
    return _refresh(db, map_id)


# ------------------------------------------------------------------ roads
def _node_by_key(custom_map: CustomMap, key: str) -> MapNode:
    node = next((item for item in custom_map.nodes if item.key == key), None)
    if node is None:
        raise HTTPException(status_code=422, detail=f"Unknown location: {key}")
    return node


@router.post("/{map_id}/roads", response_model=dict, status_code=201)
def add_road(
    map_id: int,
    payload: EdgeIn,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    source = _node_by_key(custom_map, payload.source_key)
    target = _node_by_key(custom_map, payload.target_key)
    edge = MapEdge(
        map_id=map_id,
        key=payload.key or _next_edge_key(custom_map),
        name=payload.name,
        source_node_id=source.id,
        target_node_id=target.id,
        distance_km=payload.distance_km,
        speed_limit_kmh=payload.speed_limit_kmh,
        road_type=payload.road_type,
        traffic_condition=payload.traffic_condition,
        congestion_level=payload.congestion_level,
        status=payload.status,
        is_bidirectional=payload.is_bidirectional,
        lanes=payload.lanes,
    )
    db.add(edge)
    db.commit()
    log_info("Road added", map=custom_map.name, road=edge.key, actor=user.username)
    return _refresh(db, map_id)


@router.put("/{map_id}/roads/{road_id}", response_model=dict)
def update_road(
    map_id: int,
    road_id: int,
    payload: EdgeIn,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    edge = db.get(MapEdge, road_id)
    if edge is None or edge.map_id != map_id:
        raise HTTPException(status_code=404, detail="Road not found on this map")
    if payload.key and payload.key != edge.key:
        if any(item.key == payload.key for item in custom_map.edges):
            raise HTTPException(status_code=409, detail="That road key already exists on this map")
        edge.key = payload.key
    source = _node_by_key(custom_map, payload.source_key)
    target = _node_by_key(custom_map, payload.target_key)
    edge.source_node_id = source.id
    edge.target_node_id = target.id
    edge.name = payload.name
    edge.distance_km = payload.distance_km
    edge.speed_limit_kmh = payload.speed_limit_kmh
    edge.road_type = payload.road_type
    edge.traffic_condition = payload.traffic_condition
    edge.congestion_level = payload.congestion_level
    edge.status = payload.status
    edge.is_bidirectional = payload.is_bidirectional
    edge.lanes = payload.lanes
    db.commit()
    log_info("Road updated", map=custom_map.name, road=edge.key, actor=user.username)
    return _refresh(db, map_id)


@router.delete("/{map_id}/roads/{road_id}", response_model=dict)
def delete_road(
    map_id: int,
    road_id: int,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    edge = db.get(MapEdge, road_id)
    if edge is None or edge.map_id != map_id:
        raise HTTPException(status_code=404, detail="Road not found on this map")
    key = edge.key
    db.delete(edge)
    db.commit()
    log_info("Road deleted", map=custom_map.name, road=key, actor=user.username)
    return _refresh(db, map_id)


# --------------------------------------------------------------- whole graph
@router.put("/{map_id}/graph", response_model=MapDetail)
def save_graph(
    map_id: int,
    payload: GraphPayload,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    validation = map_service.validate_payload(
        [node.model_dump() for node in payload.nodes],
        [edge.model_dump() for edge in payload.edges],
    )
    if not validation["valid"]:
        raise HTTPException(status_code=422, detail="; ".join(validation["errors"]))
    map_service.replace_graph(db, custom_map, payload.nodes, payload.edges)
    log_info(
        "Map saved", map=custom_map.name, nodes=len(payload.nodes), roads=len(payload.edges), actor=user.username
    )
    return _detail(db, map_id)


@router.post("/validate", response_model=MapValidationOut)
def validate_map(payload: GraphPayload, _: User = Depends(require_operator)) -> dict:
    return map_service.validate_payload(
        [node.model_dump() for node in payload.nodes],
        [edge.model_dump() for edge in payload.edges],
    )


@router.get("/{map_id}/export", response_model=MapExport)
def export_map(
    map_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    return map_service.export_payload(custom_map)


@router.post("/import", response_model=MapDetail, status_code=201)
def import_map(
    payload: MapImport,
    user: User = Depends(require_operator),
    db: Session = Depends(get_db),
) -> dict:
    validation = map_service.validate_payload(
        [node.model_dump() for node in payload.nodes],
        [edge.model_dump() for edge in payload.edges],
    )
    if not validation["valid"]:
        raise HTTPException(status_code=422, detail="; ".join(validation["errors"]))
    name = payload.name
    index = 2
    while db.execute(select(CustomMap).where(CustomMap.name == name)).scalars().first():
        name = f"{payload.name} ({index})"
        index += 1
    custom_map = CustomMap(
        name=name,
        description=payload.description,
        is_default=False,
        created_by=user.id,
        canvas_width=payload.canvas_width,
        canvas_height=payload.canvas_height,
    )
    db.add(custom_map)
    db.flush()
    map_service.replace_graph(db, custom_map, payload.nodes, payload.edges)
    log_info("Map imported", map=name, actor=user.username)
    return _detail(db, custom_map.id)


@router.post("/{map_id}/reset", response_model=MapDetail)
def reset_map(
    map_id: int,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    custom_map = map_service.get_map_by_id(db, map_id)
    map_service.reset_default_map(db, custom_map)
    log_info("Default map reset", map=custom_map.name, actor=user.username)
    return _detail(db, map_id)


@router.get("/{map_id}/incidents")
def map_incidents(
    map_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    map_service.get_map_by_id(db, map_id)
    incidents = db.execute(
        select(Incident).where(
            Incident.map_id == map_id, Incident.status.in_(("open", "in_progress"))
        )
    ).scalars().all()
    blockers = [incident.edge_key for incident in incidents if incident.blocks_road and incident.edge_key]
    return {
        "incidents": [incident_payload(incident) for incident in incidents],
        "blocked_edges": blockers,
    }
