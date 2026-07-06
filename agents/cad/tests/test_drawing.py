from __future__ import annotations

import builtins
import json
import sys
import types
from pathlib import Path

import pytest


def _install_make_drawing_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    def make_drawing(shape, *, out: str, title: str, number: str, tolerance: str, drawn_by: str):
        Path(f"{out}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="24mm">'
            '<rect x="2" y="2" width="36" height="20" fill="none" stroke="black"/>'
            f'<text x="4" y="12">{title} {number}</text></svg>',
            encoding="utf-8",
        )
        Path(f"{out}.dxf").write_text(
            "0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0\n20\n0\n11\n40\n21\n24\n0\n"
            "TEXT\n8\n0\n10\n4\n20\n12\n1\n"
            f"{title} {number}\n0\nENDSEC\n0\nEOF\n",
            encoding="utf-8",
        )

    monkeypatch.setitem(
        sys.modules,
        "build123d_drafting",
        types.SimpleNamespace(make_drawing=make_drawing),
    )


def test_write_drawing_writes_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import build123d as b3d
    _install_make_drawing_stub(monkeypatch)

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


def test_lint_json_records_parseable_svg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import build123d as b3d
    _install_make_drawing_stub(monkeypatch)

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(b3d.Box(8, 8, 4), tmp_path, title="SMALL")
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))

    assert lint["svg_parseable"] is True
    assert lint["svg_bytes"] == artifacts.svg.stat().st_size
    assert lint["png_bytes"] == artifacts.png.stat().st_size


def test_write_drawing_requires_drafting_helper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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


def test_write_drawing_requires_resvg_py_for_png(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def make_drawing(shape, *, out: str, title: str, number: str, tolerance: str, drawn_by: str):
        Path(f"{out}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm">'
            '<rect width="10" height="10"/></svg>',
            encoding="utf-8",
        )
        Path(f"{out}.dxf").write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")

    monkeypatch.setitem(
        sys.modules,
        "build123d_drafting",
        types.SimpleNamespace(make_drawing=make_drawing),
    )

    from agents.cad.drawing import write_drawing

    real_import = builtins.__import__

    def fail_resvg_py(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "resvg_py":
            raise ModuleNotFoundError("No module named 'resvg_py'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_resvg_py)

    with pytest.raises(ModuleNotFoundError, match="resvg_py"):
        write_drawing(object(), tmp_path, title="NO RESVG")

    assert not (tmp_path / "drawing.png").exists()


def test_lint_json_records_returned_warnings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def make_drawing(shape, *, out: str, title: str, number: str, tolerance: str, drawn_by: str):
        Path(f"{out}.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm">'
            '<rect width="10" height="10"/></svg>',
            encoding="utf-8",
        )
        Path(f"{out}.dxf").write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")

    def svg_to_bytes(*, svg_string: str, width: int, background: str) -> bytes:
        return b"fake png bytes"

    monkeypatch.setitem(
        sys.modules,
        "build123d_drafting",
        types.SimpleNamespace(make_drawing=make_drawing),
    )
    monkeypatch.setitem(sys.modules, "resvg_py", types.SimpleNamespace(svg_to_bytes=svg_to_bytes))

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(object(), tmp_path, title="WARNINGS")
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))

    assert artifacts.warnings
    assert lint["warnings"] == list(artifacts.warnings)
