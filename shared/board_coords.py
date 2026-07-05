"""Board coordinate-system translation between manifest contracts and KiCad.

The manifest contract (``Contract.mounting_holes``, future ``Contract.connectors``)
uses **corner-origin** coordinates: ``(0, 0)`` is the bottom-left corner of
the board, ``(board_w_mm, board_h_mm)`` is the top-right. This matches the
human-readable convention used in mechanical drawings.

The KiCad ``.kicad_pcb`` we generate uses **center-origin** coordinates:
``(0, 0)`` is the centroid of the board outline, which spans
``(-board_w_mm/2 .. +board_w_mm/2, -board_h_mm/2 .. +board_h_mm/2)``. This
matches what ``agents.pcb.kicad.add_rect_outline`` writes.

Anything that consumes the manifest and writes to the .kicad_pcb must
translate first.
"""
from __future__ import annotations


def manifest_to_board(
    xy_mm: tuple[float, float],
    board_w_mm: float,
    board_h_mm: float,
) -> tuple[float, float]:
    """Translate ``(x, y)`` from manifest corner-origin to KiCad center-origin."""
    return (xy_mm[0] - board_w_mm / 2.0, xy_mm[1] - board_h_mm / 2.0)


def assert_inside_outline(
    xy_mm: tuple[float, float],
    board_w_mm: float,
    board_h_mm: float,
    margin_mm: float = 0.0,
) -> None:
    """Raise ``ValueError`` if ``(x, y)`` (in KiCad center-origin coords) plus
    a circular ``margin_mm`` would fall outside the centered outline.

    The outline is treated as a rectangle ``[-w/2, +w/2] x [-h/2, +h/2]``;
    rounded-corner geometry is ignored (margin handling near corners is
    conservative-pessimistic, which is fine for a sanity check).
    """
    x, y = xy_mm
    half_w = board_w_mm / 2.0
    half_h = board_h_mm / 2.0
    if (
        x - margin_mm < -half_w
        or x + margin_mm > half_w
        or y - margin_mm < -half_h
        or y + margin_mm > half_h
    ):
        raise ValueError(
            f"point ({x}, {y}) with margin {margin_mm} mm falls outside "
            f"the centered outline ({board_w_mm} x {board_h_mm} mm)"
        )
