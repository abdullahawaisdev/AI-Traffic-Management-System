"""Route finding, algorithm comparison and route history endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..algorithms import ALGORITHM_INFO, ALGORITHMS, compare_algorithms, run_search
from ..core.database import get_db
from ..core.deps import get_current_user
from ..models import AlgorithmResult, User
from ..schemas.routes import (
    ComparisonResult,
    CompareRequest,
    RouteHistoryItem,
    RouteRequest,
    RouteResult,
)
from ..services import maps as map_service
from ..services.alternatives import compute_alternatives
from ..services.logging_service import log_info
from ..services.serializers import iso

router = APIRouter(prefix="/api/routes", tags=["Routes"])


@router.get("/algorithms")
def algorithms() -> dict:
    return {
        "algorithms": [
            {
                "key": key,
                "label": info["label"],
                "optimal": info["optimal"],
                "complexity": info["complexity"],
                "description": info["description"],
                "optimality_note": info["optimality_note"],
            }
            for key, info in ALGORITHM_INFO.items()
        ],
        "route_types": [
            {"key": "shortest_distance", "label": "Shortest Distance"},
            {"key": "fastest_time", "label": "Fastest Estimated Time"},
            {"key": "traffic_aware", "label": "Traffic-Aware"},
        ],
        "cost_formula": {
            "shortest_distance": "cost = distance (km)",
            "fastest_time": "cost = distance / speed limit x 60 (minutes)",
            "traffic_aware": (
                "cost = free-flow minutes x congestion multiplier + incident penalty "
                "(low 1.0, moderate 1.25, high 1.7, critical 2.5)"
            ),
        },
    }


@router.post("/find", response_model=RouteResult)
def find_route(
    payload: RouteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    graph, custom_map = map_service.build_graph(db, payload.map_id)
    result = run_search(
        payload.algorithm,
        graph,
        payload.start,
        payload.destination,
        route_type=payload.route_type,
        emergency=payload.emergency,
        event_limit=payload.event_limit,
    )
    if result["status"] == "success":
        result["alternatives"] = compute_alternatives(
            graph,
            payload.start,
            payload.destination,
            payload.algorithm,
            payload.route_type,
            result["path"],
            max_alternatives=4,
        )
        db.add(
            AlgorithmResult(
                map_id=custom_map.id,
                algorithm=payload.algorithm,
                route_type=payload.route_type,
                start_node_key=payload.start,
                end_node_key=payload.destination,
                path_json=result["path"],
                path_labels=result["path_labels"],
                total_distance_km=result["total_distance_km"],
                total_cost=result["total_cost"],
                explored_nodes=result["explored_count"],
                discovered_nodes=result["discovered_count"],
                execution_ms=result["execution_ms"],
                is_optimal=result["is_optimal"],
                status=result["status"],
                created_by=user.id,
            )
        )
        db.commit()
        log_info(
            "Route calculated",
            algorithm=payload.algorithm,
            start=payload.start,
            destination=payload.destination,
            distance_km=result["total_distance_km"],
            actor=user.username,
        )
    return result


@router.post("/compare", response_model=ComparisonResult)
def compare(
    payload: CompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    graph, custom_map = map_service.build_graph(db, payload.map_id)
    result = compare_algorithms(
        graph,
        payload.start,
        payload.destination,
        route_type=payload.route_type,
        event_limit=payload.event_limit,
    )
    for row in result["rows"]:
        if row["status"] != "success":
            continue
        db.add(
            AlgorithmResult(
                map_id=custom_map.id,
                algorithm=row["algorithm"],
                route_type=payload.route_type,
                start_node_key=payload.start,
                end_node_key=payload.destination,
                path_json=row["path"],
                path_labels=row["path_labels"],
                total_distance_km=row["total_distance_km"],
                total_cost=row["total_cost"],
                explored_nodes=row["explored_count"],
                discovered_nodes=row["discovered_count"],
                execution_ms=row["execution_ms"],
                is_optimal=row["is_optimal"],
                status=row["status"],
                created_by=user.id,
            )
        )
    db.commit()
    log_info(
        "Algorithm comparison completed",
        start=payload.start,
        destination=payload.destination,
        route_type=payload.route_type,
        actor=user.username,
    )
    return result


@router.get("/history", response_model=list[RouteHistoryItem])
def history(
    limit: int = Query(default=50, ge=1, le=500),
    algorithm: str | None = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(AlgorithmResult).order_by(AlgorithmResult.created_at.desc()).limit(limit)
    if algorithm:
        stmt = stmt.where(AlgorithmResult.algorithm == algorithm)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": row.id,
            "algorithm": row.algorithm,
            "route_type": row.route_type,
            "start_node_key": row.start_node_key,
            "end_node_key": row.end_node_key,
            "total_distance_km": row.total_distance_km,
            "total_cost": row.total_cost,
            "explored_nodes": row.explored_nodes,
            "discovered_nodes": row.discovered_nodes,
            "execution_ms": row.execution_ms,
            "is_optimal": row.is_optimal,
            "status": row.status,
            "created_at": iso(row.created_at) or "",
            "path_labels": row.path_labels or [],
        }
        for row in rows
    ]


@router.get("/graph/{map_id}")
def graph_overview(
    map_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Graph summary used by the Local Graph Map header."""
    graph, custom_map = map_service.build_graph(db, map_id)
    return {
        "map_id": custom_map.id,
        "map_name": custom_map.name,
        **graph.summary(),
        "algorithms": list(ALGORITHMS),
    }
