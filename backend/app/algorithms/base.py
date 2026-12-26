"""Shared search machinery: event recording, validation and result building."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .graph import Graph, GraphEdge, GraphValidationError, RouteType

ROUTE_TYPE_LABELS = {
    "shortest_distance": "Shortest Distance",
    "fastest_time": "Fastest Estimated Time",
    "traffic_aware": "Traffic-Aware",
}

COST_FORMULAS = {
    "shortest_distance": "cost = road distance (km)",
    "fastest_time": "cost = distance / speed limit x 60 (free-flow minutes)",
    "traffic_aware": (
        "cost = (distance / speed) x 60 x congestion_multiplier + incident_penalty; "
        "congestion multipliers: low 1.0, moderate 1.25, high 1.7, critical 2.5"
    ),
}

ALGORITHM_INFO: dict[str, dict[str, Any]] = {
    "bfs": {
        "label": "Breadth-First Search (BFS)",
        "optimal": False,
        "optimality_note": "Optimal by number of edges on an unweighted graph, not by weighted cost.",
        "complexity": "O(V + E) time, O(V) space",
        "description": "Explores level by level using a FIFO queue.",
    },
    "dfs": {
        "label": "Depth-First Search (DFS)",
        "optimal": False,
        "optimality_note": "No optimality guarantee; follows one branch to the end before backtracking.",
        "complexity": "O(V + E) time, O(V) space",
        "description": "Explores deeply using a LIFO stack and backtracks on dead ends.",
    },
    "ucs": {
        "label": "Uniform Cost Search (UCS)",
        "optimal": True,
        "optimality_note": "Optimal for non-negative edge costs; expands the lowest accumulated cost first.",
        "complexity": "O(E log V) with a priority queue",
        "description": "Priority queue ordered purely by path cost g(n).",
    },
    "dijkstra": {
        "label": "Dijkstra's Algorithm",
        "optimal": True,
        "optimality_note": "Optimal for non-negative weights; relaxes every edge from the closest unsettled node.",
        "complexity": "O((V + E) log V)",
        "description": "Greedy shortest-path algorithm with distance relaxation and predecessor tracking.",
    },
    "greedy": {
        "label": "Greedy Best-First Search",
        "optimal": False,
        "optimality_note": "Fast but not optimal; ignores accumulated cost g(n) and may be misled by the heuristic.",
        "complexity": "O(E log V) worst case",
        "description": "Priority queue ordered only by the heuristic h(n).",
    },
    "astar": {
        "label": "A* Search",
        "optimal": True,
        "optimality_note": (
            "Optimal when h(n) is admissible (never overestimates) and consistent; "
            "this implementation uses a straight-line distance heuristic."
        ),
        "complexity": "O(E log V) worst case; usually expands fewer nodes than Dijkstra",
        "description": "Combines actual cost g(n) with heuristic h(n): f(n) = g(n) + h(n).",
    },
}


@dataclass
class SearchOutcome:
    algorithm: str
    start: str
    goal: str
    route_type: RouteType
    status: str = "success"
    message: str = ""
    path: list[str] = field(default_factory=list)
    parents: dict[str, tuple[str, str, bool]] = field(default_factory=dict)
    explored: list[str] = field(default_factory=list)
    discovered: set[str] = field(default_factory=set)
    g_cost: dict[str, float] = field(default_factory=dict)
    execution_ms: float = 0.0
    events: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    is_optimal: bool = False
    extra_note: str = ""
    emergency: bool = False


class SearchRecorder:
    """Collects real, ordered search events for the frontend animation."""

    def __init__(self, limit: int = 3000) -> None:
        self.events: list[dict] = []
        self.notes: list[str] = []
        self.limit = limit
        self.seq = 0
        self._dropped = 0

    def add(
        self,
        step: str,
        *,
        graph: Graph,
        current: str | None = None,
        neighbor: str | None = None,
        edge: GraphEdge | None = None,
        g: float | None = None,
        h: float | None = None,
        f: float | None = None,
        frontier: list[tuple[float, str]] | None = None,
        visited: set[str] | list[str] | None = None,
        note: str = "",
    ) -> None:
        if len(self.events) >= self.limit:
            self._dropped += 1
            return
        self.seq += 1
        frontier_payload = []
        if frontier:
            ordered = sorted(frontier, key=lambda item: item[0])[:30]
            for cost_value, key in ordered:
                node = graph.nodes.get(key)
                frontier_payload.append(
                    {
                        "key": key,
                        "name": node.name if node else key,
                        "cost": round(cost_value, 4),
                    }
                )
        visited_list = list(visited) if visited else []
        event = {
            "seq": self.seq,
            "step": step,
            "current": current,
            "current_name": graph.nodes[current].name if current and current in graph.nodes else current,
            "neighbor": neighbor,
            "neighbor_name": (
                graph.nodes[neighbor].name if neighbor and neighbor in graph.nodes else neighbor
            ),
            "edge": edge.key if edge else None,
            "edge_name": (edge.name or edge.key) if edge else None,
            "g": round(g, 4) if g is not None else None,
            "h": round(h, 4) if h is not None else None,
            "f": round(f, 4) if f is not None else None,
            "frontier": frontier_payload,
            "visited": visited_list[-60:],
            "note": note,
        }
        self.events.append(event)
        if note:
            self.notes.append(note)

    def note(self, text: str) -> None:
        if text:
            self.notes.append(text)
            if len(self.notes) > 2000:
                self.notes = self.notes[-2000:]

    def final_note(self) -> None:
        if self._dropped:
            self.notes.append(
                f"{self._dropped} additional events were omitted because the event limit was reached."
            )


def error_outcome(
    algorithm: str,
    start: str,
    goal: str,
    route_type: str,
    message: str,
) -> SearchOutcome:
    return SearchOutcome(
        algorithm=algorithm,
        start=start,
        goal=goal,
        route_type=route_type,  # type: ignore[arg-type]
        status="error",
        message=message,
        is_optimal=False,
    )


def validate_endpoints(
    graph: Graph, algorithm: str, start: str, goal: str, route_type: str
) -> SearchOutcome | None:
    if start not in graph.nodes:
        return error_outcome(algorithm, start, goal, route_type, f"Unknown starting location: {start}")
    if goal not in graph.nodes:
        return error_outcome(algorithm, start, goal, route_type, f"Unknown destination: {goal}")
    if not graph.nodes:
        return error_outcome(algorithm, start, goal, route_type, "The map contains no nodes")
    return None


def timed(func, *args, **kwargs):  # noqa: ANN001, ANN201
    started = time.perf_counter()
    result = func(*args, **kwargs)
    return result, (time.perf_counter() - started) * 1000.0


def reconstruct_path(parents: dict[str, tuple[str, str, bool]], start: str, goal: str) -> list[str]:
    path = [goal]
    cursor = goal
    guard = 0
    while cursor != start:
        if cursor not in parents or guard > 100000:
            return []
        cursor = parents[cursor][0]
        path.append(cursor)
        guard += 1
    path.reverse()
    return path


def build_result(graph: Graph, outcome: SearchOutcome) -> dict[str, Any]:
    """Convert a raw search outcome into the public RouteResult payload."""
    info = ALGORITHM_INFO[outcome.algorithm]
    start_node = graph.nodes.get(outcome.start)
    goal_node = graph.nodes.get(outcome.goal)

    legs: list[dict[str, Any]] = []
    total_distance = 0.0
    total_time = 0.0
    total_cost = 0.0
    for index in range(len(outcome.path) - 1):
        a = outcome.path[index]
        b = outcome.path[index + 1]
        parent = outcome.parents.get(b)
        if parent is None:
            continue
        _, edge_key, _forward = parent
        edge = graph.edges.get(edge_key)
        if edge is None:
            continue
        legacy = graph.cost(edge, outcome.route_type, emergency=outcome.emergency)
        minutes = graph.estimated_minutes(edge, outcome.route_type)
        total_distance += edge.distance_km
        total_time += minutes
        total_cost += legacy
        legs.append(
            {
                "from_key": a,
                "from_name": graph.nodes[a].name,
                "to_key": b,
                "to_name": graph.nodes[b].name,
                "edge_key": edge.key,
                "road_name": edge.name or edge.key,
                "distance_km": round(edge.distance_km, 4),
                "speed_limit_kmh": edge.speed_limit_kmh,
                "time_min": round(minutes, 4),
                "road_type": edge.road_type,
                "congestion_level": edge.congestion_level,
                "status": edge.status,
                "cost": round(legacy, 4),
            }
        )

    discovered_count = len(outcome.discovered) if outcome.discovered else len(outcome.explored)
    return {
        "algorithm": outcome.algorithm,
        "algorithm_label": info["label"],
        "route_type": outcome.route_type,
        "route_type_label": ROUTE_TYPE_LABELS.get(outcome.route_type, outcome.route_type),
        "start": outcome.start,
        "start_name": start_node.name if start_node else outcome.start,
        "goal": outcome.goal,
        "goal_name": goal_node.name if goal_node else outcome.goal,
        "status": outcome.status,
        "message": outcome.message,
        "path": outcome.path,
        "path_labels": [graph.nodes[key].name for key in outcome.path],
        "path_points": [
            {
                "key": key,
                "name": graph.nodes[key].name,
                "x": graph.nodes[key].x,
                "y": graph.nodes[key].y,
            }
            for key in outcome.path
            if key in graph.nodes
        ],
        "legs": legs,
        "total_distance_km": round(total_distance, 4),
        "total_time_min": round(total_time, 4),
        "total_cost": round(total_cost, 4),
        "explored": outcome.explored,
        "explored_count": len(outcome.explored),
        "discovered_count": discovered_count,
        "hops": max(0, len(outcome.path) - 1),
        "execution_ms": round(outcome.execution_ms, 3),
        "is_optimal": outcome.is_optimal,
        "optimality_note": info["optimality_note"],
        "heuristic_note": outcome.extra_note,
        "events": outcome.events,
        "notes": outcome.notes,
        "blocked_edges": sorted(graph.blocked_edge_keys),
        "cost_formula": COST_FORMULAS.get(outcome.route_type, ""),
    }


__all__ = [
    "ALGORITHM_INFO",
    "COST_FORMULAS",
    "ROUTE_TYPE_LABELS",
    "SearchOutcome",
    "SearchRecorder",
    "build_result",
    "error_outcome",
    "reconstruct_path",
    "validate_endpoints",
    "GraphValidationError",
]
