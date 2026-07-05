"""Tests for shared.outline.write_rect_dxf rounded-corner support."""
from __future__ import annotations

import re
from pathlib import Path

from shared.outline import write_rect_dxf, read_outline_bbox


def _count_entities(dxf_text: str, entity: str) -> int:
    """Count occurrences of `0\\n<entity>` in the DXF body."""
    return len(re.findall(rf"\b0\n{re.escape(entity)}\n", dxf_text))


def _parse_arc_centers(dxf_text: str) -> list[tuple[float, float, float]]:
    """Return [(cx, cy, radius), ...] for every ARC entity in the file.

    Group codes per DXF R12:
      10 → cx, 20 → cy, 40 → radius.
    """
    out: list[tuple[float, float, float]] = []
    blocks = dxf_text.split("0\nARC\n")[1:]
    for blk in blocks:
        # Each ARC block ends at the next "0\n..." marker. We just need
        # the first cx/cy/radius hit; ignore start/end angles for the
        # centre/radius assertion.
        cx = cy = r = None
        lines = blk.splitlines()
        i = 0
        while i < len(lines) - 1:
            code = lines[i].strip()
            val = lines[i + 1].strip()
            if code == "10" and cx is None:
                cx = float(val)
            elif code == "20" and cy is None:
                cy = float(val)
            elif code == "40" and r is None:
                r = float(val)
            elif code == "0":
                break
            i += 2
        if cx is not None and cy is not None and r is not None:
            out.append((cx, cy, r))
    return out


def test_sharp_rect_writes_four_lines_no_arcs(tmp_path):
    p = tmp_path / "sharp.dxf"
    write_rect_dxf(p, width_mm=50.0, height_mm=50.0)
    text = p.read_text()
    assert _count_entities(text, "LINE") == 4
    assert _count_entities(text, "ARC") == 0


def test_sharp_rect_zero_radius_matches_legacy_geometry(tmp_path):
    p = tmp_path / "sharp.dxf"
    write_rect_dxf(p, width_mm=50.0, height_mm=50.0, corner_radius_mm=0.0)
    bbox = read_outline_bbox(p)
    assert bbox == ((-25.0, -25.0), (25.0, 25.0))


def test_rounded_rect_writes_four_lines_and_four_arcs(tmp_path):
    p = tmp_path / "rounded.dxf"
    write_rect_dxf(p, width_mm=50.0, height_mm=50.0, corner_radius_mm=4.0)
    text = p.read_text()
    assert _count_entities(text, "LINE") == 4
    assert _count_entities(text, "ARC") == 4


def test_rounded_rect_arc_centers_are_at_inset_corners(tmp_path):
    p = tmp_path / "rounded.dxf"
    write_rect_dxf(p, width_mm=50.0, height_mm=50.0, corner_radius_mm=4.0)
    arcs = _parse_arc_centers(p.read_text())
    # Four arc centres should be at the inset corners (±21, ±21) on a
    # 50×50 board with r=4: half-side = 25, centre = ±(25-4) = ±21.
    centres = {(cx, cy) for cx, cy, _r in arcs}
    assert centres == {(-21.0, -21.0), (21.0, -21.0), (21.0, 21.0), (-21.0, 21.0)}
    # All arcs share the same radius.
    radii = {r for _cx, _cy, r in arcs}
    assert radii == {4.0}


def test_rounded_rect_lines_connect_arc_endpoints(tmp_path):
    """Straight edges should run between the arc endpoints, not full corners."""
    p = tmp_path / "rounded.dxf"
    write_rect_dxf(p, width_mm=50.0, height_mm=50.0, corner_radius_mm=4.0)
    bbox = read_outline_bbox(p)
    # LINE endpoints span (±21, ±25) and (±25, ±21) since corners are arcs.
    assert bbox == ((-25.0, -25.0), (25.0, 25.0))


def test_radius_clamped_to_half_min_side(tmp_path):
    """Excessive corner_radius_mm is clamped to half the shorter side."""
    p = tmp_path / "clamped.dxf"
    # 50×30 board, request r=20 → clamped to 15 (= 30/2).
    write_rect_dxf(p, width_mm=50.0, height_mm=30.0, corner_radius_mm=20.0)
    arcs = _parse_arc_centers(p.read_text())
    radii = {r for _cx, _cy, r in arcs}
    assert radii == {15.0}


def test_rectangular_board_rounded(tmp_path):
    """Non-square boards get arcs at the correctly inset corners."""
    p = tmp_path / "wide.dxf"
    # 60 wide × 40 tall, r=3 → arc centres at (±(30-3), ±(20-3)) = (±27, ±17).
    write_rect_dxf(p, width_mm=60.0, height_mm=40.0, corner_radius_mm=3.0)
    arcs = _parse_arc_centers(p.read_text())
    centres = {(cx, cy) for cx, cy, _r in arcs}
    assert centres == {(-27.0, -17.0), (27.0, -17.0), (27.0, 17.0), (-27.0, 17.0)}
