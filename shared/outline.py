"""Board outline geometry helpers.

DXF is written as a minimal R12 ASCII file containing four LINE
entities (sharp rectangles) or four LINE + four ARC entities (rounded
rectangles). This avoids pulling in `ezdxf` for what amounts to a
handful of geometry entries. If more complex outlines become a
requirement, swap to ezdxf.
"""

from __future__ import annotations

import re
from pathlib import Path


Point = tuple[float, float]
BBox = tuple[Point, Point]


def default_rect_outline(width_mm: float, height_mm: float) -> list[Point]:
    """Return CCW corners of a rectangle centered at the origin."""
    w, h = width_mm / 2, height_mm / 2
    return [(-w, -h), (w, -h), (w, h), (-w, h)]


def write_rect_dxf(
    path: Path,
    *,
    width_mm: float,
    height_mm: float,
    corner_radius_mm: float = 0.0,
) -> None:
    """Write a minimal DXF R12 file representing a centered rectangle.

    ``corner_radius_mm = 0`` (default) → four LINE entities at sharp
    corners. ``corner_radius_mm > 0`` → four LINEs (between arc endpoints)
    plus four ARC entities at the corners. Radius is clamped to half
    the shorter side (mirrors ``agents/pcb/kicad.py:add_rect_outline``).
    """
    w, h = width_mm / 2, height_mm / 2
    r = max(0.0, min(corner_radius_mm, min(w, h)))

    if r == 0.0:
        # Sharp rectangle — four LINE entities.
        segments: list[tuple[Point, Point]] = [
            ((-w, -h), (w, -h)),
            ((w, -h), (w, h)),
            ((w, h), (-w, h)),
            ((-w, h), (-w, -h)),
        ]
        arcs: list[tuple[Point, float, float, float]] = []
    else:
        # Rounded rectangle:
        # - four straight segments between corner-arc endpoints
        # - four 90° arcs at the corners
        # Edge segments (bottom, right, top, left):
        segments = [
            ((-w + r, -h), (w - r, -h)),      # bottom edge
            ((w, -h + r), (w, h - r)),        # right edge
            ((w - r, h), (-w + r, h)),        # top edge
            ((-w, h - r), (-w, -h + r)),      # left edge
        ]
        # Corner arcs: (center_x, center_y, start_angle_deg, end_angle_deg).
        # DXF R12 ARC convention: start_angle and end_angle measured
        # counter-clockwise from +X. The drawing convention here matches
        # agents/pcb/kicad.py:add_rect_outline so the DXF and the
        # .kicad_pcb describe the same geometry.
        arcs = [
            (-w + r, -h + r, 180.0, 270.0),  # bottom-left
            ( w - r, -h + r, 270.0, 360.0),  # bottom-right
            ( w - r,  h - r,   0.0,  90.0),  # top-right
            (-w + r,  h - r,  90.0, 180.0),  # top-left
        ]

    body_parts: list[str] = []
    for (x1, y1), (x2, y2) in segments:
        body_parts.append(
            "0\nLINE\n"
            "8\nEdge.Cuts\n"
            f"10\n{x1}\n20\n{y1}\n30\n0.0\n"
            f"11\n{x2}\n21\n{y2}\n31\n0.0\n"
        )
    for (cx, cy, start_deg, end_deg) in arcs:
        body_parts.append(
            "0\nARC\n"
            "8\nEdge.Cuts\n"
            f"10\n{cx}\n20\n{cy}\n30\n0.0\n"
            f"40\n{r}\n"
            f"50\n{start_deg}\n51\n{end_deg}\n"
        )

    body = (
        "0\nSECTION\n2\nENTITIES\n"
        + "".join(body_parts)
        + "0\nENDSEC\n0\nEOF\n"
    )
    path.write_text(body)


_NUM = re.compile(r"^\s*-?\d+(?:\.\d+)?\s*$")


def read_outline_bbox(path: Path) -> BBox:
    """Parse a DXF and return ((min_x,min_y),(max_x,max_y)) of all LINE endpoints.

    Tolerates the minimal-DXF format produced by `write_rect_dxf` and DXFs
    written by `kicad-cli pcb export dxf` — we only look at group codes
    10/20 (start) and 11/21 (end) within LINE entities."""
    text = path.read_text().splitlines()
    xs: list[float] = []
    ys: list[float] = []
    in_line = False
    i = 0
    while i < len(text):
        line = text[i].strip()
        nxt = text[i + 1].strip() if i + 1 < len(text) else ""
        if line == "0" and nxt == "LINE":
            in_line = True
            i += 2
            continue
        if line == "0" and in_line:
            in_line = False
        if in_line and line in {"10", "11"} and i + 1 < len(text):
            v = text[i + 1].strip()
            if _NUM.match(v):
                xs.append(float(v))
            i += 2
            continue
        if in_line and line in {"20", "21"} and i + 1 < len(text):
            v = text[i + 1].strip()
            if _NUM.match(v):
                ys.append(float(v))
            i += 2
            continue
        i += 1
    if not xs or not ys:
        raise ValueError(f"no LINE endpoints found in DXF at {path}")
    return ((min(xs), min(ys)), (max(xs), max(ys)))
