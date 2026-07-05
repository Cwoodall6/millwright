"""Unit tests for agents/cad/dimensioner.py.

Each test builds a small build123d shape, runs `extract_features`, and
asserts on the returned `Features`. The dimensioner must never raise:
any internal failure must surface as a warning string in
`features.warnings` with the offending feature dropped.
"""
from __future__ import annotations

import dataclasses

import build123d as b3d
import pytest

from agents.cad.dimensioner import (
    EMPTY_FEATURES,
    Features,
    FilletSummary,
    Hole,
    HoleSummary,
    extract_features,
)


def test_empty_features_constants():
    assert EMPTY_FEATURES.holes == ()
    assert EMPTY_FEATURES.fillets == ()
    assert EMPTY_FEATURES.holes_summary == ()
    assert EMPTY_FEATURES.fillets_summary == ()
    assert EMPTY_FEATURES.warnings == ()


def test_features_are_immutable():
    feats = extract_features(b3d.Box(10, 10, 10))
    assert isinstance(feats.holes, tuple)
    assert isinstance(feats.fillets, tuple)
    assert isinstance(feats.holes_summary, tuple)
    assert isinstance(feats.fillets_summary, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        feats.holes = ()  # type: ignore[misc]


def test_plain_box_has_no_features():
    feats = extract_features(b3d.Box(10, 10, 10))
    assert feats.holes == ()
    assert feats.fillets == ()
    assert feats.holes_summary == ()
    assert feats.fillets_summary == ()
    assert feats.warnings == ()


def test_single_hole_extracts_diameter_and_axis():
    box = b3d.Box(20, 20, 10)
    hole = b3d.Pos(0, 0, 0) * b3d.Cylinder(radius=1.5, height=12)
    shape = box - hole
    feats = extract_features(shape)
    assert len(feats.holes) == 1
    h = feats.holes[0]
    assert h.diameter_mm == pytest.approx(3.0, abs=0.01)
    # Cylinder is Z-aligned (default); axis must be unit-length along Z.
    ax, ay, az = h.axis
    assert abs(az) == pytest.approx(1.0, abs=0.01)
    assert abs(ax) < 0.01 and abs(ay) < 0.01


def test_four_identical_holes_dedup_into_one_summary():
    box = b3d.Box(20, 20, 10)
    holes_geom = (
        b3d.Pos(7, 7, 0)   * b3d.Cylinder(radius=1.5, height=12)
        + b3d.Pos(-7, 7, 0)  * b3d.Cylinder(radius=1.5, height=12)
        + b3d.Pos(7, -7, 0)  * b3d.Cylinder(radius=1.5, height=12)
        + b3d.Pos(-7, -7, 0) * b3d.Cylinder(radius=1.5, height=12)
    )
    shape = box - holes_geom
    feats = extract_features(shape)
    assert len(feats.holes) == 4
    assert feats.holes_summary == (HoleSummary(diameter_mm=3.0, count=4),)


def test_mixed_hole_sizes_summary_sorted_ascending():
    box = b3d.Box(40, 20, 10)
    shape = (
        box
        - b3d.Pos(-12, 0, 0) * b3d.Cylinder(radius=1.5, height=12)
        - b3d.Pos(-4,  0, 0) * b3d.Cylinder(radius=1.5, height=12)
        - b3d.Pos(12,  0, 0) * b3d.Cylinder(radius=2.5, height=12)
    )
    feats = extract_features(shape)
    assert feats.holes_summary == (
        HoleSummary(diameter_mm=3.0, count=2),
        HoleSummary(diameter_mm=5.0, count=1),
    )


def test_filleted_edges_extracted_into_summary():
    box = b3d.Box(20, 20, 10)
    # Fillet all 4 vertical edges with a 1.5 mm radius.
    vertical = box.edges().filter_by(b3d.Axis.Z)
    shape = b3d.fillet(vertical, radius=1.5)
    feats = extract_features(shape)
    assert len(feats.fillets_summary) == 1
    summary = feats.fillets_summary[0]
    assert summary.radius_mm == pytest.approx(1.5, abs=0.01)
    # build123d 0.10 typically yields 2 circular arc edges per filleted
    # vertical edge (top + bottom of the fillet surface), so we expect ~8
    # for 4 filleted vertical edges. Pin a robust lower bound + internal
    # consistency rather than the exact figure.
    assert summary.count >= 4
    assert len(feats.fillets) == summary.count


def test_large_radius_arc_skipped():
    # Subtract a half-cylinder with radius 30 mm — that exceeds
    # MAX_FILLET_RADIUS_MM (25.0) and must NOT show up as a fillet.
    box = b3d.Box(60, 60, 20)
    big = b3d.Pos(0, 0, 0) * b3d.Cylinder(radius=30, height=25)
    shape = box - big
    feats = extract_features(shape)
    # The large arc must be filtered. The shape may have small fillets at
    # other edges (it shouldn't, given the construction) — assert the
    # large radius is not present.
    for f in feats.fillets:
        assert f.radius_mm < 25.0
    for s in feats.fillets_summary:
        assert s.radius_mm < 25.0


def test_fillet_cylinders_not_counted_as_holes():
    """Filleted edges create partial-cylinder faces. Those must NOT show up
    as holes — only full-revolution cylindrical faces are real holes."""
    box = b3d.Box(20, 20, 10)
    vertical = box.edges().filter_by(b3d.Axis.Z)
    shape = b3d.fillet(vertical, radius=1.5)
    feats = extract_features(shape)
    assert feats.holes == ()
    assert feats.holes_summary == ()
    # Fillets themselves still detected (sanity).
    assert len(feats.fillets) > 0

def test_hole_rims_not_counted_as_fillets():
    """A through-hole's top and bottom rims are closed circular edges.
    They must NOT be reported as fillets."""
    box = b3d.Box(20, 20, 10)
    hole = b3d.Pos(0, 0, 0) * b3d.Cylinder(radius=1.5, height=12)
    shape = box - hole
    feats = extract_features(shape)
    # Real hole still detected.
    assert feats.holes_summary == (HoleSummary(diameter_mm=3.0, count=1),)
    # No fillets — the rim circles do not count.
    assert feats.fillets == ()
    assert feats.fillets_summary == ()
class _RaisingShape:
    """Shape stub: triggers the outermost dimensioner guard."""

    def faces(self):
        raise RuntimeError("synthetic faces failure")

    def edges(self):
        raise RuntimeError("synthetic edges failure")


def test_extract_features_swallows_outer_exception():
    feats = extract_features(_RaisingShape())
    assert feats.holes == ()
    assert feats.fillets == ()
    assert feats.holes_summary == ()
    assert feats.fillets_summary == ()
    # The outer guard fires when `_holes` returns its inner warning AND the
    # outer try/except wraps the whole call. Either way we must see at least
    # one warning describing the failure, never an empty `warnings`.
    assert len(feats.warnings) >= 1
    assert any("faces" in w or "failed" in w for w in feats.warnings)
