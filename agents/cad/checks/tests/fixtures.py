"""Synthetic geometry helpers — no project model imports.

Each helper returns simple build123d Parts so static / swept /
printability tests can construct scenes without rebuilding a whole
project's model.py.
"""
from __future__ import annotations

import build123d as b3d


def box(x: float, y: float, z: float, center: tuple[float, float, float] = (0, 0, 0)) -> b3d.Part:
    """Centered box at the given center."""
    p = b3d.Part() + b3d.Box(x, y, z)
    return p.moved(b3d.Pos(*center))


_PEG_NOMINAL_XY: tuple[float, float] = (40.0, 40.0)  # fixed peg size; only pocket_xy varies


def boxed_pocket(pocket_xy: tuple[float, float] = (40, 40),
                 pocket_z: float = 4.0, wall: float = 2.0) -> tuple[b3d.Part, b3d.Part]:
    """Returns (body, peg).

    Body has a centered rectangular pocket of size *pocket_xy* × pocket_z, open
    on +Z.  The peg is always 40 × 40 × pocket_z so that varying pocket_xy
    changes the clearance between peg and pocket walls (e.g. pocket_xy=(40.4,
    40.4) gives 0.2 mm per side of clearance).
    """
    px, py = pocket_xy
    body_outer = box(px + 2 * wall, py + 2 * wall, pocket_z + wall, center=(0, 0, 0))
    pocket = box(px, py, pocket_z, center=(0, 0, wall / 2))  # opens up
    body = body_outer - pocket
    # Peg is fixed at the nominal 40×40 footprint so clearance = (pocket_xy - 40)/2 per side.
    peg_x, peg_y = _PEG_NOMINAL_XY
    peg = box(peg_x, peg_y, pocket_z, center=(0, 0, pocket_z))
    return body, peg


def two_boxes_with_gap(gap_mm: float) -> tuple[b3d.Part, b3d.Part]:
    """Two 10×10×10 boxes separated by gap_mm along X."""
    a = box(10, 10, 10, center=(-5 - gap_mm / 2, 0, 0))
    b = box(10, 10, 10, center=( 5 + gap_mm / 2, 0, 0))
    return a, b


def two_boxes_with_overlap(overlap_mm: float) -> tuple[b3d.Part, b3d.Part]:
    """Two 10×10×10 boxes overlapping by overlap_mm along X."""
    a = box(10, 10, 10, center=(-5 + overlap_mm / 2, 0, 0))
    b = box(10, 10, 10, center=( 5 - overlap_mm / 2, 0, 0))
    return a, b
