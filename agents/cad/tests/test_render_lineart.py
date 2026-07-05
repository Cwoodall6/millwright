"""Smoke tests for the dimensioned line-art sheet (preview.png).

Contract: `render_lineart` writes a 2×2 sheet — FRONT/RIGHT/TOP true-scale
wireframes with extent dimension lines and hole-Ø callouts, plus a
hidden-line ISO. No f3d dependency; matplotlib only. Annotations are
best-effort: a shape whose feature extraction fails must still produce
the bare wireframe sheet.
"""
from __future__ import annotations

from pathlib import Path


def _dim_pixels(png_path: Path, *, quadrant: str | None = None) -> int:
    """Count dimension-line-colored (steel blue) pixels, optionally in one quadrant."""
    import numpy as np
    from PIL import Image

    with Image.open(png_path) as img:
        a = np.asarray(img.convert("RGB")).astype(int)
    if quadrant == "bottom-right":  # ISO tile lives in axes[1][1]
        h, w = a.shape[:2]
        a = a[h // 2:, w // 2:]
    # _DIM_COLOR "#1a6fb5" = (26, 111, 181), antialiased — match loosely.
    target = np.array([26, 111, 181])
    return int((np.abs(a - target).sum(axis=2) < 120).sum())


def test_render_lineart_writes_sheet_with_dimensions(tmp_path: Path):
    import build123d as b3d

    from agents.cad.render import render_lineart

    shape = b3d.Box(30, 20, 10) - b3d.Cylinder(radius=2.25, height=30)
    out = tmp_path / "preview.png"
    render_lineart(shape, out)
    assert out.exists() and out.stat().st_size > 10_000
    # Dimension lines + hole callout must actually be drawn.
    assert _dim_pixels(out) > 200
    # The ISO view (bottom-right quadrant) carries overall W/D/H dims.
    assert _dim_pixels(out, quadrant="bottom-right") > 100


def test_render_lineart_plain_solid_no_holes(tmp_path: Path):
    import build123d as b3d

    from agents.cad.render import render_lineart

    out = tmp_path / "cube.png"
    render_lineart(b3d.Box(5, 5, 5), out)
    assert out.exists() and out.stat().st_size > 10_000
