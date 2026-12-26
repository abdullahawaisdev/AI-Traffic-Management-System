"""Unit tests for Webster signal plan + density."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import webster  # noqa: E402


def test_density_levels():
    assert webster.density_level(0.3) == "Low"
    assert webster.density_level(0.6) == "Medium"
    assert webster.density_level(0.95) == "High"


def test_pcu_factors():
    assert webster.pcu({"car": 10, "motorcycle": 2, "bus": 1, "truck": 1}) == 10 + 1 + 2.5 + 2.5


def test_cycle_clamps():
    assert webster.optimal_cycle(0.2, 8) == 40
    assert webster.optimal_cycle(0.95, 8) == 120


def test_greens_sum_to_effective_green():
    roads = [{"name": "A", "flow_pcu_h": 900}, {"name": "B", "flow_pcu_h": 600}, {"name": "C", "flow_pcu_h": 300}]
    plan = webster.recommend(roads, {"A": 2, "B": 2, "C": 2}, mode="one_at_a_time")
    effective = plan.cycle_length - 4 * len(roads)
    assert sum(p.green for p in plan.phases) == int(round(effective))
    for p in plan.phases:
        assert webster.MIN_GREEN <= p.green <= webster.MAX_GREEN


def test_oversaturated():
    roads = [{"name": "A", "flow_pcu_h": 4000}, {"name": "B", "flow_pcu_h": 4000}]
    plan = webster.recommend(roads, {"A": 2, "B": 2}, mode="one_at_a_time")
    assert plan.oversaturated is True
    assert plan.cycle_length == 120