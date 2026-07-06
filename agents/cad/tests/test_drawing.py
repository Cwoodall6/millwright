from __future__ import annotations

import json
from pathlib import Path


def test_write_drawing_writes_artifacts(tmp_path: Path):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(
        b3d.Box(20, 12, 6),
        tmp_path,
        title="BOX",
        number="RUN-001",
    )

    assert artifacts.svg == tmp_path / "drawing.svg"
    assert artifacts.dxf == tmp_path / "drawing.dxf"
    assert artifacts.png == tmp_path / "drawing.png"
    assert artifacts.lint_json == tmp_path / "drawing-lint.json"
    assert artifacts.svg.exists() and artifacts.svg.stat().st_size > 100
    assert artifacts.dxf.exists() and artifacts.dxf.stat().st_size > 100
    assert artifacts.png.exists() and artifacts.png.stat().st_size > 100
    assert artifacts.lint_json.exists()
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))
    assert lint["schema_version"] == 1
    assert lint["svg_exists"] is True
    assert lint["dxf_exists"] is True
    assert lint["png_exists"] is True
    assert isinstance(artifacts.warnings, tuple)


def test_lint_json_records_parseable_svg(tmp_path: Path):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(b3d.Box(8, 8, 4), tmp_path, title="SMALL")
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))

    assert lint["svg_parseable"] is True
    assert lint["svg_bytes"] == artifacts.svg.stat().st_size
    assert lint["png_bytes"] == artifacts.png.stat().st_size
