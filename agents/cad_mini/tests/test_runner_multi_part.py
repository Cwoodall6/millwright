"""Integration: multi-part assembly writes assembled.stl (STEP only with --step)."""
from __future__ import annotations

from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def test_multi_part_writes_assembled_outputs(multi_part_project: Path):
    report = run_cad_mini(multi_part_project)
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    assert (run_dir / "assembled.stl").exists()
    assert not (run_dir / "assembled.step").exists()


def test_multi_part_step_flag_writes_assembled_step(multi_part_project: Path):
    report = run_cad_mini(multi_part_project, "--step")
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    assert (run_dir / "assembled.step").exists()
    assert Path(report["exports"]["assembled_step"]).exists()


def test_multi_part_no_per_part_directories(multi_part_project: Path):
    report = run_cad_mini(multi_part_project)
    run_dir = Path(report["run_dir"])
    parts_dir = run_dir / "parts"
    assert not parts_dir.exists(), "cad-mini must not write per-part directories"


def test_multi_part_no_by_part_symlinks(multi_part_project: Path):
    report = run_cad_mini(multi_part_project)
    project_root = Path(report["run_dir"]).parent.parent.parent
    by_part = project_root / "cad" / "by-part"
    assert not by_part.exists(), "cad-mini must not create cad/by-part/ symlinks"
