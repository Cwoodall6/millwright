from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


REPO = Path(__file__).resolve().parents[4]


@pytest.fixture
def project_clone(tmp_path):
    """Copy an existing project into tmp_path so the test doesn't mutate it."""
    def _clone(name: str) -> Path:
        src = REPO / "projects" / name
        if not src.exists():
            pytest.skip(f"local project {name!r} not present (projects/ is untracked)")
        dst = tmp_path / name
        shutil.copytree(src, dst, symlinks=False, ignore=shutil.ignore_patterns(
            "runs", "current", "build", "__pycache__"))
        # cad/runs/ is required to exist
        (dst / "cad" / "runs").mkdir(parents=True, exist_ok=True)
        # Reset the manifest agents block so update_agent doesn't fight it.
        m = json.loads((dst / "manifest.json").read_text())
        m["agents"] = {}
        (dst / "manifest.json").write_text(json.dumps(m))
        return dst
    return _clone


def _run(project: Path) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=REPO, capture_output=True, text=True,
    )
    return proc.returncode, json.loads(proc.stdout.splitlines()[-1])


@pytest.mark.parametrize("project", ["dice", "aa-emergency-flashlight", "pomodoro-pico"])
def test_legacy_project_still_runs(project, project_clone):
    p = project_clone(project)
    rc, report = _run(p)
    # The legacy run might exit 1 if it was already failing — assert structure, not pass.
    assert "checks" in report
    assert isinstance(report["checks"].get("static", []), list)
    # Legacy block emitted for dashboards.
    if rc == 0:
        # All current static blocks for these projects should match the existing
        # interference_checks length (if any).
        if "interference_checks" in report:
            n_legacy = len(report["interference_checks"])
            n_in_static = sum(1 for r in report["checks"]["static"]
                              if r["kind"] == "overlap_volume")
            assert n_in_static >= n_legacy


def test_legacy_interference_severity_is_blocker(tmp_path):
    """Legacy interference_checks() entries are wrapped as blocker-severity
    overlap_volume static checks, regardless of what the model declares.

    Self-contained fixture: cloning a live local project would also pick up
    that project's own static_checks(), which may legitimately declare
    warn-severity overlap checks.
    """
    proj = tmp_path / "legacy-interference"
    (proj / "cad").mkdir(parents=True)
    (proj / "manifest.json").write_text(json.dumps(
        {"schema_version": 2, "project_name": "legacy-interference", "agents": {}}
    ))
    (proj / "cad" / "model.py").write_text(
        "from build123d import Box, Pos\n"
        "a = Box(10, 10, 10)\n"
        "b = Pos(5, 0, 0) * Box(10, 10, 10)\n"
        "result = a + b\n"
        "\n"
        "def interference_checks():\n"
        "    return [{'label': 'legacy_ab', 'a': a, 'b': b, 'max_overlap_mm3': 1.0}]\n"
    )
    _, report = _run(proj)
    overlaps = [r for r in report["checks"]["static"]
                if r["kind"] == "overlap_volume"]
    assert overlaps, "legacy interference_checks() did not surface in static checks"
    for r in overlaps:
        assert r["severity"] == "blocker"
