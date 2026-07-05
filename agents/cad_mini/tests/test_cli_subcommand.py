"""Integration: `mech cad-mini` subcommand invokes the cad-mini runner."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_mech_cad_mini_runs_single_part(single_part_project: Path):
    result = subprocess.run(
        [sys.executable, "-m", "orchestrator.cli", "cad-mini", str(single_part_project)],
        capture_output=True, text=True, cwd=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    # stdout is the report JSON (indent=2 formatted).
    report = json.loads(result.stdout)
    assert report["status"] in ("ok", "ok-with-warnings")
    assert (Path(report["run_dir"]) / "model.stl").exists()
