"""Integration tests: --part NAMES regenerates listed parts, copies the rest."""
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
    root = tmp_path / "labeled_assembly_fixture"
    cad_dir = root / "cad"
    cad_dir.mkdir(parents=True)
    shutil.copy(TEMPLATE / "model.py", cad_dir / "model.py")
    shutil.copy(TEMPLATE / "manifest.json", root / "manifest.json")
    return root


def _run(project_root: Path, *extra_args: str, expect_returncode: int = 0) -> dict:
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
    assert result.returncode == expect_returncode, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert result.stdout.strip(), result.stderr
    last = result.stdout.strip().splitlines()[-1]
    return json.loads(last)


def _assert_project_relative_artifact(project_root: Path, value: str) -> None:
    path = Path(value)
    assert not path.is_absolute()
    assert (project_root / path).exists()


def _assert_success_status(report: dict) -> None:
    assert report["status"] in {"ok", "ok-with-warnings"}, report


def test_part_flag_only_listed_part_marked_regenerated(project: Path):
    # First full run to populate previous artifacts.
    _run(project)
    # Second run focused on `body` only.
    report = _run(project, "--part", "body")
    _assert_success_status(report)
    manifest = json.loads((project / "manifest.json").read_text())
    parts = manifest["agents"]["cad"]["parts"]
    assert parts["body"]["regenerated"] is True
    assert parts["lid"]["regenerated"] is False


def test_part_flag_unlisted_files_copied_not_hardlinked(project: Path):
    first = _run(project)
    first_lid = Path(first["run_dir"]) / "parts" / "lid" / "model.stl"
    first_lid_inode = first_lid.stat().st_ino
    second = _run(project, "--part", "body")
    second_lid = Path(second["run_dir"]) / "parts" / "lid" / "model.stl"
    assert second_lid.exists()
    # Distinct inodes (copy, not hardlink) but byte-identical contents.
    assert second_lid.stat().st_ino != first_lid_inode
    assert second_lid.read_bytes() == first_lid.read_bytes()


def test_part_flag_unknown_name_blocks(project: Path):
    _run(project)
    report = _run(project, "--part", "ghost", expect_returncode=1)
    assert report["status"] == "error"
    joined = " ".join(report.get("errors", []))
    assert "ghost" in joined.lower()


def test_part_flag_multiple_names(project: Path):
    _run(project)
    report = _run(project, "--part", "body,lid")
    parts = json.loads((project / "manifest.json").read_text())["agents"]["cad"]["parts"]
    assert parts["body"]["regenerated"] is True
    assert parts["lid"]["regenerated"] is True


def test_no_cache_flag_is_accepted(project: Path):
    _run(project)
    report = _run(project, "--no-cache")
    _assert_success_status(report)


def test_manifest_artifact_paths_are_project_relative(project: Path):
    report = _run(project)
    _assert_success_status(report)
    assert Path(report["exports"]["stl"]).is_absolute()

    manifest = json.loads((project / "manifest.json").read_text())
    cad = manifest["agents"]["cad"]

    for value in cad["exports"].values():
        _assert_project_relative_artifact(project, value)
    for value in cad["assembly"].values():
        _assert_project_relative_artifact(project, value)

    assert set(cad["parts"]) == {"body", "lid"}
    for rec in cad["parts"].values():
        for field in (
            "stl", "step", "png", "png_shaded", "features_json",
            "inspection_json", "drawing_svg", "drawing_dxf", "drawing_png",
            "drawing_dims_json", "drawing_lint_json",
        ):
            if rec.get(field):
                _assert_project_relative_artifact(project, rec[field])


def test_part_flag_preserves_features_for_skipped_parts(project: Path):
    """When --part regenerates only `body`, `lid`'s features must survive
    from the previous run — both the sidecar on disk and the summary lists
    in the manifest."""
    bad = project / "cad" / "model.py"
    bad.write_text(
        "from build123d import Box, Compound, Cylinder, Part, Pos\n"
        "from agents.cad.parts import build_assembly\n"
        "def _body():\n"
        "    p = Box(20, 20, 5) - Pos(0, 0, 0) * Cylinder(2.5, 6)\n"
        "    p.label = 'body'\n"
        "    return p\n"
        "def _lid():\n"
        "    p = Box(20, 20, 2) - Pos(0, 0, 0) * Cylinder(1.5, 3)\n"
        "    p.label = 'lid'\n"
        "    return p\n"
        "result = _body()\n"
        "def assemble():\n"
        "    return build_assembly([_body(), _lid()])\n"
    )

    # First run: both parts regenerate, both get features.
    report1 = _run(project)
    _assert_success_status(report1)
    manifest1 = json.loads((project / "manifest.json").read_text())
    lid_holes_before = manifest1["agents"]["cad"]["parts"]["lid"]["holes"]
    assert lid_holes_before == [{"diameter_mm": 3.0, "count": 1}]

    # Second run: regenerate only `body`. Lid should be copied — both on
    # disk (features.json) and in the manifest summary.
    report2 = _run(project, "--part", "body")
    _assert_success_status(report2)
    manifest2 = json.loads((project / "manifest.json").read_text())
    lid_rec = manifest2["agents"]["cad"]["parts"]["lid"]
    assert lid_rec["regenerated"] is False
    assert lid_rec["holes"] == lid_holes_before
    # Sidecar should still exist in the new run dir.
    sidecar = project / lid_rec["features_json"]
    assert sidecar.exists()
    data = json.loads(sidecar.read_text())
    assert len(data["holes"]) == 1
    assert data["holes"][0]["diameter_mm"] == pytest.approx(3.0, abs=0.01)


def test_part_flag_copies_drawing_and_inspection_for_skipped_parts(project: Path):
    first = _run(project)
    _assert_success_status(first)
    manifest1 = json.loads((project / "manifest.json").read_text())
    lid_before = manifest1["agents"]["cad"]["parts"]["lid"]

    second = _run(project, "--part", "body")
    _assert_success_status(second)
    manifest2 = json.loads((project / "manifest.json").read_text())
    lid_after = manifest2["agents"]["cad"]["parts"]["lid"]

    assert lid_after["regenerated"] is False
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert lid_before[key]
        assert lid_after[key]
        assert (project / lid_after[key]).exists(), key



def test_part_flag_no_drawings_does_not_copy_skipped_part_drawing_artifacts(project: Path):
    first = _run(project)
    _assert_success_status(first)

    second = _run(project, "--no-drawings", "--part", "body")
    _assert_success_status(second)
    manifest = json.loads((project / "manifest.json").read_text())
    lid_after = manifest["agents"]["cad"]["parts"]["lid"]

    assert lid_after["regenerated"] is False
    assert lid_after["inspection_json"]
    assert (project / lid_after["inspection_json"]).exists()
    for key in (
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert not lid_after.get(key), key

    lid_dir = Path(second["run_dir"]) / "parts" / "lid"
    for filename in (
        "drawing.svg",
        "drawing.dxf",
        "drawing.png",
        "drawing.dims.json",
        "drawing-lint.json",
    ):
        assert not (lid_dir / filename).exists(), filename