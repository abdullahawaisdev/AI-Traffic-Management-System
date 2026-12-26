"""Greedy Best-First Search."""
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

META = ALGORITHM_INFO["greedy"]


def greedy(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "greedy", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome = SearchOutcome(
            algorithm="greedy",
            start=start,
            goal=goal,
            route_type=route_type,
            path=[start],
            explored=[start],
            discovered={start},
            g_cost={start: 0.0},
            message="Start and destination are identical; no travel is required.",
            notes=recorder.notes,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    counter = 0
    start_h = graph.heuristic(start, goal, route_type)
    frontier: list[tuple[float, int, str]] = [(start_h, counter, start)]
    g_cost: dict[str, float] = {start: 0.0}
    parents: dict[str, tuple[str, str, bool]] = {}
    discovered: set[str] = {start}
    explored: list[str] = []
    closed: set[str] = set()

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        h=start_h,
        f=start_h,
        frontier=[(start_h, start)],
        visited=set(),
        note=(
            f"Greedy Best-First orders the frontier only by h(n). Start h({graph.nodes[start].name}) "
            f"= {start_h:.3f} (straight-line estimate)."
        ),
    )

    found = False
    while frontier:
        priority, _, node = heapq.heappop(frontier)
        if node in closed:
            continue
        closed.add(node)
        explored.append(node)
        h_value = graph.heuristic(node, goal, route_type)
        live = [(value, key) for value, _, key in frontier if key not in closed]
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=g_cost[node],
            h=h_value,
            f=h_value,
            frontier=live,
            visited=set(closed),
            note=(
                f"Selected {graph.nodes[node].name} because it has the smallest heuristic "
                f"h(n)={h_value:.3f}. Accumulated cost g(n)={g_cost[node]:.3f} is ignored."
            ),
        )
        if node == goal:
            found = True
            break

        for step in graph.directed_steps(node):
            neighbor = step.neighbor
            if neighbor in closed or neighbor in discovered:
                continue
            discovered.add(neighbor)
            parents[neighbor] = (node, step.edge.key, step.forward)
            g_cost[neighbor] = g_cost[node] + graph.cost(step.edge, route_type, emergency=emergency)
            h_neighbor = graph.heuristic(neighbor, goal, route_type)
            counter += 1
            heapq.heappush(frontier, (h_neighbor, counter, neighbor))
            live = [(value, key) for value, _, key in frontier if key not in closed]
            recorder.add(
                "discover",
                graph=graph,
                current=node,
                neighbor=neighbor,
                edge=step.edge,
                g=g_cost[neighbor],
                h=h_neighbor,
                f=h_neighbor,
                frontier=live,
                visited=set(closed),
                note=(
                    f"Added {graph.nodes[neighbor].name} with h(n)={h_neighbor:.3f}; "
                    "the algorithm will jump toward the destination even if a cheaper detour exists."
                ),
            )

    if not found or (goal not in parents and goal != start):
        recorder.note(
            "Greedy search exhausted its frontier. The heuristic can also lead the search into "
            "dead ends before all accessible nodes are considered."
        )
        outcome = SearchOutcome(
            algorithm="greedy",
            start=start,
            goal=goal,
            route_type=route_type,
            status="no_path",
            message="No path exists between the selected locations.",
            explored=explored,
            discovered=discovered,
            g_cost=g_cost,
            events=recorder.events,
            notes=recorder.notes,
            is_optimal=False,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    path = reconstruct_path(parents, start, goal)
    recorder.note(
        f"Destination {graph.nodes[goal].name} reached quickly. The resulting path is feasible "
        "but may not be the cheapest route."
    )
    outcome = SearchOutcome(
        algorithm="greedy",
        start=start,
        goal=goal,
        route_type=route_type,
        path=path,
        explored=explored,
        discovered=discovered,
        parents=parents,
        g_cost=g_cost,
        events=recorder.events,
        notes=recorder.notes,
        is_optimal=False,
        extra_note=META["optimality_note"],
        emergency=emergency,
        message="Route found. Greedy search does not guarantee an optimal path.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
