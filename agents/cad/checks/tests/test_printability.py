from __future__ import annotations

import math

import build123d as b3d
import pytest

from agents.cad.checks.printability import (
    bridge_spans,
    overhang_angles,
    show_face_supports,
)


def _wedge(angle_deg: float) -> b3d.Part:
    """Right triangular prism whose hypotenuse makes `angle_deg` with vertical.

    The triangle lives in the XZ plane (extruded along Y).  The hypotenuse
    runs from the bottom-right corner (base, 0) up to the top-left corner
    (0, h), so its outward normal has a downward (-Z) component — making it
    a detectable overhang when print_orientation=(0,0,-1).

    Print orientation = (0,0,-1) (gravity down).
    """
    h = 10.0
    base = h * math.tan(math.radians(angle_deg))
    # Triangle in XZ plane, extruded along Y.
    with b3d.BuildPart() as ctx:
        with b3d.BuildSketch(b3d.Plane.XZ) as _sk:
            b3d.Polygon((0, h), (0, 0), (base, h))
        b3d.extrude(amount=10.0)
    return ctx.part


def test_overhang_angle_below_limit_passes():
    wedge = _wedge(40)
    res = overhang_angles({"kind": "overhang_angles", "label": "w",
                           "severity": "warn", "max_deg": 55.0,
                           "_part": wedge, "_print_orientation": (0, 0, -1)})
    assert res.passed is True
    assert res.evidence["max_angle_deg"] <= 55.0


def test_overhang_angle_excludes_bed_touching_face():
    # A simple cube printed with print_orientation=(0,0,-1) has a downward
    # bottom face whose centroid sits at the part's min-z. That face is on
    # the build plate, not an overhang, and must be excluded from the angle
    # computation.
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    res = overhang_angles({"kind": "overhang_angles", "label": "c",
                           "severity": "warn", "max_deg": 55.0,
                           "_part": cube, "_print_orientation": (0, 0, -1)})
    assert res.passed is True
    assert res.evidence["max_angle_deg"] == 0.0


def test_overhang_angle_above_limit_fails():
    wedge = _wedge(65)
    res = overhang_angles({"kind": "overhang_angles", "label": "w",
                           "severity": "warn", "max_deg": 55.0,
                           "_part": wedge, "_print_orientation": (0, 0, -1)})
    assert res.passed is False
    assert res.evidence["max_angle_deg"] > 55.0


def test_bridge_short_span_passes():
    # 6 mm horizontal bridge between two pillars, PETG max 8.
    pillars = (b3d.Part() + b3d.Box(2, 2, 10)).moved(b3d.Pos(-4, 0, 0)) \
            + (b3d.Part() + b3d.Box(2, 2, 10)).moved(b3d.Pos( 4, 0, 0))
    bridge = (b3d.Part() + b3d.Box(6, 2, 1)).moved(b3d.Pos(0, 0, 5.5))
    part = pillars + bridge
    res = bridge_spans({"kind": "bridge_spans", "label": "b",
                        "severity": "warn", "max_mm": 8.0,
                        "_part": part, "_print_orientation": (0, 0, -1)})
    assert res.passed is True


def test_bridge_long_span_fails():
    pillars = (b3d.Part() + b3d.Box(2, 2, 10)).moved(b3d.Pos(-7, 0, 0)) \
            + (b3d.Part() + b3d.Box(2, 2, 10)).moved(b3d.Pos( 7, 0, 0))
    bridge = (b3d.Part() + b3d.Box(12, 2, 1)).moved(b3d.Pos(0, 0, 5.5))
    part = pillars + bridge
    res = bridge_spans({"kind": "bridge_spans", "label": "b",
                        "severity": "warn", "max_mm": 8.0,
                        "_part": part, "_print_orientation": (0, 0, -1)})
    assert res.passed is False
    assert res.evidence["max_span_mm"] >= 12.0


def test_show_face_up_passes():
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    top = [f for f in cube.faces() if f.normal_at().Z > 0.5][0]
    res = show_face_supports({
        "kind": "show_face_supports", "label": "top", "severity": "blocker",
        "_part": cube, "_print_orientation": (0, 0, -1),
        "_show_faces": [top],
    })
    assert res.passed is True


def test_show_face_down_fails():
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    bottom = [f for f in cube.faces() if f.normal_at().Z < -0.5][0]
    res = show_face_supports({
        "kind": "show_face_supports", "label": "bot", "severity": "blocker",
        "_part": cube, "_print_orientation": (0, 0, -1),
        "_show_faces": [bottom],
    })
    assert res.passed is False
