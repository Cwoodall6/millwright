"""Test CAD-side _pcb_mock pattern: loads STL when present, falls back."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent


REPO = Path(__file__).resolve().parents[4]


def _write_project(tmp_path: Path, model_src: str, pcb_export: str | None = None) -> Path:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    manifest = {
        "schema_version": 1, "project_name": "p",
        "agents": {}, "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }
    if pcb_export:
        manifest["agents"]["pcb"] = {
            "last_run": "test", "status": "ok",
            "exports": {"assembled_stl": pcb_export}, "warnings": [],
        }
    (project / "manifest.json").write_text(json.dumps(manifest))
    return project


def _run(project: Path) -> tuple[int, dict, str]:
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=REPO, capture_output=True, text=True, timeout=120,
    )
    return proc.returncode, json.loads(proc.stdout.splitlines()[-1]), proc.stderr


MODEL_TEMPLATE = dedent("""
    from pathlib import Path
    import build123d as b3d
    from build123d import Box, Part

    PARAMS = {"pcb_x": 40.0, "pcb_thickness": 1.6, "pcb_y": 70.0}

    def _pcb_mock():
        p = PARAMS
        pcb_exports = (
            MANIFEST.get("agents", {})
                    .get("pcb", {})
                    .get("exports", {})
        )
        stl_path = pcb_exports.get("assembled_stl")
        if stl_path and Path(stl_path).is_file():
            try:
                from shared.stl_loading import load_stl_as_part
                return load_stl_as_part(stl_path)
            except Exception as exc:
                import sys
                print(f"warning: pcb assembled_stl load failed: {exc!r}",
                      file=sys.stderr)
        return Part() + Box(p["pcb_x"], p["pcb_thickness"], p["pcb_y"])

    result = _pcb_mock()
""")


def test_falls_back_when_no_pcb_block(tmp_path):
    project = _write_project(tmp_path, MODEL_TEMPLATE)
    rc, report, stderr = _run(project)
    assert rc == 0, report
    # bare board volume = 40 × 1.6 × 70 = 4480
    vol = report["metrics"]["volume_mm3"]
    assert 4400 < vol < 4600, f"expected bare board ~4480, got {vol}"


def test_falls_back_when_path_missing(tmp_path):
    project = _write_project(tmp_path, MODEL_TEMPLATE,
                              pcb_export="/nonexistent/path.stl")
    rc, report, stderr = _run(project)
    assert rc == 0, report
    vol = report["metrics"]["volume_mm3"]
    assert 4400 < vol < 4600


def test_loads_real_stl(tmp_path):
    # Build a tiny known STL (10×10×10 cube) and assert the runner reports
    # its volume instead of the bare-board fallback.
    import build123d as b3d
    cube = b3d.Part() + b3d.Box(10, 10, 10)
    stl_dir = tmp_path / "stl_src"
    stl_dir.mkdir()
    stl_file = stl_dir / "cube.stl"
    b3d.export_stl(cube, str(stl_file))

    project = _write_project(tmp_path, MODEL_TEMPLATE, pcb_export=str(stl_file))
    rc, report, _ = _run(project)
    assert rc == 0, report
    vol = report["metrics"]["volume_mm3"]
    # 10×10×10 = 1000 mm³ (±5% OCCT noise from STL triangulation round-trip)
    assert 900 < vol < 1100, f"expected cube ~1000, got {vol}"
