"""Integration tests: runner writes per-part exports + manifest registry."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = REPO_ROOT / "agents" / "cad" / "templates" / "labeled_assembly"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Copy the labeled_assembly fixture into a fresh tmp project."""
    root = tmp_path / "labeled_assembly_fixture"
    cad_dir = root / "cad"
    cad_dir.mkdir(parents=True)
    shutil.copy(TEMPLATE / "model.py", cad_dir / "model.py")
    shutil.copy(TEMPLATE / "manifest.json", root / "manifest.json")
    return root


def _run(project_root: Path, *extra_args: str) -> dict:
    runner = REPO_ROOT / "agents" / "cad" / "runner.py"
    cmd = [sys.executable, str(runner), "--project", str(project_root), *extra_args]
    stub_dir = project_root / "_test_stubs"
    stub_dir.mkdir(exist_ok=True)
    (stub_dir / "f3d.py").write_text("# f3d intentionally stubbed for runner tests\n")
    mpl_dir = project_root / "_mplconfig"
    mpl_dir.mkdir(exist_ok=True)
    env = {
        **os.environ,
        "MPLCONFIGDIR": str(mpl_dir),
        "PYTHONPATH": os.pathsep.join(
            [str(stub_dir), str(REPO_ROOT), os.environ.get("PYTHONPATH", "")]
        ),
    }
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT, env=env)
    # Runner prints a JSON document on the last stdout line.
    last = result.stdout.strip().splitlines()[-1]
    return json.loads(last)


def test_per_part_exports_written(project: Path):
    report = _run(project)
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    parts_dir = run_dir / "parts"
    assert (parts_dir / "body" / "model.stl").exists()
    assert not (parts_dir / "body" / "model.step").exists()
    assert (parts_dir / "body" / "preview.png").exists()
    assert (parts_dir / "lid" / "model.stl").exists()
    assert not (parts_dir / "lid" / "model.step").exists()
    assert (parts_dir / "lid" / "preview.png").exists()


def test_per_part_step_flag_writes_step(project: Path):
    report = _run(project, "--step")
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    parts_dir = run_dir / "parts"
    assert (parts_dir / "body" / "model.step").exists()
    assert (parts_dir / "lid" / "model.step").exists()


def test_per_part_manifest_populated(project: Path):
    _run(project)
    manifest = json.loads((project / "manifest.json").read_text())
    cad = manifest["agents"]["cad"]
    assert set(cad["parts"].keys()) == {"body", "lid"}
    for name in ("body", "lid"):
        rec = cad["parts"][name]
        assert rec["stl"].endswith(f"parts/{name}/model.stl")
        assert rec["regenerated"] is True
        assert len(rec["bbox_mm"]) == 3
        assert all(v > 0 for v in rec["bbox_mm"])


def test_by_part_symlinks_created(project: Path):
    _run(project)
    by_part = project / "cad" / "by-part"
    assert by_part.exists()
    body_link = by_part / "body"
    assert body_link.is_symlink()
    assert body_link.resolve().exists()
    assert body_link.resolve().name == "model.stl"


def test_missing_label_fails_loud(project: Path):
    bad = project / "cad" / "model.py"
    bad.write_text(
        "from build123d import Box, Compound, Part\n"
        "def _body():\n"
        "    p = Box(10,10,5); p.label = 'body'; return p\n"
        "def _other():\n"
        "    p = Box(5,5,5); return p\n"  # NO LABEL
        "result = _body()\n"
        "def assemble():\n"
        "    return Compound(label='root', children=[_body(), _other()])\n"
    )
    report = _run(project)
    assert report["status"] == "error"
    joined = " ".join(report.get("errors", []))
    assert "label" in joined.lower()


def test_positional_compound_fails_loud(project: Path):
    """Positional Compound([...]) is rejected with a clear error."""
    bad = project / "cad" / "model.py"
    bad.write_text(
        "from build123d import Box, Compound, Part\n"
        "def _body():\n"
        "    p = Box(10,10,5); p.label = 'body'; return p\n"
        "def _lid():\n"
        "    p = Box(10,10,2); p.label = 'lid'; return p\n"
        "result = _body()\n"
        "def assemble():\n"
        "    return Compound([_body(), _lid()])\n"
    )
    report = _run(project)
    assert report["status"] == "error"
    joined = " ".join(report.get("errors", [])).lower()
    assert "positional" in joined or "build_assembly" in joined or "children=" in joined


def test_duplicate_label_fails_loud(project: Path):
    bad = project / "cad" / "model.py"
    bad.write_text(
        "from build123d import Box, Compound, Part\n"
        "def _body():\n"
        "    p = Box(10,10,5); p.label = 'body'; return p\n"
        "result = _body()\n"
        "def assemble():\n"
        "    return Compound(label='root', children=[_body(), _body()])\n"
    )
    report = _run(project)
    assert report["status"] == "error"
    joined = " ".join(report.get("errors", []))
    assert "duplicate" in joined.lower()

def test_features_sidecar_and_manifest_populated_for_holes(project: Path):
    """A body with 4× M3 holes produces holes_summary + features.json."""
    bad = project / "cad" / "model.py"
    bad.write_text(
        "from build123d import Box, Compound, Cylinder, Part, Pos\n"
        "from agents.cad.parts import build_assembly\n"
        "def _body():\n"
        "    p = (Box(20, 20, 5)\n"
        "         - Pos(7, 7, 0) * Cylinder(1.5, 6)\n"
        "         - Pos(-7, 7, 0) * Cylinder(1.5, 6)\n"
        "         - Pos(7, -7, 0) * Cylinder(1.5, 6)\n"
        "         - Pos(-7, -7, 0) * Cylinder(1.5, 6))\n"
        "    p.label = 'body'\n"
        "    return p\n"
        "def _lid():\n"
        "    p = Box(20, 20, 2); p.label = 'lid'; return p\n"
        "result = _body()\n"
        "def assemble():\n"
        "    return build_assembly([_body(), _lid()])\n"
    )

    report = _run(project)
    assert report["status"] == "ok", report

    manifest = json.loads((project / "manifest.json").read_text())
    body_rec = manifest["agents"]["cad"]["parts"]["body"]
    lid_rec = manifest["agents"]["cad"]["parts"]["lid"]

    # Body has four identical M3 holes → one summary entry, count 4.
    assert body_rec["holes"] == [{"diameter_mm": 3.0, "count": 4}]
    # Lid has no holes.
    assert lid_rec["holes"] == []

    # Sidecar exists for both parts and points back from the manifest.
    body_sidecar = project / body_rec["features_json"]
    lid_sidecar = project / lid_rec["features_json"]
    assert body_sidecar.exists()
    assert lid_sidecar.exists()
    body_features = json.loads(body_sidecar.read_text())
    assert body_features["schema_version"] == 1
    assert len(body_features["holes"]) == 4
    for h in body_features["holes"]:
        assert h["diameter_mm"] == pytest.approx(3.0, abs=0.01)
        assert "center" in h and "axis" in h and "depth_mm" in h


def test_features_empty_lists_for_part_with_no_features(project: Path):
    """The default fixture has no holes or fillets — lists must be empty."""
    _run(project)
    manifest = json.loads((project / "manifest.json").read_text())
    for name in ("body", "lid"):
        rec = manifest["agents"]["cad"]["parts"][name]
        assert rec["holes"] == []
        assert rec["fillets"] == []
        # Sidecar still written; just contains empty lists.
        sidecar = project / rec["features_json"]
        assert sidecar.exists()
        data = json.loads(sidecar.read_text())
        assert data["holes"] == []
        assert data["fillets"] == []
