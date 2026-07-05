from __future__ import annotations

import math

import build123d as b3d
import pytest

from agents.cad.checks.intent import intent_joints_bound
from agents.cad.checks.tests.fixtures import box


def _actor_with_linear_joint(axis: b3d.Axis):
    actor = box(5, 5, 5)
    j = b3d.LinearJoint("slot", to_part=actor, axis=axis, linear_range=(0, 10))
    return actor, j


def test_intent_lint_passes_when_joint_axis_matches_motion():
    actor, j = _actor_with_linear_joint(b3d.Axis.Z)
    res = intent_joints_bound({
        "kind": "intent_joints_bound",
        "label": "z_insert_bound",
        "severity": "blocker",
        "actor": actor,
        "joint": j,
        "motion": (0.0, 0.0, 10.0),
    })
    assert res.passed is True
    assert res.evidence["axis_dot"] == pytest.approx(1.0, abs=1e-4)


def test_intent_lint_fails_when_joint_axis_disagrees_with_motion():
    actor, j = _actor_with_linear_joint(b3d.Axis.X)
    res = intent_joints_bound({
        "kind": "intent_joints_bound",
        "label": "z_insert_with_x_joint",
        "severity": "blocker",
        "actor": actor,
        "joint": j,
        "motion": (0.0, 0.0, 10.0),
    })
    assert res.passed is False
    assert "axis mismatch" in res.evidence["reason"]


def test_intent_lint_warns_when_motion_declared_without_joint():
    """No joint attached — emit a warn. Intent lives in prose, not geometry."""
    actor = box(5, 5, 5)
    res = intent_joints_bound({
        "kind": "intent_joints_bound",
        "label": "naked_motion",
        "severity": "warn",
        "actor": actor,
        "joint": None,
        "motion": (0.0, 0.0, 10.0),
    })
    assert res.passed is False
    assert res.severity == "warn"
    assert "no joint anchor" in res.evidence["reason"]


def test_intent_lint_fails_when_joint_not_in_actor_joints_dict():
    """The joint instance must live in actor.joints — protects against
    a hand-rolled joint that wasn't actually attached.
    """
    actor1, j = _actor_with_linear_joint(b3d.Axis.Z)
    other = box(5, 5, 5)
    res = intent_joints_bound({
        "kind": "intent_joints_bound",
        "label": "orphan_joint",
        "severity": "blocker",
        "actor": other,
        "joint": j,
        "motion": (0.0, 0.0, 10.0),
    })
    assert res.passed is False
    assert "not attached" in res.evidence["reason"]
