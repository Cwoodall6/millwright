"""Printability predicates — operate on the part's faces in build123d.

All predicates take the part and print_orientation via spec keys that
start with `_` (private to the runner ↔ predicate boundary). The runner
copies these onto each spec from the parent PrintSpec before dispatch.

`print_orientation` is the gravity-down vector (build direction is the
opposite). An overhang's "angle from vertical" is the angle between
the face normal and the horizontal plane perpendicular to gravity.
A face whose normal points *opposite* the print direction (i.e. faces
downward toward the build plate) is a candidate overhang. The max
overhang angle from vertical is the largest such angle.
"""
from __future__ import annotations

import math

import build123d as b3d

from agents.cad.checks.types import CheckResult, CheckSpec


def _round(d: dict) -> dict:
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()}


def _gravity(spec: CheckSpec) -> b3d.Vector:
    g = spec["_print_orientation"]
    return b3d.Vector(*g).normalized()


def overhang_angles(spec: CheckSpec) -> CheckResult:
    if spec.get("kind") != "overhang_angles":
        raise KeyError(f"expected overhang_angles, got {spec.get('kind')!r}")
    part = spec["_part"]
    max_deg = float(spec["max_deg"])
    g = _gravity(spec)

    # The model is printed with `g` pointing toward the build plate. Faces
    # whose centroids sit at the global "bottom" along -g are touching the
    # bed; they're supported by the plate, not overhangs. Use a 0.5 mm
    # tolerance (a generous 2-3 layer heights at 0.2 mm) so small numeric
    # drift in face centroids doesn't reclassify a bed-touching face.
    bed_tol_mm = 0.5
    bbox = part.bounding_box()
    # min along -g in part coords. -g.X*bbox.min + -g.Y*bbox.min + ...; for
    # the typical g=(0,0,-1) this reduces to part_bbox.min.Z.
    min_along_build = min(
        b3d.Vector(p).dot(-g) for p in (
            (bbox.min.X, bbox.min.Y, bbox.min.Z),
            (bbox.max.X, bbox.min.Y, bbox.min.Z),
            (bbox.min.X, bbox.max.Y, bbox.min.Z),
            (bbox.max.X, bbox.max.Y, bbox.min.Z),
            (bbox.min.X, bbox.min.Y, bbox.max.Z),
            (bbox.max.X, bbox.min.Y, bbox.max.Z),
            (bbox.min.X, bbox.max.Y, bbox.max.Z),
            (bbox.max.X, bbox.max.Y, bbox.max.Z),
        )
    )

    # Flat ceilings narrower than the bridge limit are bridges, not
    # overhangs — bridge_spans governs them. Without this split, every
    # window/counterbore ceiling reads as a 90° overhang and no model
    # with a horizontal hole can pass a blocker-severity overhang check.
    bridge_mm = float(spec.get("_max_bridge_mm", 0.0))

    max_angle = 0.0
    for face in part.faces():
        n = face.normal_at().normalized()
        # angle between face normal and the upward build direction (-g)
        dot = -n.dot(g)              # +1 = face points up, -1 = points down
        if dot >= 0:                  # upward-facing face: not an overhang
            continue
        # Bed-touching downward face — supported by the plate, not overhanging.
        centroid = face.center()
        face_along_build = b3d.Vector(centroid.X, centroid.Y, centroid.Z).dot(-g)
        if face_along_build - min_along_build <= bed_tol_mm:
            continue
        # Near-horizontal ceiling within the bridge limit → bridge territory.
        if bridge_mm > 0 and dot < -0.996:        # within ~5° of flat
            fb = face.bounding_box()
            if max(fb.size.X, fb.size.Y, fb.size.Z) <= bridge_mm:
                continue
        # Face points downward; its angle from vertical is the angle
        # between (-n) and gravity. The largest such angle is the worst overhang.
        angle = math.degrees(math.acos(max(-1.0, min(1.0, -dot))))
        # `angle` 0 = horizontal ceiling (worst); 90 = vertical face.
        # convention: "angle from vertical" = 90 - angle.
        from_vertical = 90.0 - angle
        if from_vertical > max_angle:
            max_angle = from_vertical

    return CheckResult(
        label=spec["label"], kind="overhang_angles", severity=spec["severity"],
        passed=max_angle <= max_deg,
        evidence=_round({"max_angle_deg": max_angle, "limit_deg": max_deg}),
        threshold=max_deg,
    )


def bridge_spans(spec: CheckSpec) -> CheckResult:
    if spec.get("kind") != "bridge_spans":
        raise KeyError(f"expected bridge_spans, got {spec.get('kind')!r}")
    part = spec["_part"]
    max_mm = float(spec["max_mm"])
    g = _gravity(spec)

    # Bed-touching faces are supported by the plate, not bridges — same
    # exclusion as overhang_angles (a bracket's bed face is not a span).
    bed_tol_mm = 0.5
    pbox = part.bounding_box()
    min_along_build = min(
        b3d.Vector(p).dot(-g) for p in (
            (pbox.min.X, pbox.min.Y, pbox.min.Z),
            (pbox.max.X, pbox.min.Y, pbox.min.Z),
            (pbox.min.X, pbox.max.Y, pbox.min.Z),
            (pbox.max.X, pbox.max.Y, pbox.min.Z),
            (pbox.min.X, pbox.min.Y, pbox.max.Z),
            (pbox.max.X, pbox.min.Y, pbox.max.Z),
            (pbox.min.X, pbox.max.Y, pbox.max.Z),
            (pbox.max.X, pbox.max.Y, pbox.max.Z),
        )
    )

    max_span = 0.0
    for face in part.faces():
        n = face.normal_at().normalized()
        # A bridge is a downward-facing face that is approximately horizontal.
        if -n.dot(g) > -0.9:    # not facing directly down
            continue
        centroid = face.center()
        face_along_build = b3d.Vector(centroid.X, centroid.Y, centroid.Z).dot(-g)
        if face_along_build - min_along_build <= bed_tol_mm:
            continue
        bbox = face.bounding_box()
        # The bridge's span is the in-plane bounding box diagonal.
        # Use the larger of the X and Y extents (gravity along Z).
        span = max(bbox.size.X, bbox.size.Y)
        if span > max_span:
            max_span = span

    return CheckResult(
        label=spec["label"], kind="bridge_spans", severity=spec["severity"],
        passed=max_span <= max_mm,
        evidence=_round({"max_span_mm": max_span, "limit_mm": max_mm}),
        threshold=max_mm,
    )


def show_face_supports(spec: CheckSpec) -> CheckResult:
    if spec.get("kind") != "show_face_supports":
        raise KeyError(f"expected show_face_supports, got {spec.get('kind')!r}")
    show_faces = spec["_show_faces"] or []
    g = _gravity(spec)

    requiring_support: list[int] = []
    for i, face in enumerate(show_faces):
        n = face.normal_at().normalized()
        # A face is at risk of support contact if it faces downward.
        if -n.dot(g) < 0:
            requiring_support.append(i)

    return CheckResult(
        label=spec["label"], kind="show_face_supports", severity=spec["severity"],
        passed=len(requiring_support) == 0,
        evidence=_round({"requiring_support_idx": requiring_support,
                         "n_show_faces": len(show_faces)}),
        threshold=None,
    )
