"""Uniform Cost Search (UCS)."""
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

META = ALGORITHM_INFO["ucs"]


def ucs(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "ucs", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome = SearchOutcome(
            algorithm="ucs",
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
    g_cost: dict[str, float] = {start: 0.0}
    parents: dict[str, tuple[str, str, bool]] = {}
    discovered: set[str] = {start}
    explored: list[str] = []
    explored_set: set[str] = set()

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        frontier=[(0.0, start)],
        visited=set(),
        note=f"UCS inserts the start node {graph.nodes[start].name} with cumulative cost g=0.",
    )

    found = False
    while frontier:
        current_cost, _, node = heapq.heappop(frontier)
        if node in explored_set and current_cost >= g_cost.get(node, float("inf")) - 1e-12:
            continue
        if current_cost > g_cost.get(node, float("inf")) + 1e-12:
            continue
        if node not in explored_set:
            explored_set.add(node)
            explored.append(node)
        live = [(cost, key) for cost, _, key in frontier if key not in explored_set]
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=current_cost,
            h=graph.heuristic(node, goal, route_type),
            f=current_cost,
            frontier=live,
            visited=set(explored),
            note=(
                f"Selected {graph.nodes[node].name} with the lowest accumulated cost "
                f"g(n)={current_cost:.3f}. Uniform Cost Search ignores any heuristic."
            ),
        )
        if node == goal:
            found = True
            break

        for step in graph.directed_steps(node):
            neighbor = step.neighbor
            if neighbor in explored_set:
                continue
            new_cost = current_cost + graph.cost(step.edge, route_type, emergency=emergency)
            if new_cost < g_cost.get(neighbor, float("inf")) - 1e-12:
                g_cost[neighbor] = new_cost
                parents[neighbor] = (node, step.edge.key, step.forward)
                discovered.add(neighbor)
                counter += 1
                heapq.heappush(frontier, (new_cost, counter, neighbor))
                live = [(cost, key) for cost, _, key in frontier if key not in explored_set]
                recorder.add(
                    "relax",
                    graph=graph,
                    current=node,
                    neighbor=neighbor,
                    edge=step.edge,
                    g=new_cost,
                    h=graph.heuristic(neighbor, goal, route_type),
                    frontier=live,
                    visited=set(explored),
                    note=(
                        f"Relaxed {graph.nodes[node].name} -> {graph.nodes[neighbor].name}: "
                        f"new accumulated cost g={new_cost:.3f} via {step.edge.name or step.edge.key}."
                    ),
                )

    if not found or (goal not in parents and goal != start):
        recorder.note(
            f"The priority queue emptied without reaching {graph.nodes[goal].name}; no usable path exists."
        )
        outcome = SearchOutcome(
            algorithm="ucs",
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
            is_optimal=True,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    path = reconstruct_path(parents, start, goal)
    recorder.note(
        f"Goal {graph.nodes[goal].name} removed from the priority queue with the minimum cost; "
        "UCS therefore guarantees an optimal least-cost path for non-negative weights."
    )
    outcome = SearchOutcome(
        algorithm="ucs",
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
        is_optimal=True,
        extra_note=META["optimality_note"],
        emergency=emergency,
        message=f"Optimal route found with total cost {g_cost.get(goal, 0.0):.3f}.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
