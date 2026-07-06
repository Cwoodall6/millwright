from __future__ import annotations

from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def test_cad_mini_drawings_flag_writes_drawing_artifacts(single_part_project: Path):
    report = run_cad_mini(single_part_project, "--drawings")
    exports = report["exports"]

    assert Path(exports["inspection_json"]).exists()
    for key in (
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert key in exports
        assert Path(exports[key]).exists(), key
