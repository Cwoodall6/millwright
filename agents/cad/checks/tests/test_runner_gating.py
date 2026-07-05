from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent


def _run_project(tmp_path: Path, model_src: str) -> tuple[int, dict]:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "project_name": "p", "agents": {}, "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }))
    repo = Path(__file__).resolve().parents[4]
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=repo, capture_output=True, text=True,
    )
    return proc.returncode, json.loads(proc.stdout.splitlines()[-1])


CLEAN_MODEL = dedent("""
    from build123d import Box, Part
    result = Part() + Box(10, 10, 10)
""")

WARN_ONLY = dedent("""
    import math
    from build123d import Polygon, Part, extrude, BuildSketch, BuildPart, Plane
    from agents.cad.checks.types import PrintSpec
    h = 10.0; base = h * math.tan(math.radians(65))
    with BuildPart() as ctx:
        with BuildSketch(Plane.XZ) as sk:
            Polygon((0, h), (0, 0), (base, h))
        extrude(amount=10.0)
    wedge = ctx.part
    result = wedge
    def printability_checks():
        return [PrintSpec(label="w", part=wedge, print_orientation=(0,0,-1),
                          checks=[{"kind": "overhang_angles", "label": "ovh",
                                   "severity": "warn", "max_deg": 55.0}])]
""")


def test_clean_run_exits_zero_status_ok(tmp_path):
    rc, report = _run_project(tmp_path, CLEAN_MODEL)
    assert rc == 0
    assert report["status"] == "ok"
    assert report["checks"]["summary"] == {"n_blocker_fail": 0, "n_warn_fail": 0, "n_info": 0}


def test_warn_only_exits_zero_status_ok_with_warnings(tmp_path):
    rc, report = _run_project(tmp_path, WARN_ONLY)
    assert rc == 0
    assert report["status"] == "ok-with-warnings"
    # The declared overhang warn must fire. The auto min_wall scan may add
    # a second warn (the wedge tip is genuinely sub-min), so no exact count.
    assert report["checks"]["summary"]["n_warn_fail"] >= 1
    assert report["checks"]["summary"]["n_blocker_fail"] == 0
    ovh = next(r for r in report["checks"]["printability"] if r["label"] == "ovh")
    assert ovh["passed"] is False and ovh["severity"] == "warn"


def test_summary_is_dict_of_ints(tmp_path):
    _, report = _run_project(tmp_path, CLEAN_MODEL)
    s = report["checks"]["summary"]
    assert set(s) == {"n_blocker_fail", "n_warn_fail", "n_info"}
    assert all(isinstance(v, int) for v in s.values())
