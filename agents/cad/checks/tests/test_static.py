from __future__ import annotations

import pytest

from agents.cad.checks.static import clearance_shell, min_distance, overlap_volume
from agents.cad.checks.tests.fixtures import (
    boxed_pocket,
    two_boxes_with_gap,
    two_boxes_with_overlap,
)


def test_min_distance_pass():
    a, b = two_boxes_with_gap(0.5)
    res = min_distance({"kind": "min_distance", "label": "ab", "severity": "blocker",
                        "a": a, "b": b, "gap_mm": 0.4})
    assert res.passed is True
    assert res.evidence["actual_mm"] == pytest.approx(0.5, abs=1e-3)
    assert res.threshold == 0.4


def test_min_distance_fail_records_actual():
    a, b = two_boxes_with_gap(0.5)
    res = min_distance({"kind": "min_distance", "label": "ab", "severity": "blocker",
                        "a": a, "b": b, "gap_mm": 0.6})
    assert res.passed is False
    assert res.evidence["actual_mm"] == pytest.approx(0.5, abs=1e-3)


def test_overlap_volume_pass_on_touching_faces():
    a, b = two_boxes_with_gap(0.0)
    res = overlap_volume({"kind": "overlap_volume", "label": "ab", "severity": "blocker",
                          "a": a, "b": b, "max_mm3": 1.0})
    assert res.passed is True
    assert res.evidence["actual_mm3"] <= 1.0


def test_overlap_volume_fail_records_actual():
    a, b = two_boxes_with_overlap(1.0)
    res = overlap_volume({"kind": "overlap_volume", "label": "ab", "severity": "blocker",
                          "a": a, "b": b, "max_mm3": 50.0})
    # 1mm × 10mm × 10mm = 100 mm³ overlap
    assert res.passed is False
    assert res.evidence["actual_mm3"] == pytest.approx(100.0, rel=0.05)


def test_clearance_shell_passes_when_gap_uniform():
    body, peg = boxed_pocket(pocket_xy=(40.4, 40.4), pocket_z=4.0, wall=2.0)
    # pocket is 40.4 around a 40 peg → 0.2 per side
    res = clearance_shell({"kind": "clearance_shell", "label": "pcb_pocket",
                           "severity": "blocker", "part": peg, "around": body,
                           "gap_mm": 0.15})
    assert res.passed is True


def test_clearance_shell_fails_when_face_touches():
    body, peg = boxed_pocket(pocket_xy=(40.0, 40.0), pocket_z=4.0, wall=2.0)
    # pocket exactly matches peg → some face has zero clearance
    res = clearance_shell({"kind": "clearance_shell", "label": "pcb_pocket",
                           "severity": "blocker", "part": peg, "around": body,
                           "gap_mm": 0.2})
    assert res.passed is False
    assert res.evidence["min_gap_mm"] < 0.2


def test_unknown_kind_raises():
    a, b = two_boxes_with_gap(0.0)
    with pytest.raises(KeyError):
        min_distance({"kind": "wrong", "label": "x", "severity": "blocker",
                      "a": a, "b": b, "gap_mm": 0.0})
