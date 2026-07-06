"""Regression guard: cad-mini defaults to no image or drawing artifacts.

PNG/GIF/JPG rendering and SVG/DXF drawing exports are opt-in for cad-mini.
If anyone re-introduces default visual artifact generation into
agents/cad_mini/runner.py, this test catches it before the local-model context
budget breaks.
"""
from __future__ import annotations

from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def _assert_no_visual_artifacts(run_dir: Path) -> None:
    for ext in ("png", "gif", "jpg", "jpeg", "svg", "dxf"):
        matches = list(run_dir.rglob(f"*.{ext}"))
        assert not matches, f"unexpected {ext} artifact(s): {matches}"
    for name in ("drawing.dims.json", "drawing-lint.json"):
        matches = list(run_dir.rglob(name))
        assert not matches, f"unexpected drawing sidecar(s): {matches}"


def test_single_part_writes_no_images(single_part_project: Path):
    report = run_cad_mini(single_part_project)
    _assert_no_visual_artifacts(Path(report["run_dir"]))
    assert "inspection_json" in report["exports"]
    assert Path(report["exports"]["inspection_json"]).exists()


def test_multi_part_writes_no_images(multi_part_project: Path):
    report = run_cad_mini(multi_part_project)
    _assert_no_visual_artifacts(Path(report["run_dir"]))
    assert "inspection_json" in report["exports"]
    assert Path(report["exports"]["inspection_json"]).exists()
