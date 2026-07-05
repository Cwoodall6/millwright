from __future__ import annotations

import pytest

from agents.cad.checks.swept import linear_sweep
from agents.cad.checks.tests.fixtures import box


def test_peg_slides_into_pocket_along_z():
    # 5×5×5 peg, ceiling 12 units above, slides down 12 units, no obstacle.
    peg = box(5, 5, 5, center=(0, 0, 12))
    floor = box(20, 20, 1, center=(0, 0, -0.5))
    res = linear_sweep({
        "kind": "linear_sweep", "label": "peg_drop", "severity": "blocker",
        "actor": peg, "motion": (0.0, 0.0, -10.0),
        "against": [floor], "max_overlap_mm3": 1.0,
    })
    assert res.passed is True
    assert res.evidence["actual_mm3"] <= 1.0


def test_peg_hits_obstacle_during_sweep():
    peg = box(5, 5, 5, center=(0, 0, 12))
    wall = box(20, 20, 1, center=(0, 0, 7))  # right in the sweep path
    res = linear_sweep({
        "kind": "linear_sweep", "label": "peg_drop_blocked", "severity": "blocker",
        "actor": peg, "motion": (0.0, 0.0, -10.0),
        "against": [wall], "max_overlap_mm3": 1.0,
    })
    assert res.passed is False
    assert res.evidence["actual_mm3"] > 1.0
    # which obstacle hit is recorded
    assert "obstacle_overlaps" in res.evidence


def test_zero_motion_is_a_harness_error():
    a = box(1, 1, 1)
    with pytest.raises(ValueError):
        linear_sweep({
            "kind": "linear_sweep", "label": "x", "severity": "blocker",
            "actor": a, "motion": (0, 0, 0), "against": [], "max_overlap_mm3": 1.0,
        })


def test_convex_fast_path_overlap_matches_slow_path(monkeypatch):
    """Convex fast path overlap matches the leading-face slow path
    within OCCT rounding for an axis-aligned scene."""
    peg = box(5, 5, 5, center=(0, 0, 12))
    wall = box(20, 20, 1, center=(0, 0, 7))
    spec = {
        "kind": "linear_sweep", "label": "blocked", "severity": "blocker",
        "actor": peg, "motion": (0.0, 0.0, -10.0),
        "against": [wall], "max_overlap_mm3": 1.0,
    }
    fast_res = linear_sweep(spec)

    from agents.cad.checks import swept as sw
    monkeypatch.setattr(sw, "_is_convex", lambda _a: False)
    slow_res = linear_sweep(spec)
    assert abs(fast_res.evidence["actual_mm3"] - slow_res.evidence["actual_mm3"]) < 0.5
    assert fast_res.passed == slow_res.passed


def test_min_distance_early_reject_records_zero_overlap():
    """Strictly-separated obstacle returns overlap=0 without running the
    boolean intersect."""
    peg = box(5, 5, 5, center=(0, 0, 12))
    far_wall = box(5, 5, 1, center=(100, 0, 0))
    res = linear_sweep({
        "kind": "linear_sweep", "label": "clear", "severity": "blocker",
        "actor": peg, "motion": (0.0, 0.0, -10.0),
        "against": [far_wall], "max_overlap_mm3": 1.0,
    })
    assert res.passed is True
    assert res.evidence["actual_mm3"] == 0.0
    assert res.evidence["obstacle_overlaps"][0]["overlap_mm3"] == 0.0
