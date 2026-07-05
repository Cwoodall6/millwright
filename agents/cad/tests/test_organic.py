"""Tests for agents/cad/organic.py — pure-build123d organic helpers."""
from __future__ import annotations

import build123d as b3d

from agents.cad.organic import (
    control_grid_surface,
    ridge_blend,
    swept_skin,
)


def test_ridge_blend_returns_face():
    a = b3d.Circle(5.0).wire()
    b = b3d.Circle(5.0).wire().moved(b3d.Location((0, 0, 10)))
    face = ridge_blend(a, b)
    assert isinstance(face, b3d.Face)
    assert face.area > 0


def test_swept_skin_returns_solid():
    rail = b3d.Polyline((0, 0, 0), (0, 0, 10), (5, 0, 20)).wire()
    sections = [
        b3d.Circle(3.0).wire(),
        b3d.Circle(2.0).wire().moved(b3d.Location((0, 0, 10))),
        b3d.Circle(1.0).wire().moved(b3d.Location((5, 0, 20))),
    ]
    solid = swept_skin(rail, sections)
    assert isinstance(solid, b3d.Solid)
    assert solid.volume > 0


def test_control_grid_surface_returns_face():
    grid = [
        [b3d.Vector(x, y, (x + y) * 0.1) for x in range(4)]
        for y in range(4)
    ]
    face = control_grid_surface(grid)
    assert isinstance(face, b3d.Face)
    assert face.area > 0
