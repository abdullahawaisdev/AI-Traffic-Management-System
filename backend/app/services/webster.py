"""Webster's method + density helpers (pure, unit-testable).

Only RECOMMENDS plans; never controls hardware.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SATURATION_FLOW = 1800.0  # PCU/h/lane
MIN_GREEN = 10
MAX_GREEN = 70
MIN_CYCLE = 40
MAX_CYCLE = 120
YELLOW = 3
ALL_RED = 2
DEFAULT_GREEN = 30

PCU_FACTORS = {"car": 1.0, "motorcycle": 0.5, "bus": 2.5, "truck": 2.5, "van": 1.5, "other": 1.0}


def pcu(counts: dict) -> float:
    return sum(PCU_FACTORS.get(k, 1.0) * float(v) for k, v in counts.items())


def density_level(vc: float) -> str:
    if vc < 0.5:
        return "Low"
    if vc <= 0.85:
        return "Medium"
    return "High"


def density_color(vc: float) -> str:
    return {"Low": "#22C55E", "Medium": "#FACC15", "High": "#EF4444"}[density_level(vc)]


def saturation(lanes: int, base: float = SATURATION_FLOW) -> float:
    return max(1.0, base * max(1, int(lanes)))


def degree(flow_pcu_h: float, lanes: int) -> float:
    return max(0.0, flow_pcu_h / saturation(lanes))


def optimal_cycle(y_sum: float, lost_time: float, min_cycle: int = MIN_CYCLE, max_cycle: int = MAX_CYCLE) -> int:
    if y_sum >= 0.9:
        return max_cycle
    denom = 1.0 - y_sum
    if denom <= 0.01:
        return max_cycle
    raw = (1.5 * lost_time + 5.0) / denom
    return int(round(min(max(raw, min_cycle), max_cycle)))


def _allocate(y_values, effective_green, min_green, max_green):
    n = len(y_values)
    if n == 0:
        return []
    total = sum(y_values) or 1.0
    greens = [max(min_green, min(max_green, (y / total) * effective_green)) for y in y_values]
    rounded = [int(round(g)) for g in greens]
    diff = int(round(effective_green)) - sum(rounded)
    order = sorted(range(n), key=lambda i: rounded[i] < max_green, reverse=True)
    idx = 0
    guard = 0
    while diff != 0 and guard < 10000:
        i = order[idx % n]
        if diff > 0 and rounded[i] < max_green:
            rounded[i] += 1
            diff -= 1
        elif diff < 0 and rounded[i] > min_green:
            rounded[i] -= 1
            diff += 1
        idx += 1
        guard += 1
    return rounded


@dataclass
class PlanPhase:
    road: str
    green: int
    yellow: int = YELLOW
    all_red: int = ALL_RED
    y: float = 0.0
    flow_pcu_h: float = 0.0
    default_green: int = DEFAULT_GREEN
    delta: int = 0


@dataclass
class SignalPlan:
    cycle_length: int
    y_sum: float
    oversaturated: bool
    mode: str
    phases: list[PlanPhase] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def recommend(roads: list[dict], lanes: dict | None = None, mode: str = "one_at_a_time") -> SignalPlan:
    """roads: [{name, flow_pcu_h}]. lanes: {name: lanes}. mode: one_at_a_time | opposite."""
    lanes = lanes or {}
    phases_in = []
    for road in roads:
        name = road["name"]
        ln = int(lanes.get(name, 2))
        phases_in.append((name, float(road.get("flow_pcu_h", 0.0)), ln))

    if mode == "opposite" and len(phases_in) >= 2:
        # Pair roads (0,1), (2,3)...
        grouped = []
        for i in range(0, len(phases_in), 2):
            pair = phases_in[i:i + 2]
            grouped.append(pair)
        y_values = [sum(p[1] / saturation(p[2]) for p in pair) for pair in grouped]
        lost = 4.0 * len(grouped)
        cycle = optimal_cycle(sum(y_values), lost)
        eff = max(1.0, cycle - lost)
        greens = _allocate(y_values, eff, MIN_GREEN, MAX_GREEN)
        phases: list[PlanPhase] = []
        for pair, y, g in zip(grouped, y_values, greens):
            for (name, flow, ln) in pair:
                red = max(0, cycle - g - YELLOW)
                phases.append(PlanPhase(road=name, green=g, yellow=YELLOW, all_red=ALL_RED, y=round(flow / saturation(ln), 4),
                                        flow_pcu_h=flow, delta=g - DEFAULT_GREEN))
        return SignalPlan(cycle_length=cycle, y_sum=round(sum(y_values), 4), oversaturated=sum(y_values) >= 0.9,
                          mode=mode, phases=phases, notes=["Opposite roads share a green phase."])

    # one road at a time
    y_values = [flow / saturation(ln) for (name, flow, ln) in phases_in]
    lost = 4.0 * len(phases_in)
    cycle = optimal_cycle(sum(y_values), lost)
    eff = max(1.0, cycle - lost)
    greens = _allocate(y_values, eff, MIN_GREEN, MAX_GREEN)
    phases = []
    for (name, flow, ln), y, g in zip(phases_in, y_values, greens):
        red = max(0, cycle - g - YELLOW)
        phases.append(PlanPhase(road=name, green=g, yellow=YELLOW, all_red=ALL_RED, y=round(y, 4),
                                flow_pcu_h=flow, delta=g - DEFAULT_GREEN))
    notes = []
    if sum(y_values) >= 0.9:
        notes.append("Oversaturated (Y >= 0.9): using maximum cycle. Consider other measures.")
    return SignalPlan(cycle_length=cycle, y_sum=round(sum(y_values), 4), oversaturated=sum(y_values) >= 0.9,
                      mode=mode, phases=phases, notes=notes)


__all__ = ["pcu", "density_level", "density_color", "saturation", "degree", "optimal_cycle",
           "recommend", "PlanPhase", "SignalPlan", "PCU_FACTORS", "DEFAULT_GREEN"]