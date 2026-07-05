"""Smoke tests for label-free retail preview renders."""
from __future__ import annotations

from pathlib import Path

import pytest

f3d = pytest.importorskip("f3d")  # skip if libf3d bindings are missing


def _dim_pixels(png_path: Path) -> int:
    """Count pixels close to the dimension annotation color."""
    import numpy as np
    from PIL import Image

    with Image.open(png_path) as img:
        a = np.asarray(img.convert("RGB")).astype(int)
    target = np.array([26, 111, 181])
    return int((np.abs(a - target).sum(axis=2) < 120).sum())


def _model_coverage(png_path: Path) -> float:
    """Fraction of image area covered by non-background pixels."""
    import numpy as np
    from PIL import Image

    with Image.open(png_path) as img:
        a = np.asarray(img.convert("RGB")).astype(int)
    bg = a[2, 2]
    mask = np.abs(a - bg).sum(axis=2) > 30
    ys, xs = mask.nonzero()
    if len(xs) == 0:
        return 0.0
    return ((xs.max() - xs.min()) * (ys.max() - ys.min())) / (a.shape[0] * a.shape[1])


def test_render_retail_preview_writes_single_label_free_view(tmp_path: Path):
    import build123d as b3d
    from PIL import Image

    from agents.cad.render import render_retail_preview

    shape = b3d.Box(30, 20, 10) - b3d.Cylinder(radius=2.25, height=30)
    out = tmp_path / "preview-retail.png"

    assert render_retail_preview(shape, out) is True
    assert out.exists() and out.stat().st_size > 10_000
    with Image.open(out) as img:
        assert img.size == (1200, 900)
    assert _dim_pixels(out) < 10
    assert _model_coverage(out) >= 0.20


def test_export_includes_retail_preview(tmp_path: Path):
    import build123d as b3d

    from agents.cad import runner

    exports = runner._export(b3d.Box(20, 20, 20), tmp_path)

    assert exports["png_retail"] == str(tmp_path / "preview-retail.png")
    assert (tmp_path / "preview-retail.png").exists()
    assert _dim_pixels(tmp_path / "preview-retail.png") < 10


def test_export_part_includes_retail_preview(tmp_path: Path):
    import build123d as b3d

    from agents.cad import runner

    exports, _features, _warnings = runner._export_part(b3d.Box(20, 20, 20), tmp_path)

    assert exports["png_retail"] == str(tmp_path / "preview-retail.png")
    assert (tmp_path / "preview-retail.png").exists()
    assert _dim_pixels(tmp_path / "preview-retail.png") < 10
