"""Unit tests for the min_wall ray-cast check."""
from __future__ import annotations

import time

import build123d as b3d
import pytest

from agents.cad.checks.wall import min_wall


def test_solid_box_passes():
    res = min_wall({"part": b3d.Box(20, 20, 20), "min_mm": 1.6})
    assert res.passed is True
    assert res.evidence["n_confirmed"] == 0


def test_thin_wall_flagged_near_the_wall():
    # Open-top box, 0.8 mm side walls, 2 mm floor; min 1.2 → side walls fail.
    outer = b3d.Box(30, 30, 15)
    cavity = b3d.Pos(0, 0, 2) * b3d.Box(28.4, 28.4, 15)
    res = min_wall({"part": outer - cavity, "min_mm": 1.2})
    assert res.passed is False
    assert res.evidence["n_confirmed"] >= 2
    worst = res.evidence["worst"][0]
    assert worst["thickness_mm"] < 1.2
    # Worst spots sit on the 0.8 mm side walls (|x| or |y| near 15).
    x, y, _ = worst["point_mm"]
    assert max(abs(x), abs(y)) > 13.0


def test_adequate_walls_pass():
    outer = b3d.Box(30, 30, 15)
    cavity = b3d.Pos(0, 0, 2) * b3d.Box(26, 26, 15)  # 2 mm walls
    res = min_wall({"part": outer - cavity, "min_mm": 1.6})
    assert res.passed is True


def test_sample_budget_keeps_runtime_bounded():
    # Many faces: a box with a grid of holes.
    part = b3d.Box(60, 60, 5)
    for x in (-20, 0, 20):
        for y in (-20, 0, 20):
            part -= b3d.Pos(x, y, 0) * b3d.Cylinder(3, 10)
    t0 = time.monotonic()
    res = min_wall({"part": part, "min_mm": 1.6, "max_samples": 400})
    elapsed = time.monotonic() - t0
    assert elapsed < 5.0, f"min_wall took {elapsed:.1f}s"
    assert res.evidence["n_samples"] > 0


def test_severity_defaults_to_warn():
    res = min_wall({"part": b3d.Box(5, 5, 5), "min_mm": 1.6})
    assert res.severity == "warn"
