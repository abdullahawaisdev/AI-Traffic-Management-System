"""Depth-First Search (DFS)."""
from __future__ import annotations

import time

from .base import (
    ALGORITHM_INFO,
    SearchOutcome,
    SearchRecorder,
    reconstruct_path,
    validate_endpoints,
)
from .graph import Graph, RouteType

META = ALGORITHM_INFO["dfs"]


def dfs(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "dfs", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome = SearchOutcome(
            algorithm="dfs",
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

    parents: dict[str, tuple[str, str, bool]] = {}
    g_cost: dict[str, float] = {start: 0.0}
    discovered: set[str] = {start}
    explored: list[str] = []
    stack: list[str] = [start]

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        frontier=[(0.0, start)],
        visited=set(),
        note=f"DFS pushes the start node {graph.nodes[start].name} onto a LIFO stack.",
    )

    found = False
    while stack:
        node = stack.pop()
        if node in explored:
            continue
        explored.append(node)
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=g_cost[node],
            h=graph.heuristic(node, goal, route_type),
            frontier=[(g_cost.get(key, 0.0), key) for key in stack],
            visited=set(explored),
            note=(
                f"Popped {graph.nodes[node].name} from the stack and marked it explored "
                f"({len(stack)} node(s) remain on the stack)."
            ),
        )
        if node == goal:
            found = True
            break

        # Push in reverse so the first adjacency entry is explored first.
        for step in reversed(graph.directed_steps(node)):
            neighbor = step.neighbor
            if neighbor in explored:
                continue
            tentative = g_cost[node] + graph.cost(step.edge, route_type, emergency=emergency)
            if neighbor in discovered and g_cost.get(neighbor, float("inf")) <= tentative:
                continue
            discovered.add(neighbor)
            parents[neighbor] = (node, step.edge.key, step.forward)
            g_cost[neighbor] = tentative
            stack.append(neighbor)
            recorder.add(
                "discover",
                graph=graph,
                current=node,
                neighbor=neighbor,
                edge=step.edge,
                g=tentative,
                h=graph.heuristic(neighbor, goal, route_type),
                frontier=[(g_cost.get(key, 0.0), key) for key in stack],
                visited=set(explored),
                note=(
                    f"Pushed {graph.nodes[neighbor].name} onto the stack via "
                    f"{step.edge.name or step.edge.key}; DFS will dive deeper before backtracking."
                ),
            )

    if not found or (goal not in parents and goal != start):
        recorder.note(
            f"DFS exhausted its stack without reaching {graph.nodes[goal].name}. "
            "The destination may be disconnected or isolated by blocked roads."
        )
        outcome = SearchOutcome(
            algorithm="dfs",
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
        f"Destination {graph.nodes[goal].name} reached. DFS path reconstruction follows the "
        "predecessors recorded when each node was first discovered."
    )
    outcome = SearchOutcome(
        algorithm="dfs",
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
        message="Route found. DFS offers no optimality guarantee for distance or travel time.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
