from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(project_root: Path, *extra_args: str) -> dict:
    runner = REPO_ROOT / "agents" / "cad" / "runner.py"
    env = {**os.environ, "MPLCONFIGDIR": str(project_root / "_mplconfig")}
    (project_root / "_mplconfig").mkdir(exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(runner), "--project", str(project_root), *extra_args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.stdout.strip(), proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(dedent("""
        from build123d import Box, Part
        result = Part() + Box(20, 12, 6)
    """), encoding="utf-8")
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "project_name": "p",
        "agents": {},
        "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }), encoding="utf-8")
    return project


def test_runner_writes_top_level_inspection_and_drawing_artifacts(tmp_path: Path):
    project = _project(tmp_path)
    report = _run(project)

    assert report["status"] in {"ok", "ok-with-warnings"}
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        path = Path(report["exports"][key])
        assert path.is_absolute()
        assert path.exists(), key

    manifest = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
    exports = manifest["agents"]["cad"]["exports"]
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert not Path(exports[key]).is_absolute()
        assert (project / exports[key]).exists(), key


def test_runner_no_drawings_keeps_inspection_and_skips_drawing_files(tmp_path: Path):
    project = _project(tmp_path)
    report = _run(project, "--no-drawings")

    assert report["status"] in {"ok", "ok-with-warnings"}
    assert Path(report["exports"]["inspection_json"]).exists()
    assert "drawing_svg" not in report["exports"]
    assert "drawing_png" not in report["exports"]


def test_runner_writes_per_part_inspection_and_drawing_artifacts(tmp_path: Path):
    project = tmp_path / "assembly"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(dedent("""
        from build123d import Box, Part, Pos
        from agents.cad.parts import build_assembly

        def _body():
            p = Part() + Box(20, 12, 6)
            p.label = "body"
            return p

        def _lid():
            p = (Part() + Box(20, 12, 2)).moved(Pos(0, 0, 4))
            p.label = "lid"
            return p

        result = _body()

        def assemble():
            return build_assembly([_body(), _lid()])
    """), encoding="utf-8")
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "project_name": "assembly",
        "agents": {},
        "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }), encoding="utf-8")

    report = _run(project)
    assert report["status"] in {"ok", "ok-with-warnings"}
    manifest = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
    parts = manifest["agents"]["cad"]["parts"]
    assert set(parts) == {"body", "lid"}
    for rec in parts.values():
        for key in (
            "inspection_json",
            "drawing_svg",
            "drawing_dxf",
            "drawing_png",
            "drawing_dims_json",
            "drawing_lint_json",
        ):
            assert key in rec
            assert rec[key]
            assert not Path(rec[key]).is_absolute()
            assert (project / rec[key]).exists(), key
