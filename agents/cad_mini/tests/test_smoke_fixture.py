"""Smoke test: the cad-mini-smoke fixture runs cleanly end to end.

The fixture lives in tests/fixtures/ (tracked); it is copied to tmp_path
so the runner's outputs (runs/, current symlink, manifest updates) never
touch the repo.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "cad-mini-smoke"


def test_smoke_fixture_runs_end_to_end(tmp_path: Path):
    proj = tmp_path / "cad-mini-smoke"
    shutil.copytree(FIXTURE, proj)
    runner = REPO_ROOT / "agents" / "cad_mini" / "runner.py"
    result = subprocess.run(
        [sys.executable, str(runner), "--project", str(proj)],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["status"] in ("ok", "ok-with-warnings")
    run_dir = Path(report["run_dir"])
    assert (run_dir / "model.stl").exists()
    assert not (run_dir / "model.step").exists()  # STEP is opt-in via --step
    assert (run_dir / "report.json").exists()
