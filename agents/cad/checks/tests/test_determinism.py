from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent


def _run_twice(tmp_path: Path, model_src: str) -> tuple[dict, dict]:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1, "project_name": "p", "agents": {}, "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }))
    repo = Path(__file__).resolve().parents[4]
    out = []
    for _ in range(2):
        # Refresh manifest each run because update_agent rewrites it.
        (project / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "project_name": "p", "agents": {}, "contract": None,
            "cad": {"material_profile": {"material": "PETG"}},
        }))
        proc = subprocess.run(
            [sys.executable, "agents/cad/runner.py", "--project", str(project)],
            cwd=repo, capture_output=True, text=True,
        )
        out.append(json.loads(proc.stdout.splitlines()[-1]))
    return out[0], out[1]


MIXED_MODEL = dedent("""
    from build123d import Box, Part, Pos
    from agents.cad.checks.types import PrintSpec, Step

    a = Part() + Box(10, 10, 10)
    b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
    peg = (Part() + Box(5, 5, 5)).moved(Pos(0, 0, 12))
    floor = (Part() + Box(20, 20, 1)).moved(Pos(0, 0, -0.5))
    result = a + b + peg + floor

    def assemble():
        return result

    def static_checks():
        return [{"kind": "overlap_volume", "label": "ab",
                 "severity": "blocker", "a": a, "b": b, "max_mm3": 1.0}]

    def assembly_steps():
        return [Step(label="drop", actor=peg, motion=(0,0,-10), against=[floor],
                     checks=[{"kind": "linear_sweep", "label": "drop_clear",
                              "severity": "blocker", "max_overlap_mm3": 1.0}])]

    def printability_checks():
        return [PrintSpec(label="a_block", part=a, print_orientation=(0,0,-1),
                          checks=[{"kind": "overhang_angles", "label": "ovh",
                                   "severity": "warn", "max_deg": 55.0}])]
""")


_VOLATILE = ("run_dir", "run_name", "traceback", "script_output")


def _strip(r: dict) -> dict:
    out = json.loads(json.dumps(r))
    for k in _VOLATILE:
        out.pop(k, None)
    # exports paths contain run_name → strip those too
    for k in list(out.get("exports", {})):
        out["exports"][k] = "<stripped>"
    return out


def test_two_runs_produce_identical_checks_block(tmp_path):
    r1, r2 = _run_twice(tmp_path, MIXED_MODEL)
    assert _strip(r1)["checks"] == _strip(r2)["checks"]


def test_two_runs_produce_identical_status_and_metrics(tmp_path):
    r1, r2 = _run_twice(tmp_path, MIXED_MODEL)
    assert r1["status"] == r2["status"]
    assert r1["metrics"] == r2["metrics"]
    assert r1["params"] == r2["params"]


def test_material_profile_hash_present_and_stable(tmp_path):
    r1, r2 = _run_twice(tmp_path, MIXED_MODEL)
    h1 = r1["checks"]["material_profile_hash"]
    h2 = r2["checks"]["material_profile_hash"]
    assert h1 == h2
    assert len(h1) == 12
