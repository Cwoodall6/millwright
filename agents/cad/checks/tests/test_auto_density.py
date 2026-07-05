from __future__ import annotations

import math

import build123d as b3d

from agents.cad.checks.swept import _auto_n_samples, joint_sweep
from agents.cad.checks.tests.fixtures import box


def test_auto_n_samples_linear_scales_with_path_length():
    """Linear path 50 mm at 0.2 mm layer → 50 / (0.2*1.25) = 200 samples
    (capped). Long enough to span a narrow obstacle every ~0.25 mm."""
    actor = box(1, 1, 1)
    j = b3d.LinearJoint("slot", to_part=actor, axis=b3d.Axis.Z, linear_range=(0, 50))
    n = _auto_n_samples(j, (0.0, 50.0), layer_mm=0.2)
    assert n == 200  # 50 / 0.25 = 200; the cap


def test_auto_n_samples_linear_short_path_clamps_to_minimum():
    """Short paths still get >=8 samples."""
    actor = box(1, 1, 1)
    j = b3d.LinearJoint("slot", to_part=actor, axis=b3d.Axis.Z, linear_range=(0, 0.5))
    n = _auto_n_samples(j, (0.0, 0.5), layer_mm=0.2)
    assert n == 8


def test_auto_n_samples_revolute_uses_one_degree_intervals():
    """Revolute 45° span → 45 samples (one per degree, between 8 and 200)."""
    actor = box(1, 1, 1)
    j = b3d.RevoluteJoint("hinge", to_part=actor, axis=b3d.Axis.Z,
                          angular_range=(0.0, 45.0))
    n = _auto_n_samples(j, (0.0, 45.0), layer_mm=0.2)
    assert n == 45


def test_joint_sweep_explicit_n_samples_still_overrides():
    """Explicit n_samples in spec wins over the auto-derived default."""
    actor = box(5, 5, 5)
    j = b3d.LinearJoint("slot", to_part=actor, axis=b3d.Axis.Z,
                        linear_range=(0, 50))
    res = joint_sweep({
        "kind": "joint_sweep", "label": "explicit", "severity": "blocker",
        "joint": j, "param_range": (0.0, 50.0),
        "n_samples": 5,
        "actor": actor, "against": [], "max_overlap_mm3": 1.0,
    })
    assert res.evidence["n_samples"] == 5
