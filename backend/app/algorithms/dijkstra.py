"""Dijkstra's shortest-path algorithm."""
from __future__ import annotations

import heapq
import time

from .base import (
    ALGORITHM_INFO,
    SearchOutcome,
    SearchRecorder,
    reconstruct_path,
    validate_endpoints,
)
from .graph import Graph, RouteType

META = ALGORITHM_INFO["dijkstra"]


def dijkstra(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "dijkstra", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome = SearchOutcome(
            algorithm="dijkstra",
            start=start,
            goal=goal,
            route_type=route_type,
            path=[start],
            explored=[start],
            discovered={start},
            g_cost={start: 0.0},
            message="Start and destination are identical; no travel is required.",
            notes=recorder.notes,
            is_optimal=True,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    counter = 0
    frontier: list[tuple[float, int, str]] = [(0.0, counter, start)]
    distances: dict[str, float] = {start: 0.0}
    parents: dict[str, tuple[str, str, bool]] = {}
    discovered: set[str] = {start}
    explored: list[str] = []
    settled: set[str] = set()

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        frontier=[(0.0, start)],
        visited=set(),
        note=(
            f"Dijkstra initialises distance[{graph.nodes[start].name}] = 0 and sets every other "
            "distance to infinity."
        ),
    )

    found = False
    while frontier:
        current_distance, _, node = heapq.heappop(frontier)
        if node in settled:
            continue
        if current_distance > distances.get(node, float("inf")) + 1e-12:
            continue
        settled.add(node)
        explored.append(node)
        live = [(distance, key) for distance, _, key in frontier if key not in settled]
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=current_distance,
            h=graph.heuristic(node, goal, route_type),
            frontier=live,
            visited=set(settled),
            note=(
                f"Settled {graph.nodes[node].name} with distance {current_distance:.3f}; "
                "its shortest distance is now final."
            ),
        )
        if node == goal:
            found = True
            break

        for step in graph.directed_steps(node):
            neighbor = step.neighbor
            if neighbor in settled:
                continue
            edge_cost = graph.cost(step.edge, route_type, emergency=emergency)
            candidate = current_distance + edge_cost
            if candidate < distances.get(neighbor, float("inf")) - 1e-12:
                distances[neighbor] = candidate
                parents[neighbor] = (node, step.edge.key, step.forward)
                discovered.add(neighbor)
                counter += 1
                heapq.heappush(frontier, (candidate, counter, neighbor))
                live = [(distance, key) for distance, _, key in frontier if key not in settled]
                recorder.add(
                    "relax",
                    graph=graph,
                    current=node,
                    neighbor=neighbor,
                    edge=step.edge,
                    g=candidate,
                    h=graph.heuristic(neighbor, goal, route_type),
                    frontier=live,
                    visited=set(settled),
                    note=(
                        f"Relaxed edge {step.edge.name or step.edge.key}: distance to "
                        f"{graph.nodes[neighbor].name} improved to {candidate:.3f}."
                    ),
                )

    if not found or (goal not in parents and goal != start):
        recorder.note(
            f"No route to {graph.nodes[goal].name} was found. The destination is unreachable "
            "with the currently open roads."
        )
        outcome = SearchOutcome(
            algorithm="dijkstra",
            start=start,
            goal=goal,
            route_type=route_type,
            status="no_path",
            message="No path exists between the selected locations.",
            explored=explored,
            discovered=discovered,
            g_cost=distances,
            events=recorder.events,
            notes=recorder.notes,
            is_optimal=True,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    path = reconstruct_path(parents, start, goal)
    recorder.note(
        f"Destination {graph.nodes[goal].name} settled at distance "
        f"{distances[goal]:.3f}; the predecessor chain yields the optimal path."
    )
    outcome = SearchOutcome(
        algorithm="dijkstra",
        start=start,
        goal=goal,
        route_type=route_type,
        path=path,
        explored=explored,
        discovered=discovered,
        parents=parents,
        g_cost=distances,
        events=recorder.events,
        notes=recorder.notes,
        is_optimal=True,
        extra_note=META["optimality_note"],
        emergency=emergency,
        message=f"Optimal route found with total cost {distances[goal]:.3f}.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
