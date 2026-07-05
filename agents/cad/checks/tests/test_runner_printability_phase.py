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


def test_printability_warn_does_not_fail_blocker(tmp_path):
    src = dedent("""
        import math
        from build123d import Polygon, Part, extrude, BuildSketch, Plane
        from agents.cad.checks.types import PrintSpec

        from build123d import BuildPart
        h = 10.0
        base = h * math.tan(math.radians(65))
        with BuildPart() as ctx:
            with BuildSketch(Plane.XZ) as sk:
                Polygon((0, h), (0, 0), (base, h))
            extrude(amount=10.0)
        wedge = ctx.part
        result = wedge

        def printability_checks():
            return [
                PrintSpec(
                    label="wedge", part=wedge, print_orientation=(0,0,-1),
                    checks=[{"kind": "overhang_angles", "label": "wedge_overhang",
                             "severity": "warn", "max_deg": 55.0}],
                ),
            ]
    """)
    rc, report = _run_project(tmp_path, src)
    # Only a `warn` failed; the runner's current top-level error gating only
    # appends blocker failures. So `errors` should not contain wedge_overhang.
    assert not any("wedge_overhang" in e for e in report.get("errors", []))
    pr = report["checks"]["printability"]
    assert len(pr) == 1
    assert pr[0]["passed"] is False
    assert pr[0]["severity"] == "warn"


def test_printability_predicate_runs(tmp_path):
    src = dedent("""
        from build123d import Box, Part
        from agents.cad.checks.types import PrintSpec
        cube = Part() + Box(10, 10, 10)
        result = cube
        bottom = [f for f in cube.faces() if f.normal_at().Z < -0.5][0]

        def printability_checks():
            return [PrintSpec(
                label="cube", part=cube, print_orientation=(0,0,-1),
                show_faces=[bottom],
                checks=[{"kind": "show_face_supports", "label": "bottom_support",
                         "severity": "blocker"}],
            )]
    """)
    rc, report = _run_project(tmp_path, src)
    # The predicate fails (show face faces down) and the runner appends the
    # blocker error to report["errors"]. Exit 1 is the expected outcome.
    assert rc == 1
    assert any("bottom_support" in e for e in report["errors"])
    pr = report["checks"]["printability"]
    assert len(pr) == 1
    assert pr[0]["label"] == "bottom_support"
    assert pr[0]["passed"] is False
