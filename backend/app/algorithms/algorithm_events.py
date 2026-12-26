"""Helpers for interpreting the real search-event stream used by the UI."""
from __future__ import annotations

from typing import Any

from .base import SearchRecorder

EVENT_STEPS = ("init", "explore", "discover", "relax", "path", "done")

EVENT_COLORS = {
    "unexplored_node": "#3B82F6",
    "explored_node": "#EAB308",
    "current_node": "#F97316",
    "start": "#22C55E",
    "goal": "#EF4444",
    "unexplored_road": "#475569",
    "explored_road": "#F59E0B",
    "final_route": "#22C55E",
    "alternative_route": "#A78BFA",
    "blocked_road": "#7F1D1D",
}


def summarize_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate a raw event stream (used by tests and the analytics panel)."""
    counts: dict[str, int] = {}
    for event in events:
        step = event.get("step", "unknown")
        counts[step] = counts.get(step, 0) + 1
    last = events[-1] if events else None
    return {
        "total": len(events),
        "by_step": counts,
        "last_step": last.get("step") if last else None,
        "last_note": last.get("note") if last else None,
    }


def rebuild_explored_state(events: list[dict[str, Any]], upto: int) -> dict[str, Any]:
    """Reconstruct the explored/current state at an arbitrary animation step."""
    explored: list[str] = []
    explored_edges: list[str] = []
    current = None
    for event in events[: max(0, upto)]:
        if event.get("step") == "explore" and event.get("current"):
            current = event["current"]
            if current not in explored:
                explored.append(current)
        if event.get("edge") and event["edge"] not in explored_edges:
            explored_edges.append(event["edge"])
    return {"explored": explored, "explored_edges": explored_edges, "current": current}


__all__ = ["EVENT_COLORS", "EVENT_STEPS", "SearchRecorder", "rebuild_explored_state", "summarize_events"]
