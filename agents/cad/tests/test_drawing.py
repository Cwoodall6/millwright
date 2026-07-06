from __future__ import annotations

import builtins
import json
from pathlib import Path

import pytest


def test_write_drawing_writes_real_drafting_artifacts(tmp_path: Path):
    import build123d as b3d
    from build123d_drafting import Dimension, TitleBlock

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
    assert artifacts.dims_json == tmp_path / "drawing.dims.json"
    assert artifacts.lint_json == tmp_path / "drawing-lint.json"
    assert artifacts.svg.exists() and artifacts.svg.stat().st_size > 100
    assert artifacts.dxf.exists() and artifacts.dxf.stat().st_size > 100
    assert artifacts.png.exists() and artifacts.png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert artifacts.lint_json.exists()

    dims = json.loads(artifacts.dims_json.read_text(encoding="utf-8"))
    annotations = dims["annotations"]
    assert annotations["title_block"]["helper"] == TitleBlock.__name__
    assert annotations["title_block"]["title"] == "BOX"
    assert annotations["title_block"]["drawing_number"] == "RUN-001"
    assert annotations["dim_width"]["helper"] == Dimension.__name__
    assert annotations["dim_width"]["label"] == "20.00"
    assert annotations["dim_width"]["measured_length_mm"] == pytest.approx(20)
    assert annotations["dim_depth"]["helper"] == Dimension.__name__
    assert annotations["dim_depth"]["label"] == "12.00"
    assert annotations["dim_depth"]["measured_length_mm"] == pytest.approx(12)
    assert isinstance(artifacts.warnings, tuple)


def test_lint_json_records_parseable_svg_bytes_and_warnings(tmp_path: Path):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(b3d.Box(8, 8, 4), tmp_path, title="SMALL")
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))

    assert lint["schema_version"] == 1
    assert lint["svg_exists"] is True
    assert lint["dxf_exists"] is True
    assert lint["png_exists"] is True
    assert lint["dims_json_exists"] is True
    assert lint["svg_parseable"] is True
    assert lint["svg_bytes"] == artifacts.svg.stat().st_size
    assert lint["dxf_bytes"] == artifacts.dxf.stat().st_size
    assert lint["png_bytes"] == artifacts.png.stat().st_size
    assert isinstance(lint["warnings"], list)



def test_lint_warns_for_parseable_svg_without_drawable_elements(tmp_path: Path):
    from agents.cad.drawing import _lint

    svg_path = tmp_path / "drawing.svg"
    dxf_path = tmp_path / "drawing.dxf"
    png_path = tmp_path / "drawing.png"
    dims_path = tmp_path / "drawing.dims.json"
    svg_path.write_text('<svg xmlns="http://www.w3.org/2000/svg"><metadata>empty</metadata></svg>', encoding="utf-8")
    dxf_path.write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")
    png_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    dims_path.write_text("{}", encoding="utf-8")

    lint = _lint(svg_path, dxf_path, png_path, dims_path)

    assert lint["svg_parseable"] is True
    assert lint["svg_bytes"] == svg_path.stat().st_size
    assert any("drawing.svg has no drawable elements" in warning for warning in lint["warnings"])


def test_lint_warns_for_tiny_png_and_dxf_while_preserving_byte_counts(tmp_path: Path):
    from agents.cad.drawing import _lint

    svg_path = tmp_path / "drawing.svg"
    dxf_path = tmp_path / "drawing.dxf"
    png_path = tmp_path / "drawing.png"
    svg_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><path d="M 0 0 L 1 1"/></svg>',
        encoding="utf-8",
    )
    dxf_path.write_bytes(b"0\nEOF\n")
    png_path.write_bytes(b"not a complete png")

    lint = _lint(svg_path, dxf_path, png_path, None)

    assert lint["dxf_bytes"] == dxf_path.stat().st_size
    assert lint["png_bytes"] == png_path.stat().st_size
    assert any("drawing.dxf too small" in warning for warning in lint["warnings"])
    assert any("drawing.png too small" in warning for warning in lint["warnings"])

def test_write_drawing_requires_drafting_helpers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    real_import = builtins.__import__

    def fail_build123d_drafting(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "build123d_drafting":
            raise ModuleNotFoundError("No module named 'build123d_drafting'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_build123d_drafting)

    with pytest.raises(ModuleNotFoundError, match="build123d_drafting"):
        write_drawing(b3d.Box(4, 4, 4), tmp_path, title="NO DRAFTING")

    assert not (tmp_path / "drawing.svg").exists()
    assert not (tmp_path / "drawing.dxf").exists()
    assert not (tmp_path / "drawing.dims.json").exists()


def test_write_drawing_requires_resvg_py_for_png(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    real_import = builtins.__import__

    def fail_resvg_py(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "resvg_py":
            raise ModuleNotFoundError("No module named 'resvg_py'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_resvg_py)

    with pytest.raises(ModuleNotFoundError, match="resvg_py"):
        write_drawing(b3d.Box(4, 4, 4), tmp_path, title="NO RESVG")

    assert not (tmp_path / "drawing.png").exists()
