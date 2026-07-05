"""Tests for shared.stl_loading."""
from __future__ import annotations

import math

import build123d as b3d

from shared.stl_loading import load_stl_as_part


def test_round_trip_cube_volume(tmp_path):
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    stl = tmp_path / "cube.stl"
    b3d.export_stl(cube, str(stl))
    loaded = load_stl_as_part(stl)
    # OCCT tessellation introduces noise; tolerate 5 %.
    assert math.isclose(float(loaded.volume), 1000.0, rel_tol=0.05)


def test_boolean_with_solid_does_not_segfault(tmp_path):
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    stl = tmp_path / "cube.stl"
    b3d.export_stl(cube, str(stl))
    loaded = load_stl_as_part(stl)
    other = b3d.Part() + b3d.Box(5, 5, 5)
    # Must not crash:
    union = loaded + other
    inter = loaded & other
    assert union.volume > 0
    assert inter.volume > 0


def test_two_runs_produce_same_volume(tmp_path):
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    stl = tmp_path / "cube.stl"
    b3d.export_stl(cube, str(stl))
    v1 = float(load_stl_as_part(stl).volume)
    v2 = float(load_stl_as_part(stl).volume)
    assert v1 == v2
