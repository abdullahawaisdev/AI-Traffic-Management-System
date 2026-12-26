"""Focused tests for line-crossing decision and timing helpers."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai import vehicle_detection as vd  # noqa: E402

A = (0.0, 0.0)
B = (100.0, 0.0)


def test_signed_distance_matches_side_sign():
    assert vd._signed_dist_to_line((50.0, -10.0), A, B) == -10.0
    assert vd._signed_dist_to_line((50.0, 10.0), A, B) == 10.0
    assert vd._signed_dist_to_line((50.0, -10.0), A, B) * vd._side((50.0, -10.0), A, B) > 0


def test_signed_distance_degenerate_line_is_finite():
    dist = vd._signed_dist_to_line((3.0, 4.0), A, A)
    assert dist == 5.0


def test_projection_t_along_segment():
    assert vd._project_t_along_segment((0.0, 0.0), A, B) == 0.0
    assert vd._project_t_along_segment((50.0, 0.0), A, B) == 0.5
    assert vd._project_t_along_segment((100.0, 0.0), A, B) == 1.0
    assert vd._project_t_along_segment((-10.0, 0.0), A, B) == -0.1


def test_crossing_tolerance_uses_floor_and_bbox_fraction():
    assert vd._line_cross_tolerance_px(10.0) == vd.LINE_CROSS_MIN_TOLERANCE_PX
    assert vd._line_cross_tolerance_px(100.0) == 60.0
    assert vd._line_cross_tolerance_px(-1.0) == vd.LINE_CROSS_MIN_TOLERANCE_PX


def test_interpolated_crossing_time_is_between_observed_frames():
    # Equal-magnitude approach/departure crosses halfway between frame 10 and 11.
    assert vd._interp_crossing_time(10, -2.0, 11, 2.0) == 10.5
    assert vd._interp_crossing_time(10, 2.0, 11, -2.0) == 10.5


def test_interpolated_crossing_time_is_clamped_to_bracket():
    assert vd._interp_crossing_time(10, -8.0, 20, -2.0) == 20.0
    assert vd._interp_crossing_time(10, 8.0, 20, 2.0) == 20.0
    assert vd._interp_crossing_time(10, 2.0, 11, 2.0) == 11.0


def test_point_to_segment_distance_rejects_far_outside_pass():
    assert vd._point_to_segment_dist(50.0, 5.0, A[0], A[1], B[0], B[1]) == 5.0
    assert vd._point_to_segment_dist(-100.0, 0.0, A[0], A[1], B[0], B[1]) == 100.0


def test_reference_interpolation_preserves_exact_synthetic_speed():
    # Synthetic: 10 m between lines, 30 fps, true 50 km/h => 0.72 s = 21.6 frames.
    # Reference-point samples straddling each zero crossing interpolate to the
    # true frame, so no bbox-edge timing bias is introduced.
    fps = 30.0
    line_a_cross = vd._interp_crossing_time(99, -3.0, 100, 3.0)
    line_b_cross = vd._interp_crossing_time(121, -1.0, 122, 9.0)
    dt = abs(line_b_cross - line_a_cross) / fps
    speed = vd.speed_kmh_fn(10.0, dt)
    assert speed == 50.0


def test_slow_reference_sign_flip_uses_window_motion():
    # A real crossing can move only 2.2 px over 11 frames near the line.
    samples = [
        {"frame": i, "dist": 1.0 - 0.2 * i, "point": (50.0, 1.0 - 0.2 * i)}
        for i in range(12)
    ]
    total, crosswise, span = vd._crossing_motion(samples, A, B)
    assert total >= vd.LINE_CROSS_MIN_TRACK_MOTION_PX
    assert crosswise >= vd.LINE_CROSS_MIN_CROSSWISE_PX
    assert span == 11.0


def test_provisional_crossing_rejects_extrapolation_beyond_observed_window():
    # Bbox overlap is recognition evidence only; timestamp must not be invented
    # by extrapolating beyond the observed reference trajectory window.
    samples = [
        {"frame": f, "dist": -2.0 * (20 - f), "point": (50.0, -2.0 * (20 - f)),
         "t": 0.5, "bbox_intersects": True, "bbox_near": True}
        for f in range(8, 20)
    ]
    assert vd._provisional_crossing_time(samples, A, B, 60.0) is None


def test_provisional_crossing_rejects_sign_flip_cases_handled_by_interpolation():
    # Exact centroid sign flips are handled by interpolation in the frame loop,
    # not by provisional extrapolation/fitting.
    samples = [
        {"frame": f, "dist": -2.0 * (20 - f), "point": (50.0, -2.0 * (20 - f)),
         "t": 0.5, "bbox_intersects": True, "bbox_near": True}
        for f in range(8, 22)
    ]
    assert vd._provisional_crossing_time(samples, A, B, 60.0) is None


def test_provisional_crossing_rejects_stationary_jitter():
    samples = [
        {"frame": f, "dist": -6.0 + 0.05 * (f % 2), "point": (50.0, -6.0),
         "t": 0.5, "bbox_intersects": True, "bbox_near": True}
        for f in range(20)
    ]
    assert vd._provisional_crossing_time(samples, A, B, 60.0) is None


def test_fragment_pairing_uses_continuous_track_fragments():
    def fragment(tid, first, last, points, crossings, height=80.0):
        return {
            "classes": Counter({"car": 1}), "first": first, "last": last,
            "first_centroid": points[0][1:], "last_centroid": points[-1][1:],
            "bbox": [0.0, 0.0, 10.0, height], "first_bbox": [0.0, 0.0, 10.0, height],
            "centroids": points, "_final_crossings": crossings,
        }

    tracks = {
        1: fragment(1, 0, 10, [(0, 100.0, 100.0), (10, 80.0, 110.0)], {"Line 1": 5.0}),
        2: fragment(2, 14, 16, [(14, 75.0, 112.0), (16, 70.0, 114.0)], {}),
        3: fragment(3, 20, 30, [(20, 60.0, 116.0), (30, 40.0, 126.0)], {"Line 2": 25.0}),
    }
    paired = vd._merge_fragment_crossings(tracks, ["Line 1", "Line 2"])
    assert len(paired) == 1
    assert paired[0]["members"] == [1, 2, 3]
    assert tracks[3]["_paired_crossings"] == {"Line 1": 5.0, "Line 2": 25.0}


def test_tilted_line_sign_flip_interpolates_across_observed_frames():
    a, b = (0.0, 0.0), (100.0, 100.0)
    d0 = vd._signed_dist_to_line((50.0, 40.0), a, b)
    d1 = vd._signed_dist_to_line((50.0, 60.0), a, b)
    assert d0 < 0.0 < d1
    assert vd._interp_crossing_time(10, d0, 11, d1) == 10.5


def test_bbox_near_line_is_not_treated_as_crossing():
    # A bbox merely within the tolerance band near a line supplies recognition
    # evidence only; it has no signed-distance sign flip and no timestamp.
    a, b = (20.0, 0.0), (20.0, 100.0)
    bbox = (0.0, 0.0, 10.0, 10.0)
    assert not vd._bbox_intersects_segment(bbox, a, b, 0.0)
    assert vd._bbox_near_segment(bbox, a, b, 15.0)
    assert vd._signed_dist_to_line((5.0, 5.0), a, b) > 0.0
    assert vd._signed_dist_to_line((5.0, 50.0), a, b) > 0.0


def test_fragment_pairing_does_not_touch_complete_tracks():
    tracks = {
        1: {
            "classes": Counter({"car": 1}), "first": 0, "last": 20,
            "first_centroid": (100.0, 100.0), "last_centroid": (60.0, 120.0),
            "bbox": [0.0, 0.0, 10.0, 80.0], "first_bbox": [0.0, 0.0, 10.0, 80.0],
            "centroids": [(0, 100.0, 100.0), (20, 60.0, 120.0)],
            "_final_crossings": {"Line 1": 5.0, "Line 2": 15.0},
        }
    }
    assert vd._merge_fragment_crossings(tracks, ["Line 1", "Line 2"]) == []
    assert "_paired_crossings" not in tracks[1]
