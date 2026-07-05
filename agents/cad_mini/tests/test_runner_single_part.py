"""Integration: single-part model writes model.stl (STEP only with --step)."""
from __future__ import annotations

import json
from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def test_single_part_writes_stl_no_step_by_default(single_part_project: Path):
    report = run_cad_mini(single_part_project)
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    assert (run_dir / "model.stl").exists()
    assert not (run_dir / "model.step").exists()
    assert "step" not in report["exports"]


def test_single_part_step_flag_writes_step(single_part_project: Path):
    report = run_cad_mini(single_part_project, "--step")
    assert report["status"] == "ok"
    run_dir = Path(report["run_dir"])
    assert (run_dir / "model.step").exists()
    assert Path(report["exports"]["step"]).exists()


def test_single_part_no_assembled_outputs(single_part_project: Path):
    report = run_cad_mini(single_part_project)
    run_dir = Path(report["run_dir"])
    assert not (run_dir / "assembled.stl").exists()
    assert not (run_dir / "assembled.step").exists()


def test_report_json_sidecar_status_matches_stdout(single_part_project: Path):
    """Regression: report.json sidecar must reflect the final status,
    not the early-error 'error' placeholder it was initialized with."""
    report = run_cad_mini(single_part_project)
    assert report["status"] == "ok"
    sidecar_path = Path(report["run_dir"]) / "report.json"
    assert sidecar_path.exists()
    sidecar = json.loads(sidecar_path.read_text())
    assert sidecar["status"] == "ok", (
        f"sidecar status is {sidecar['status']!r}; "
        "main() wrote report.json before setting status='ok'"
    )
