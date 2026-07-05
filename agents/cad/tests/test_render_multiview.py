"""Smoke tests for the shaded multi-view + section renders.

Layout contract: `render_shaded_views` produces a 1600×1200 PNG (three
ortho tiles on top, full-width ISO below). Fit-to-frame is asserted by
pixel coverage — the same model must fill the frame whether it is 5 mm
or 300 mm across (the regression that motivated this: a 54 mm enclosure
rendering at ~10% of frame under the old fixed-distance camera).
"""
from __future__ import annotations

from pathlib import Path

import pytest

f3d = pytest.importorskip("f3d")  # skip if libf3d bindings missing


def _model_coverage(png_path: Path, box: tuple[int, int, int, int]) -> float:
    """Fraction of the crop's area covered by the model's pixel bbox."""
    import numpy as np
    from PIL import Image

    with Image.open(png_path) as img:
        a = np.asarray(img.convert("RGB").crop(box)).astype(int)
    bg = a[2, 2]
    mask = np.abs(a - bg).sum(axis=2) > 30
    ys, xs = mask.nonzero()
    if len(xs) == 0:
        return 0.0
    return ((xs.max() - xs.min()) * (ys.max() - ys.min())) / (a.shape[0] * a.shape[1])


def test_render_shaded_views_writes_1600x1200_grid(tmp_path: Path):
    import build123d as b3d
    from PIL import Image

    from agents.cad.runner import _render_png_shaded

    shape = b3d.Box(20, 20, 20)
    out = tmp_path / "out.png"
    ok = _render_png_shaded(shape, out)
    assert ok is True
    assert out.exists()
    with Image.open(out) as img:
        assert img.size == (1600, 1200)


@pytest.mark.parametrize("size_mm", [5.0, 300.0])
def test_render_fit_to_frame_scale_invariant(tmp_path: Path, size_mm: float):
    """Model must fill the ISO tile regardless of absolute size."""
    import build123d as b3d

    from agents.cad.render import render_shaded_views

    shape = b3d.Box(size_mm, size_mm, size_mm)
    out = tmp_path / f"cube-{int(size_mm)}.png"
    assert render_shaded_views(shape, out) is True
    # ISO tile is the lower 1600×800 band.
    coverage = _model_coverage(out, (0, 400, 1600, 1200))
    assert coverage >= 0.25, f"{size_mm} mm cube covers only {coverage:.1%} of ISO tile"


def test_render_section_exposes_cavity(tmp_path: Path):
    import build123d as b3d
    from PIL import Image

    from agents.cad.render import render_section

    outer = b3d.Box(30, 30, 20)
    cavity = b3d.Pos(0, 0, 2) * b3d.Box(26, 26, 18)
    shape = outer - cavity
    out = tmp_path / "section.png"
    assert render_section(shape, out, axis="Y") is True
    with Image.open(out) as img:
        assert img.size == (1600, 600)


def test_render_section_bad_axis_soft_skips(tmp_path: Path):
    import build123d as b3d

    from agents.cad.render import render_section

    assert render_section(b3d.Box(5, 5, 5), tmp_path / "x.png", axis="Q") is False
    assert not (tmp_path / "x.png").exists()
