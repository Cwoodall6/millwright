"""Unit tests for joint_sweep predicate.

Two joints exercised: LinearJoint (translation) and RevoluteJoint (rotation).
Each joint gets a clear-path and a blocked-path scenario.
"""
from __future__ import annotations

import pytest
import build123d as b3d

from agents.cad.checks.swept import joint_sweep


def _box_with_linear_joint(size, center, joint_label, joint_axis):
    """Build a box and attach a LinearJoint along the given axis."""
    part = b3d.Box(size[0], size[1], size[2]).moved(b3d.Pos(*center))
    b3d.LinearJoint(
        label=joint_label,
        to_part=part,
        axis=joint_axis,
        linear_range=(0.0, 50.0),
    )
    return part


def _box_with_revolute_joint(size, center, joint_label, joint_axis):
    part = b3d.Box(size[0], size[1], size[2]).moved(b3d.Pos(*center))
    b3d.RevoluteJoint(
        label=joint_label,
        to_part=part,
        axis=joint_axis,
        angular_range=(0.0, 180.0),
    )
    return part


def test_linear_joint_clear_path_passes():
    """A LinearJoint sliding lid through 30 mm with no obstacle passes."""
    lid = _box_with_linear_joint(
        size=(20, 20, 4), center=(0, 0, 10),
        joint_label="slide", joint_axis=b3d.Axis.Z,
    )
    res = joint_sweep({
        "kind": "joint_sweep",
        "label": "lid_slide_clear",
        "severity": "blocker",
        "joint": lid.joints["slide"],
        "param_range": (0.0, 30.0),
        "n_samples": 8,
        "actor": lid,
        "against": [],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is True
    assert res.kind == "joint_sweep"
    assert res.evidence["actual_mm3"] <= 1.0


def test_linear_joint_blocked_path_fails():
    """LinearJoint sliding lid into a wall halfway through travel fails."""
    lid = _box_with_linear_joint(
        size=(20, 20, 4), center=(0, 0, 10),
        joint_label="slide", joint_axis=b3d.Axis.Z,
    )
    wall = b3d.Box(40, 40, 2).moved(b3d.Pos(0, 0, 25))
    res = joint_sweep({
        "kind": "joint_sweep",
        "label": "lid_slide_blocked",
        "severity": "blocker",
        "joint": lid.joints["slide"],
        "param_range": (0.0, 30.0),
        "n_samples": 8,
        "actor": lid,
        "against": [wall],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is False
    assert res.evidence["actual_mm3"] > 1.0
    assert "obstacle_overlaps" in res.evidence


def test_revolute_joint_clear_arc_passes():
    """RevoluteJoint rotating a door through 90 deg with no obstacle passes."""
    door = _box_with_revolute_joint(
        size=(30, 2, 20), center=(15, 0, 10),
        joint_label="hinge", joint_axis=b3d.Axis.Z,
    )
    res = joint_sweep({
        "kind": "joint_sweep",
        "label": "door_open_clear",
        "severity": "blocker",
        "joint": door.joints["hinge"],
        "param_range": (0.0, 90.0),
        "n_samples": 8,
        "actor": door,
        "against": [],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is True
    assert res.evidence["actual_mm3"] <= 1.0


def test_revolute_joint_blocked_arc_fails():
    """RevoluteJoint rotating a door into a wall partway through arc fails."""
    door = _box_with_revolute_joint(
        size=(30, 2, 20), center=(15, 0, 10),
        joint_label="hinge", joint_axis=b3d.Axis.Z,
    )
    obstacle = b3d.Box(2, 30, 20).moved(b3d.Pos(0, 15, 10))
    res = joint_sweep({
        "kind": "joint_sweep",
        "label": "door_open_blocked",
        "severity": "blocker",
        "joint": door.joints["hinge"],
        "param_range": (0.0, 90.0),
        "n_samples": 8,
        "actor": door,
        "against": [obstacle],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is False
    assert res.evidence["actual_mm3"] > 1.0


def test_unsupported_joint_kind_raises():
    """CylindricalJoint and BallJoint are deferred; predicate must error clearly."""
    part = b3d.Box(10, 10, 10)
    b3d.CylindricalJoint(
        label="screw",
        to_part=part,
        axis=b3d.Axis.Z,
        linear_range=(0, 10),
        angular_range=(0, 360),
    )
    with pytest.raises(TypeError, match="joint_sweep supports.*LinearJoint.*RevoluteJoint"):
        joint_sweep({
            "kind": "joint_sweep",
            "label": "x",
            "severity": "blocker",
            "joint": part.joints["screw"],
            "param_range": (0, 10),
            "n_samples": 4,
            "actor": part,
            "against": [],
            "max_overlap_mm3": 1.0,
        })


def test_n_samples_below_two_raises():
    part = b3d.Box(10, 10, 10)
    b3d.LinearJoint(label="s", to_part=part, axis=b3d.Axis.Z, linear_range=(0, 10))
    with pytest.raises(ValueError, match="n_samples"):
        joint_sweep({
            "kind": "joint_sweep",
            "label": "x",
            "severity": "blocker",
            "joint": part.joints["s"],
            "param_range": (0, 10),
            "n_samples": 1,
            "actor": part,
            "against": [],
            "max_overlap_mm3": 1.0,
        })


def test_joint_sweep_honors_flex_parts():
    """flex_parts subtraction applies to joint-driven sweeps too."""
    from agents.cad.checks.tests.fixtures import box

    # actor: 5×5×5 centered at origin (z: -2.5..2.5), travels +6 mm in Z.
    # Swept hull spans z: -2.5..3.5 (final pose z:3.5..8.5 is subtracted per semantics).
    actor = box(5, 5, 5, center=(0, 0, 0))
    tab = box(2, 2, 1, center=(0, 0, 3))   # z: 2.5..3.5 — inside swept path (flex)
    rib = box(10, 10, 1, center=(0, 0, 2))  # z: 1.5..2.5 — inside swept path (rigid)

    # Manually attach a LinearJoint to actor for the sweep.
    j = b3d.LinearJoint("slot", to_part=actor, axis=b3d.Axis.Z, linear_range=(0, 6))
    res = joint_sweep({
        "kind": "joint_sweep", "label": "flex_in_joint", "severity": "blocker",
        "joint": j, "param_range": (0.0, 6.0),
        "actor": actor, "against": [tab, rib],
        "_flex_parts": [tab],
        "max_overlap_mm3": 1.0,
    })
    # tab is in flex_parts → only rib's overlap counts → still fails (rib in path).
    assert res.passed is False
    assert res.evidence["n_flex_parts"] == 1


def test_revolute_hinge_near_pivot_geometry_no_false_positive():
    """A lid rotating about a hinge must not collide with geometry that sits
    inside the old all-poses bbox hull but outside the true swept volume.

    Regression for the bbox-hull fallback: a block placed behind the hinge
    axis (where a real lid's knuckle web lives) was engulfed by the hull
    and every hinge false-failed.
    """
    import build123d as b3d
    from agents.cad.checks.swept import joint_sweep

    # Lid: 30 x 20 x 3 plate, back edge at y=10, hinge axis along X at
    # (y=11, z=1.5) — just behind the plate.
    lid = b3d.Box(30, 20, 3).moved(b3d.Pos(0, 0, 1.5))
    b3d.RevoluteJoint(
        label="hinge", to_part=lid,
        axis=b3d.Axis((0, 11, 1.5), (1, 0, 0)),
        angular_range=(0.0, 90.0),
    )
    # Obstacle BEHIND the axis: inside the bbox hull of (closed ∪ open)
    # poses, but never touched by the actual rotation.
    knuckle_web = b3d.Box(30, 4, 10).moved(b3d.Pos(0, 14.5, -5))

    res = joint_sweep({
        "kind": "joint_sweep", "label": "lid_open", "severity": "blocker",
        "joint": lid.joints["hinge"], "param_range": (0.0, 90.0),
        "n_samples": 16, "actor": lid, "against": [knuckle_web],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is True, res.evidence
