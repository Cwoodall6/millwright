"""FreeCAD assembly fit-test integration.

Gated on a resolvable `freecadcmd` (CI without FreeCAD skips). Drives the full
runner so the subprocess bridge, spec build, and .FCStd artifact are all
exercised end-to-end:

- clean assembly  → all freecad checks pass, assembly.FCStd written & reopens.
- overlapping     → blocker `freecad_interference`, run status=error.
- blocked path    → blocker `freecad_motion` with blocked_at_param set.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

from agents.cad.freecad_assembly import _freecad_cmd

pytestmark = pytest.mark.skipif(
    _freecad_cmd() is None, reason="freecadcmd not available"
)

_REPO = Path(__file__).resolve().parents[4]


def _run_project(tmp_path: Path, model_src: str) -> tuple[int, dict]:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "project_name": "p", "agents": {}, "contract": None,
    }))
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=_REPO, capture_output=True, text=True,
    )
    return proc.returncode, json.loads(proc.stdout.splitlines()[-1])


def _freecad(report: dict) -> dict[str, dict]:
    return {r["label"]: r for r in report["checks"].get("freecad", [])}


# A peg resting just above a base with a 0.5 mm gap. Static interference is
# clean (no contact); lifting straight up along +Z only widens the gap, so the
# motion sweep is clean too.
_CLEAN = dedent("""
    from build123d import Box, Part, Pos, LinearJoint, Axis
    from agents.cad.checks.types import Step
    from agents.cad.parts import build_assembly

    base = Part() + Box(30, 30, 10)              # z -5..5
    base.label = "base"
    peg = (Part() + Box(6, 6, 10)).moved(Pos(0, 0, 10.5))   # z 5.5..15.5
    peg.label = "peg"
    result = base
    result.label = "base"

    def assemble():
        return build_assembly([base, peg])

    def assembly_steps():
        if "lift" not in peg.joints:
            LinearJoint(label="lift", to_part=peg,
                        axis=Axis((0, 0, 0), (0, 0, 1)), linear_range=(0.0, 20.0))
        return [Step(label="lift_peg", actor=peg, motion=(0.0, 0.0, 20.0),
                     joint=peg.joints["lift"], against=[base],
                     checks=[])]
""")


# Two solid blocks fused-overlapping at the seated pose.
_OVERLAP = dedent("""
    from build123d import Box, Part, Pos, LinearJoint, Axis
    from agents.cad.checks.types import Step
    from agents.cad.parts import build_assembly

    base = Part() + Box(30, 30, 10)
    base.label = "base"
    block = (Part() + Box(10, 10, 10)).moved(Pos(0, 0, 5))   # sunk 5mm into base
    block.label = "block"
    result = base
    result.label = "base"

    def assemble():
        return build_assembly([base, block])

    def assembly_steps():
        if "lift" not in block.joints:
            LinearJoint(label="lift", to_part=block,
                        axis=Axis((0, 0, 0), (0, 0, 1)), linear_range=(0.0, 20.0))
        return [Step(label="lift_block", actor=block, motion=(0.0, 0.0, 20.0),
                     joint=block.joints["lift"], against=[base], checks=[])]
""")


# Peg in a vertical channel with a mid-height ledge: clear at the seated pose
# (below the ledge) and at the destination (above it), but the 4 mm gap
# through the ledge is narrower than the 6 mm peg, so lifting it straight up
# jams its shoulders into the ledge mid-travel. This is the swept-collision
# the destination-subtracting sweep is meant to catch.
_BLOCKED = dedent("""
    from build123d import Box, Part, Pos, LinearJoint, Axis
    from agents.cad.checks.types import Step
    from agents.cad.parts import build_assembly

    base = Part() + Box(40, 20, 30)              # z -15..15
    base -= Pos(0, 0, 0) * Box(8, 12, 40)        # channel x-4..4, y-6..6
    base += Pos(0, 0, 0) * Box(8, 12, 2)         # ledge band z -1..1
    base -= Pos(0, 0, 0) * Box(4, 12, 2)         # 4 mm gap through the ledge
    base.label = "base"
    peg = (Part() + Box(6, 6, 10)).moved(Pos(0, 0, -10))  # z -15..-5, below ledge
    peg.label = "peg"
    result = base
    result.label = "base"

    def assemble():
        return build_assembly([base, peg])

    def assembly_steps():
        if "lift" not in peg.joints:
            LinearJoint(label="lift", to_part=peg,
                        axis=Axis((0, 0, 0), (0, 0, 1)), linear_range=(0.0, 20.0))
        return [Step(label="lift_peg", actor=peg, motion=(0.0, 0.0, 20.0),
                     joint=peg.joints["lift"], against=[base], checks=[])]
""")


def test_clean_assembly_passes_and_writes_fcstd(tmp_path):
    rc, report = _run_project(tmp_path, _CLEAN)
    fc = _freecad(report)
    assert fc["seated_interference"]["passed"] is True, report
    assert fc["lift_peg_motion"]["passed"] is True, report
    fcstd = report["exports"].get("assembly_fcstd")
    assert fcstd and Path(fcstd).exists()
    assert rc == 0, report.get("errors")


def test_seated_interference_is_a_blocker(tmp_path):
    rc, report = _run_project(tmp_path, _OVERLAP)
    fc = _freecad(report)
    si = fc["seated_interference"]
    assert si["passed"] is False
    assert si["severity"] == "blocker"
    assert si["evidence"]["max_overlap_mm3"] > 1.0
    assert rc == 1


def test_blocked_withdrawal_is_a_blocker(tmp_path):
    rc, report = _run_project(tmp_path, _BLOCKED)
    fc = _freecad(report)
    mot = fc["lift_peg_motion"]
    assert mot["passed"] is False, report
    assert mot["severity"] == "blocker"
    assert mot["evidence"]["blocked_at_param"] is not None
    assert rc == 1
