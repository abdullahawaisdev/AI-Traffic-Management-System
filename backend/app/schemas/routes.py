"""Route finding schemas."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AlgorithmName = Literal["bfs", "dfs", "ucs", "dijkstra", "greedy", "astar"]
RouteTypeName = Literal["shortest_distance", "fastest_time", "traffic_aware"]


class RouteRequest(BaseModel):
    map_id: int | None = None
    start: str = Field(min_length=1, max_length=40)
    destination: str = Field(min_length=1, max_length=40)
    algorithm: AlgorithmName = "dijkstra"
    route_type: RouteTypeName = "shortest_distance"
    emergency: bool = False
    event_limit: int = Field(default=3000, ge=1, le=20000)


class CompareRequest(BaseModel):
    map_id: int | None = None
    start: str = Field(min_length=1, max_length=40)
    destination: str = Field(min_length=1, max_length=40)
    route_type: RouteTypeName = "shortest_distance"
    event_limit: int = Field(default=0, ge=0, le=20000)


class RouteLeg(BaseModel):
    from_key: str
    from_name: str
    to_key: str
    to_name: str
    edge_key: str
    road_name: str | None = None
    distance_km: float
    speed_limit_kmh: float
    time_min: float
    road_type: str
    congestion_level: str
    status: str
    cost: float


class PathPoint(BaseModel):
    key: str
    name: str
    x: float
    y: float


class AlternativeRoute(BaseModel):
    path: list[str] = Field(default_factory=list)
    path_labels: list[str] = Field(default_factory=list)
    total_distance_km: float = 0.0
    total_time_min: float = 0.0
    total_cost: float = 0.0
    hops: int = 0
    is_optimal: bool = False


class RouteResult(BaseModel):
    algorithm: str
    algorithm_label: str
    route_type: str
    route_type_label: str
    start: str
    start_name: str
    goal: str
    goal_name: str
    status: str
    message: str = ""
    path: list[str] = Field(default_factory=list)
    path_labels: list[str] = Field(default_factory=list)
    path_points: list[PathPoint] = Field(default_factory=list)
    legs: list[RouteLeg] = Field(default_factory=list)
    total_distance_km: float = 0.0
    total_time_min: float = 0.0
    total_cost: float = 0.0
    explored: list[str] = Field(default_factory=list)
    explored_count: int = 0
    discovered_count: int = 0
    hops: int = 0
    execution_ms: float = 0.0
    is_optimal: bool = False
    optimality_note: str = ""
    heuristic_note: str = ""
    events: list[dict[str, Any]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    blocked_edges: list[str] = Field(default_factory=list)
    cost_formula: str = ""
    alternatives: list[AlternativeRoute] = Field(default_factory=list)


class ComparisonRow(BaseModel):
    algorithm: str
    label: str
    status: str
    path: list[str]
    path_labels: list[str]
    total_distance_km: float
    total_time_min: float
    total_cost: float
    hops: int
    explored_count: int
    discovered_count: int
    execution_ms: float
    is_optimal: bool
    optimality_note: str
    message: str = ""


class ComparisonResult(BaseModel):
    start: str
    goal: str
    route_type: str
    route_type_label: str
    rows: list[ComparisonRow]
    best_cost: float | None = None
    optimal_algorithms: list[str] = Field(default_factory=list)
    matched_best_cost: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RouteHistoryItem(BaseModel):
    id: int
    algorithm: str
    route_type: str
    start_node_key: str
    end_node_key: str
    total_distance_km: float
    total_cost: float
    explored_nodes: int
    discovered_nodes: int
    execution_ms: float
    is_optimal: bool
    status: str
    created_at: str
    path_labels: list[str] = Field(default_factory=list)
