"""Forensic regression test: snap-tab flex during PCB insertion.

Reproduces the dice case failure mode (projects/dice/cad/model.py
pre-fix used max_overlap_mm3 = 100.0 slack to absorb bbox-hull
over-conservatism on flex tabs). flex_parts annotation lets the
collision test ignore explicitly-declared deflecting features without
inflating the slack budget — so any real collision of comparable
volume remains visible.
"""
from __future__ import annotations

from agents.cad.checks.swept import linear_sweep
from agents.cad.checks.tests.fixtures import box


def _pcb_pocket_with_tabs():
    """4-tab snap pocket: floor + 4 inward-protruding tabs.

    Returns (floor, tab1, tab2, tab3, tab4, real_obstruction) so tests
    can mix-and-match obstacles in `against` and `flex_parts`.
    """
    floor = box(40, 40, 1, center=(0, 0, -0.5))
    # Tabs protrude inward from the four walls into the pocket interior.
    # Each tab is 2 mm × 2 mm × 1 mm — ~4 mm³ each; total 16 mm³ overlap
    # with a 38×38 PCB swept through the pocket.
    tab1 = box(2, 38, 1, center=( 19, 0, 1.5))   # +X wall
    tab2 = box(2, 38, 1, center=(-19, 0, 1.5))   # -X wall
    tab3 = box(38, 2, 1, center=(0,  19, 1.5))   # +Y wall
    tab4 = box(38, 2, 1, center=(0, -19, 1.5))   # -Y wall
    # A rigid rib at z=4 protruding 2 mm into the pocket — a *real*
    # obstruction that flex_parts must NOT mask.
    real_obstruction = box(10, 10, 1, center=(0, 0, 4.5))
    return floor, tab1, tab2, tab3, tab4, real_obstruction


def _pcb():
    return box(38, 38, 1, center=(0, 0, 2))


def test_flex_tabs_block_strict_sweep_without_annotation():
    """Without flex_parts, snap tabs trigger a blocker (the dice case
    pre-fix). max_overlap_mm3 = 1.0 keeps the slack budget honest."""
    floor, t1, t2, t3, t4, _real = _pcb_pocket_with_tabs()
    pcb = _pcb()
    res = linear_sweep({
        "kind": "linear_sweep", "label": "no_flex", "severity": "blocker",
        "actor": pcb, "motion": (0.0, 0.0, 20.0),
        "against": [floor, t1, t2, t3, t4],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is False
    assert res.evidence["actual_mm3"] > 1.0


def test_flex_parts_subtracts_deflecting_obstacles():
    """With tabs in flex_parts the sweep passes — they deflect during
    physical insertion and should not gate."""
    floor, t1, t2, t3, t4, _real = _pcb_pocket_with_tabs()
    pcb = _pcb()
    res = linear_sweep({
        "kind": "linear_sweep", "label": "flex_ok", "severity": "blocker",
        "actor": pcb, "motion": (0.0, 0.0, 20.0),
        "against": [floor, t1, t2, t3, t4],
        "_flex_parts": [t1, t2, t3, t4],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is True
    assert res.evidence["actual_mm3"] <= 1.0


def test_flex_parts_does_not_mask_real_obstruction():
    """Load-bearing: declaring flex tabs must not silence a rigid rib
    of comparable volume in the same swept path."""
    floor, t1, t2, t3, t4, rib = _pcb_pocket_with_tabs()
    pcb = _pcb()
    res = linear_sweep({
        "kind": "linear_sweep", "label": "real_blocker", "severity": "blocker",
        "actor": pcb, "motion": (0.0, 0.0, 20.0),
        "against": [floor, t1, t2, t3, t4, rib],
        "_flex_parts": [t1, t2, t3, t4],
        "max_overlap_mm3": 1.0,
    })
    assert res.passed is False
    assert res.evidence["actual_mm3"] > 1.0
