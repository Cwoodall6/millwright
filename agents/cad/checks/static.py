"""Static (final-position) check predicates.

Each predicate takes a CheckSpec dict and returns a CheckResult. They
read `kind` from the dict and raise KeyError if it doesn't match the
function's expected kind — the runner wraps such errors as harness
errors.
"""
from __future__ import annotations

from OCP.BRepExtrema import BRepExtrema_DistShapeShape

import build123d as b3d

from agents.cad.checks.types import CheckResult, CheckSpec


def _round_evidence(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, float):
            out[k] = round(v, 3)
        else:
            out[k] = v
    return out


def _require_kind(spec: CheckSpec, expected: str) -> None:
    if spec.get("kind") != expected:
        raise KeyError(f"expected kind={expected!r}, got {spec.get('kind')!r}")


def _occt_min_distance(a: b3d.Part, b: b3d.Part) -> float:
    """Return the minimum distance between two build123d Parts via OCCT."""
    ext = BRepExtrema_DistShapeShape(a.wrapped, b.wrapped)
    ext.Perform()
    return float(ext.Value())


def min_distance(spec: CheckSpec) -> CheckResult:
    """Assert that the minimum gap between shapes `a` and `b` is >= `gap_mm`."""
    _require_kind(spec, "min_distance")
    a, b, gap_mm = spec["a"], spec["b"], float(spec["gap_mm"])
    actual = _occt_min_distance(a, b)
    return CheckResult(
        label=spec["label"],
        kind="min_distance",
        severity=spec["severity"],
        passed=actual >= gap_mm,
        evidence=_round_evidence({"actual_mm": actual, "required_mm": gap_mm}),
        threshold=gap_mm,
    )


def overlap_volume(spec: CheckSpec) -> CheckResult:
    """Assert that the volumetric intersection of `a` and `b` is <= `max_mm3`."""
    _require_kind(spec, "overlap_volume")
    a, b, max_mm3 = spec["a"], spec["b"], float(spec["max_mm3"])
    inter = a & b
    # OCCT boolean intersection may return a Part with zero volume (not None)
    # when shapes merely touch rather than overlap.
    actual = float(inter.volume) if inter is not None else 0.0
    return CheckResult(
        label=spec["label"],
        kind="overlap_volume",
        severity=spec["severity"],
        passed=actual <= max_mm3,
        evidence=_round_evidence({"actual_mm3": actual, "max_mm3": max_mm3}),
        threshold=max_mm3,
    )


def clearance_shell(spec: CheckSpec) -> CheckResult:
    """Assert that `part` has at least `gap_mm` of clearance to `around` on all sides.

    Uses the OCCT minimum-distance measure between the two shapes. This is
    equivalent to asking: is the nearest point on `around` at least `gap_mm`
    away from every point on `part`? For convex pocket-in-body geometries this
    is both correct and deterministic, and avoids the fragility of OCCT shape
    offsetting on small tolerances.
    """
    _require_kind(spec, "clearance_shell")
    part = spec["part"]
    around = spec["around"]
    gap_mm = float(spec["gap_mm"])

    min_gap = _occt_min_distance(part, around)
    passed = min_gap >= gap_mm

    return CheckResult(
        label=spec["label"],
        kind="clearance_shell",
        severity=spec["severity"],
        passed=passed,
        evidence=_round_evidence({"min_gap_mm": min_gap, "required_mm": gap_mm}),
        threshold=gap_mm,
    )
