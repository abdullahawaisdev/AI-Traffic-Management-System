"""Breadth-First Search (BFS)."""
from __future__ import annotations

import time
from collections import deque

from .base import (
    ALGORITHM_INFO,
    SearchOutcome,
    SearchRecorder,
    error_outcome,
    reconstruct_path,
    validate_endpoints,
)
from .graph import Graph, RouteType

META = ALGORITHM_INFO["bfs"]


def bfs(
    graph: Graph,
    start: str,
    goal: str,
    route_type: RouteType = "shortest_distance",
    emergency: bool = False,
    event_limit: int = 3000,
) -> SearchOutcome:
    started = time.perf_counter()
    recorder = SearchRecorder(event_limit)
    error = validate_endpoints(graph, "bfs", start, goal, route_type)
    if error:
        error.execution_ms = (time.perf_counter() - started) * 1000
        return error

    if start == goal:
        outcome = SearchOutcome(
            algorithm="bfs",
            start=start,
            goal=goal,
            route_type=route_type,
            path=[start],
            explored=[start],
            discovered={start},
            g_cost={start: 0.0},
            message="Start and destination are identical; no travel is required.",
            extra_note="BFS recognised that the source and target are the same node.",
        )
        recorder.note(f"Start and destination are both {graph.nodes[start].name}.")
        outcome.notes = recorder.notes
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    parents: dict[str, tuple[str, str, bool]] = {}
    g_cost: dict[str, float] = {start: 0.0}
    discovered: set[str] = {start}
    explored: list[str] = []
    queue: deque[str] = deque([start])

    recorder.add(
        "init",
        graph=graph,
        current=start,
        g=0.0,
        frontier=[(0.0, start)],
        visited=set(),
        note=f"BFS initialises a FIFO queue with the start node {graph.nodes[start].name}.",
    )

    found = False
    level = 0
    while queue:
        node = queue.popleft()
        explored.append(node)
        frontier = [(g_cost[key], key) for key in queue]
        recorder.add(
            "explore",
            graph=graph,
            current=node,
            g=g_cost[node],
            h=graph.heuristic(node, goal, route_type),
            frontier=frontier,
            visited=set(explored),
            note=(
                f"Dequeued {graph.nodes[node].name} (level {level}); "
                f"{len(queue)} node(s) remain in the queue."
            ),
        )
        if node == goal:
            found = True
            break

        child_level = 0
        for step in graph.directed_steps(node):
            neighbor = step.neighbor
            if neighbor in discovered:
                continue
            discovered.add(neighbor)
            parents[neighbor] = (node, step.edge.key, step.forward)
            g_cost[neighbor] = g_cost[node] + graph.cost(
                step.edge, route_type, emergency=emergency
            )
            queue.append(neighbor)
            child_level += 1
            frontier = [(g_cost[key], key) for key in queue]
            recorder.add(
                "discover",
                graph=graph,
                current=node,
                neighbor=neighbor,
                edge=step.edge,
                g=g_cost[neighbor],
                h=graph.heuristic(neighbor, goal, route_type),
                frontier=frontier,
                visited=set(explored),
                note=(
                    f"Discovered {graph.nodes[neighbor].name} from {graph.nodes[node].name} "
                    f"via {step.edge.name or step.edge.key}; appended to the queue."
                ),
            )
            if neighbor == goal:
                found = True
                break
        if child_level:
            level += 1
        if found:
            break

    if not found or (goal not in parents and goal != start):
        recorder.note(
            f"The queue emptied without reaching {graph.nodes[goal].name}; the graph is disconnected "
            "for this origin/destination pair or all usable roads are blocked."
        )
        outcome = SearchOutcome(
            algorithm="bfs",
            start=start,
            goal=goal,
            route_type=route_type,
            status="no_path",
            message="No path exists between the selected locations.",
            explored=explored,
            discovered=discovered,
            g_cost=g_cost,
            notes=recorder.notes,
            events=recorder.events,
            is_optimal=False,
            extra_note=META["optimality_note"],
        )
        outcome.execution_ms = (time.perf_counter() - started) * 1000
        return outcome

    path = reconstruct_path(parents, start, goal)
    recorder.note(
        f"Destination {graph.nodes[goal].name} reached. BFS reconstructs the path by walking "
        "backwards through the predecessor map."
    )
    outcome = SearchOutcome(
        algorithm="bfs",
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
        message="Route found. BFS guarantees the fewest road segments, not the lowest weighted cost.",
    )
    recorder.final_note()
    outcome.execution_ms = (time.perf_counter() - started) * 1000
    return outcome
