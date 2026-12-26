"""Weighted directed graph model, cost functions and admissible heuristics.

This module is deliberately independent of FastAPI and SQLAlchemy so that the
search algorithms can be unit-tested in isolation.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Literal

RouteType = Literal["shortest_distance", "fastest_time", "traffic_aware"]

CONGESTION_MULTIPLIERS: dict[str, float] = {
    "low": 1.0,
    "moderate": 1.25,
    "high": 1.7,
    "critical": 2.5,
}

TRAFFIC_CONDITION_MULTIPLIERS: dict[str, float] = {
    "free": 1.0,
    "light": 1.1,
    "moderate": 1.3,
    "heavy": 1.7,
    "jammed": 2.2,
}

INCIDENT_PENALTY_MINUTES: dict[str, float] = {
    "low": 1.0,
    "medium": 3.0,
    "high": 6.0,
    "critical": 12.0,
}

GRID_KM_PER_UNIT = 0.01  # fallback for maps drawn on a canvas without lat/lon
EMERGENCY_FACTOR = 0.55

BLOCKING_STATUSES = {"blocked", "road_closure", "closed"}


class GraphValidationError(ValueError):
    """Raised when a graph contains structurally invalid data."""


@dataclass(frozen=True, slots=True)
class GraphNode:
    key: str
    name: str
    x: float = 0.0
    y: float = 0.0
    lat: float | None = None
    lon: float | None = None
    node_type: str = "junction"


@dataclass(frozen=True, slots=True)
class GraphEdge:
    key: str
    source: str
    target: str
    name: str = ""
    distance_km: float = 1.0
    speed_limit_kmh: float = 50.0
    road_type: str = "arterial"
    traffic_condition: str = "free"
    congestion_level: str = "low"
    status: str = "open"
    bidirectional: bool = True
    lanes: int = 2


@dataclass(frozen=True, slots=True)
class Step:
    """One directed traversal in an adjacency list."""

    edge: GraphEdge
    neighbor: str
    forward: bool


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(min(1.0, math.sqrt(a)))


class Graph:
    """Immutable weighted graph with per-route-type cost functions."""

    def __init__(
        self,
        nodes: Iterable[GraphNode],
        edges: Iterable[GraphEdge],
        *,
        blocked_edge_keys: set[str] | None = None,
        incident_penalties: dict[str, float] | None = None,
    ) -> None:
        self.nodes: dict[str, GraphNode] = {}
        for node in nodes:
            if node.key in self.nodes:
                raise GraphValidationError(f"Duplicate node key: {node.key}")
            self.nodes[node.key] = node

        self.edges: dict[str, GraphEdge] = {}
        for edge in edges:
            if edge.key in self.edges:
                raise GraphValidationError(f"Duplicate road key: {edge.key}")
            if edge.source == edge.target:
                raise GraphValidationError(f"Road {edge.key} is a self-loop")
            if edge.source not in self.nodes:
                raise GraphValidationError(f"Road {edge.key} references unknown source {edge.source}")
            if edge.target not in self.nodes:
                raise GraphValidationError(f"Road {edge.key} references unknown target {edge.target}")
            if edge.distance_km <= 0:
                raise GraphValidationError(f"Road {edge.key} has a non-positive distance")
            if edge.speed_limit_kmh <= 0:
                raise GraphValidationError(f"Road {edge.key} has a non-positive speed limit")
            self.edges[edge.key] = edge

        self.blocked_edge_keys = set(blocked_edge_keys or set())
        self.incident_penalties = incident_penalties or {}

        self.adjacency: dict[str, list[Step]] = {key: [] for key in self.nodes}
        for edge in self.edges.values():
            blocked = edge.status in BLOCKING_STATUSES or edge.key in self.blocked_edge_keys
            if blocked:
                self.blocked_edge_keys.add(edge.key)
                continue
            self.adjacency[edge.source].append(Step(edge=edge, neighbor=edge.target, forward=True))
            if edge.bidirectional:
                self.adjacency[edge.target].append(
                    Step(edge=edge, neighbor=edge.source, forward=False)
                )

        self.max_speed = max((e.speed_limit_kmh for e in self.edges.values()), default=1.0)
        self._heuristic_scale = self._compute_heuristic_scale()
        multipliers = [
            self._congestion_multiplier(e) for e in self.edges.values() if e.key not in self.blocked_edge_keys
        ]
        self.min_multiplier = min(multipliers, default=1.0)

    # ------------------------------------------------------------------ costs
    @staticmethod
    def _congestion_multiplier(edge: GraphEdge) -> float:
        congestion = CONGESTION_MULTIPLIERS.get(edge.congestion_level, 1.0)
        condition = TRAFFIC_CONDITION_MULTIPLIERS.get(edge.traffic_condition, 1.0)
        return max(1.0, congestion * 0.7 + condition * 0.3)

    def free_flow_minutes(self, edge: GraphEdge) -> float:
        return edge.distance_km / edge.speed_limit_kmh * 60.0

    def estimated_minutes(self, edge: GraphEdge, route_type: RouteType = "fastest_time") -> float:
        base = self.free_flow_minutes(edge)
        if route_type == "traffic_aware":
            return base * self._congestion_multiplier(edge)
        return base

    def cost(self, edge: GraphEdge, route_type: RouteType = "shortest_distance", emergency: bool = False) -> float:
        """Return the optimisation cost of traversing ``edge``.

        * ``shortest_distance`` -> distance in km.
        * ``fastest_time``      -> free-flow travel time in minutes.
        * ``traffic_aware``     -> congestion-adjusted travel time in minutes
                                   plus an incident-severity penalty.
        """
        if route_type == "shortest_distance":
            return edge.distance_km
        base = self.free_flow_minutes(edge)
        if route_type == "fastest_time":
            return base
        multiplier = self._congestion_multiplier(edge)
        if emergency:
            multiplier = 1.0 + (multiplier - 1.0) * EMERGENCY_FACTOR
        penalty = self.incident_penalties.get(edge.key, 0.0)
        if emergency:
            penalty *= EMERGENCY_FACTOR
        return base * multiplier + penalty

    # --------------------------------------------------------------- heuristic
    def _compute_heuristic_scale(self) -> float:
        """Largest straight-line/road-distance ratio (>=1 when geometry is sane)."""
        ratio = 1.0
        for edge in self.edges.values():
            a, b = self.nodes[edge.source], self.nodes[edge.target]
            straight = self.straight_line_km(a, b)
            if straight > 0 and edge.distance_km > 0:
                ratio = max(ratio, straight / edge.distance_km)
        return max(1.0, ratio)

    @staticmethod
    def straight_line_km(a: GraphNode, b: GraphNode) -> float:
        if (
            a.lat is not None
            and a.lon is not None
            and b.lat is not None
            and b.lon is not None
        ):
            return haversine_km(a.lat, a.lon, b.lat, b.lon)
        return math.hypot(a.x - b.x, a.y - b.y) * GRID_KM_PER_UNIT

    def heuristic(self, node_key: str, goal_key: str, route_type: RouteType = "shortest_distance") -> float:
        """Admissible estimate of remaining cost from ``node_key`` to ``goal_key``."""
        if node_key == goal_key:
            return 0.0
        straight = self.straight_line_km(self.nodes[node_key], self.nodes[goal_key])
        straight /= self._heuristic_scale
        if route_type == "shortest_distance":
            return straight
        minutes = straight / self.max_speed * 60.0
        if route_type == "traffic_aware":
            return minutes * self.min_multiplier
        return minutes

    def heuristic_km(self, node_key: str, goal_key: str) -> float:
        """Human-readable straight-line distance for search notes."""
        return self.straight_line_km(self.nodes[node_key], self.nodes[goal_key])

    # ------------------------------------------------------------------ helpers
    def directed_steps(self, node_key: str) -> list[Step]:
        return self.adjacency.get(node_key, [])

    def edge_between(self, a: str, b: str) -> GraphEdge | None:
        for step in self.adjacency.get(a, []):
            if step.neighbor == b:
                return step.edge
        return None

    def is_connected(self) -> bool:
        if not self.nodes:
            return False
        start = next(iter(self.nodes))
        seen = {start}
        stack = [start]
        while stack:
            current = stack.pop()
            for step in self.adjacency[current]:
                if step.neighbor not in seen:
                    seen.add(step.neighbor)
                    stack.append(step.neighbor)
        return len(seen) == len(self.nodes)

    def summary(self) -> dict:
        return {
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "blocked_edges": sorted(self.blocked_edge_keys),
            "connected": self.is_connected(),
            "max_speed_kmh": self.max_speed,
        }
