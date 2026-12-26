"""A* search: f(n) = g(n) + h(n)."""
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

META = ALGORITHM_INFO["astar"]


def astar(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "astar", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome = SearchOutcome(
            algorithm="astar",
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
    h_start = graph.heuristic(start, goal, route_type)
    frontier: list[tuple[float, float, int, str]] = [(h_start, 0.0, counter, start)]
    g_cost: dict[str, float] = {start: 0.0}
    parents: dict[str, tuple[str, str, bool]] = {}
    discovered: set[str] = {start}
    explored: list[str] = []
    closed: set[str] = set()
    heuristic_km = graph.heuristic_km(start, goal)

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        h=h_start,
        f=h_start,
        frontier=[(h_start, start)],
        visited=set(),
        note=(
            f"A* initialises g({graph.nodes[start].name})=0 and estimates the remaining straight-line "
            f"distance as {heuristic_km:.3f} km, converted to {h_start:.3f} cost units. "
            "f(n) = g(n) + h(n)."
        ),
    )

    found = False
    while frontier:
        f_value, g_value, _, node = heapq.heappop(frontier)
        if node in closed and g_value >= g_cost.get(node, float("inf")) - 1e-12:
            continue
        if g_value > g_cost.get(node, float("inf")) + 1e-12:
            continue
        closed.add(node)
        if node not in explored:
            explored.append(node)
        h_value = graph.heuristic(node, goal, route_type)
        live = [
            (priority, key)
            for priority, _, _, key in frontier
            if key not in closed or priority < f_value
        ]
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=g_value,
            h=h_value,
            f=f_value,
            frontier=live,
            visited=set(closed),
            note=(
                f"Expanded {graph.nodes[node].name}: g(n)={g_value:.3f}, "
                f"h(n)={h_value:.3f}, f(n)={f_value:.3f}. "
                "A* picks the node with the smallest f(n)."
            ),
        )
        if node == goal:
            found = True
            break

        for step in graph.directed_steps(node):
            neighbor = step.neighbor
            edge_cost = graph.cost(step.edge, route_type, emergency=emergency)
            candidate_g = g_value + edge_cost
            if candidate_g >= g_cost.get(neighbor, float("inf")) - 1e-12:
                continue
            g_cost[neighbor] = candidate_g
            parents[neighbor] = (node, step.edge.key, step.forward)
            discovered.add(neighbor)
            h_neighbor = graph.heuristic(neighbor, goal, route_type)
            candidate_f = candidate_g + h_neighbor
            counter += 1
            heapq.heappush(frontier, (candidate_f, candidate_g, counter, neighbor))
            closed.discard(neighbor)
            live = [(priority, key) for priority, _, _, key in frontier if key not in closed]
            recorder.add(
                "relax",
                graph=graph,
                current=node,
                neighbor=neighbor,
                edge=step.edge,
                g=candidate_g,
                h=h_neighbor,
                f=candidate_f,
                frontier=live,
                visited=set(closed),
                note=(
                    f"Updated {graph.nodes[neighbor].name}: g(n)={candidate_g:.3f}, "
                    f"h(n)={h_neighbor:.3f}, f(n)={candidate_f:.3f}."
                ),
            )

    if not found or (goal not in parents and goal != start):
        recorder.note(
            f"A* exhausted the open set without reaching {graph.nodes[goal].name}; "
            "the destination is unreachable with open roads."
        )
        outcome = SearchOutcome(
            algorithm="astar",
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
        f"Goal {graph.nodes[goal].name} expanded with f(n)={g_cost[goal]:.3f}. "
        "Because h(n) never overestimates the remaining cost, this path is optimal."
    )
    outcome = SearchOutcome(
        algorithm="astar",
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
        extra_note=(
            f"{META['optimality_note']} Straight-line heuristic scaled by "
            f"{graph._heuristic_scale:.3f} to remain admissible."
        ),
        emergency=emergency,
        message=f"Optimal route found with total cost {g_cost[goal]:.3f}.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
