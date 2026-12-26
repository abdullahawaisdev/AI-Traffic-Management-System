"""Unit tests for tracking-based unique counting and majority vote."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai import vehicle_detection as vd  # noqa: E402


def test_unique_counting_by_track():
    final_tracks = [
        {"track_id": 1, "class": "car"},
        {"track_id": 2, "class": "car"},
        {"track_id": 3, "class": "truck"},
    ]
    counts = vd._summarise_tracks(final_tracks)
    assert counts["car"] == 2
    assert counts["truck"] == 1
    assert sum(counts.values()) == 3


def test_majority_vote_class():
    votes = Counter({"car": 5, "truck": 2})
    assert votes.most_common(1)[0][0] == "car"


def test_line_crossing_side_change():
    a, b = (0.0, 0.0), (10.0, 0.0)
    assert vd._side((5.0, -1.0), a, b) * vd._side((5.0, 1.0), a, b) < 0


def test_reliability_levels():
    high, _ = vd._reliability([{"frames": 20} for _ in range(5)], 0.8)
    assert high == "High"
    low, _ = vd._reliability([{"frames": 5} for _ in range(5)], 0.3)
    assert low == "Low"
    none, _ = vd._reliability([], 0.0)
    assert none == "Low"


def test_speed_kmh():
    assert vd.speed_kmh_fn(100.0, 10.0) == 36.0  # 100m in 10s = 36 km/h
    assert vd.speed_kmh_fn(50.0, 0.0) is None      # no elapsed time
    assert vd.speed_kmh_fn(-5.0, 10.0) is None


def test_seatbelt_inconclusive():
    from app.ai import seatbelt
    result = seatbelt.check(None)
    # No crop/evidence must not be treated as a confirmed seatbelt violation.
    assert result["status"] in ("Inconclusive", "Not Applicable", "Uncertain", "Model Unavailable")