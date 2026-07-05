"""Deterministic intent-binding lint.

`intent_joints_bound` is the only check in this module today. It verifies
that an assembly Step's declared motion is anchored in geometry as a
build123d Joint, and that the joint's axis matches the motion direction.

Failure modes
-------------
- joint is None but motion is non-zero  → warn ("no joint anchor")
- joint not in actor.joints dict        → blocker ("not attached")
- joint axis doesn't match motion       → blocker ("axis mismatch")

These checks are cheap (a few vector dots, no booleans) and run in the
assembly phase before swept checks; a failing intent check shortcuts
the more expensive geometry probes.
"""
from __future__ import annotations

import math

import build123d as b3d

from agents.cad.checks.types import CheckResult, CheckSpec

# Acceptable angular drift between intent motion axis and declared joint
# axis. 1° = cos(1°) ≈ 0.99985. Sub-degree alignment is normal for
# floating-point construction; a degree of tolerance covers it without
# admitting genuinely-misoriented intent.
_AXIS_DOT_THRESHOLD = math.cos(math.radians(1.0))


def _normalize(v: tuple[float, float, float]) -> tuple[float, float, float] | None:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if n == 0:
        return None
    return (v[0] / n, v[1] / n, v[2] / n)


def intent_joints_bound(spec: CheckSpec) -> CheckResult:
    """Verify intent declared in `motion` is anchored as a Joint on `actor`."""
    if spec.get("kind") != "intent_joints_bound":
        raise KeyError(
            f"expected kind=intent_joints_bound, got {spec.get('kind')!r}"
        )

    actor: b3d.Part = spec["actor"]
    motion: tuple[float, float, float] = tuple(spec["motion"])
    joint = spec.get("joint")
    severity = spec.get("severity", "blocker")

    motion_dir = _normalize(motion)

    def _result(passed: bool, reason: str, **extra) -> CheckResult:
        return CheckResult(
            label=spec["label"], kind="intent_joints_bound", severity=severity,
            passed=passed,
            evidence={"reason": reason, **extra},
            threshold=None,
        )

    if joint is None:
        if motion_dir is None:
            return _result(True, "zero motion — nothing to anchor")
        return _result(False, "motion declared with no joint anchor")

    actor_joints = getattr(actor, "joints", {}) or {}
    if joint not in actor_joints.values():
        return _result(False, "joint not attached to actor",
                       joint_name=getattr(joint, "label", str(joint)))

    if motion_dir is None:
        # Joint present but motion is zero — accept; no axis to check.
        return _result(True, "zero motion — joint present")

    if isinstance(joint, b3d.LinearJoint):
        ax = joint.relative_axis.direction
    elif isinstance(joint, b3d.RevoluteJoint):
        ax = joint.relative_axis.direction
    else:
        return _result(False, f"unsupported joint kind: {type(joint).__name__}")

    ax_n = _normalize((ax.X, ax.Y, ax.Z))
    if ax_n is None:
        return _result(False, "joint axis has zero length")
    dot = abs(ax_n[0] * motion_dir[0] + ax_n[1] * motion_dir[1] + ax_n[2] * motion_dir[2])
    if dot < _AXIS_DOT_THRESHOLD:
        return _result(False, "axis mismatch", axis_dot=round(dot, 4))

    return _result(True, "joint axis matches motion", axis_dot=round(dot, 4))
