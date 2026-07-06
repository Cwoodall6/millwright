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


def test_cad_mini_drawings_flag_warns_when_drawing_generation_fails(single_part_project: Path):
    model_path = single_part_project / "cad" / "model.py"
    model_path.write_text(
        "from build123d import Box\n"
        "from agents.cad import drawing\n"
        "\n"
        "def _fail_write_drawing(*_args, **_kwargs):\n"
        "    raise RuntimeError('synthetic drawing failure')\n"
        "\n"
        "drawing.write_drawing = _fail_write_drawing\n"
        "result = Box(20, 20, 5)\n",
        encoding="utf-8",
    )

    report = run_cad_mini(single_part_project, "--drawings")

    assert report["status"] == "ok-with-warnings"
    assert not report["errors"]
    assert Path(report["exports"]["inspection_json"]).exists()
    assert any("drawing:" in warning and "synthetic drawing failure" in warning
               for warning in report["warnings"])
    assert "drawing_dims_json" not in report["exports"]
    assert "drawing_lint_json" not in report["exports"]
