"""Algorithm registry and comparison helper."""
from __future__ import annotations

from typing import Callable

from .astar import astar
from .base import ALGORITHM_INFO, SearchOutcome, build_result
from .bfs import bfs
from .dijkstra import dijkstra
from .dfs import dfs
from .graph import Graph, GraphValidationError, RouteType
from .greedy import greedy
from .ucs import ucs

SearchFunction = Callable[..., SearchOutcome]

ALGORITHMS: dict[str, SearchFunction] = {
    "bfs": bfs,
    "dfs": dfs,
    "ucs": ucs,
    "dijkstra": dijkstra,
    "greedy": greedy,
    "astar": astar,
}


def get_algorithm(name: str) -> SearchFunction:
    try:
        return ALGORITHMS[name.lower()]
    except KeyError as exc:  # pragma: no cover - validated by schema
        raise ValueError(f"Unknown algorithm: {name}") from exc


def run_search(
    algorithm: str,
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> dict:
    """Execute one algorithm and return the public result payload."""
    try:
        outcome = get_algorithm(algorithm)(
            graph,
            start,
            goal,
            route_type=route_type,
            emergency=emergency,
            event_limit=event_limit,
        )
    except GraphValidationError as exc:
        from .base import error_outcome

        outcome = error_outcome(algorithm, start, goal, route_type, f"Invalid graph: {exc}")
    return build_result(graph, outcome)


def compare_algorithms(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 0,
) -> dict:
    rows: list[dict] = []
    for name in ALGORITHMS:
        payload = run_search(
            name, graph, start, goal, route_type=route_type, emergency=emergency, event_limit=event_limit
        )
        rows.append(
            {
                "algorithm": name,
                "label": payload["algorithm_label"],
                "status": payload["status"],
                "path": payload["path"],
                "path_labels": payload["path_labels"],
                "total_distance_km": payload["total_distance_km"],
                "total_time_min": payload["total_time_min"],
                "total_cost": payload["total_cost"],
                "hops": payload["hops"],
                "explored_count": payload["explored_count"],
                "discovered_count": payload["discovered_count"],
                "execution_ms": payload["execution_ms"],
                "is_optimal": payload["is_optimal"],
                "optimality_note": payload["optimality_note"],
                "message": payload["message"],
            }
        )

    successful = [row for row in rows if row["status"] == "success"]
    best_cost = min((row["total_cost"] for row in successful), default=None)
    optimal = [
        row["algorithm"]
        for row in successful
        if best_cost is not None and abs(row["total_cost"] - best_cost) <= 1e-6
    ]
    notes = [
        "All algorithms ran on the same graph, start, destination and route type.",
        "Explored count is the number of nodes expanded; discovered count is the number of distinct "
        "nodes added to the frontier.",
        "Execution time is measured in Python with time.perf_counter and includes event recording.",
        "BFS and DFS optimise traversal structure rather than weighted cost.",
        "UCS and Dijkstra are cost-equivalent here; both expand the cheapest frontier entry first.",
        "A* uses an admissible straight-line heuristic and should expand no more nodes than Dijkstra "
        "when the heuristic is consistent.",
        "matched_best_cost lists every algorithm that happened to reach the best cost on this graph; "
        "optimal_algorithms only lists algorithms with a proven optimality guarantee that also reached it.",
    ]
    return {
        "start": start,
        "goal": goal,
        "route_type": route_type,
        "route_type_label": {
            "shortest_distance": "Shortest Distance",
            "fastest_time": "Fastest Estimated Time",
            "traffic_aware": "Traffic-Aware",
        }[route_type],
        "rows": rows,
        "best_cost": round(best_cost, 4) if best_cost is not None else None,
        "optimal_algorithms": [
            row["algorithm"]
            for row in successful
            if row["is_optimal"] and best_cost is not None and abs(row["total_cost"] - best_cost) <= 1e-6
        ],
        "matched_best_cost": optimal,
        "notes": notes,
    }


__all__ = [
    "ALGORITHMS",
    "ALGORITHM_INFO",
    "SearchFunction",
    "compare_algorithms",
    "get_algorithm",
    "run_search",
]
