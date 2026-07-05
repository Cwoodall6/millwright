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
    }))
    repo = Path(__file__).resolve().parents[4]
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=repo, capture_output=True, text=True,
    )
    return proc.returncode, json.loads(proc.stdout.splitlines()[-1])


def test_assembly_step_records_results_in_declaration_order(tmp_path):
    src = dedent("""
        from build123d import Box, Part, Pos
        from agents.cad.checks.types import Step
        from agents.cad.parts import build_assembly

        peg = (Part() + Box(5, 5, 5)).moved(Pos(0, 0, 12))
        peg.label = "peg"
        floor = (Part() + Box(20, 20, 1)).moved(Pos(0, 0, -0.5))
        floor.label = "floor"
        result = peg
        result.label = "peg"

        def assemble():
            return build_assembly([peg, floor])

        def assembly_steps():
            return [
                Step(
                    label="drop_peg",
                    actor=peg,
                    motion=(0.0, 0.0, -10.0),
                    against=[floor],
                    checks=[{"kind": "linear_sweep", "label": "no_collision",
                             "severity": "blocker", "max_overlap_mm3": 1.0}],
                ),
            ]
    """)
    rc, report = _run_project(tmp_path, src)
    assert rc == 0, report
    asm = report["checks"]["assembly"]
    assert len(asm) == 1
    assert asm[0]["step"] == "drop_peg"
    # index 0 is the auto-injected intent check; user check is at index 1
    user_results = [r for r in asm[0]["results"] if r["kind"] != "intent_joints_bound"]
    assert user_results[0]["passed"] is True


def test_assembly_step_blocker_fail_exits_one(tmp_path):
    src = dedent("""
        from build123d import Box, Part, Pos
        from agents.cad.checks.types import Step

        peg = (Part() + Box(5, 5, 5)).moved(Pos(0, 0, 12))
        wall = (Part() + Box(20, 20, 1)).moved(Pos(0, 0, 7))   # blocks path
        result = peg + wall

        def assembly_steps():
            return [Step(label="drop_peg", actor=peg, motion=(0,0,-10),
                         against=[wall],
                         checks=[{"kind": "linear_sweep", "label": "blocked",
                                  "severity": "blocker", "max_overlap_mm3": 1.0}])]
    """)
    rc, report = _run_project(tmp_path, src)
    assert rc == 1
    assert any("blocked" in e for e in report["errors"])


def test_runner_dispatches_joint_sweep(tmp_path):
    """A Step with a joint_sweep check is dispatched and produces a result."""
    import build123d as b3d
    from agents.cad.checks.types import Step
    from agents.cad.runner import _run_assembly_steps

    lid = b3d.Box(20, 20, 4).moved(b3d.Pos(0, 0, 10))
    b3d.LinearJoint(label="slide", to_part=lid, axis=b3d.Axis.Z, linear_range=(0, 30))

    ns = {
        "assembly_steps": lambda: [
            Step(
                label="lid_slides",
                actor=lid,
                motion=(0.0, 0.0, 0.0),
                against=[],
                checks=[{
                    "kind": "joint_sweep",
                    "label": "lid_clear",
                    "severity": "blocker",
                    "joint": lid.joints["slide"],
                    "param_range": (0.0, 30.0),
                    "n_samples": 4,
                    "max_overlap_mm3": 1.0,
                }],
            )
        ]
    }

    results, errs = _run_assembly_steps(ns, profile=None)
    assert errs == []
    assert results[0]["step"] == "lid_slides"
    # index 0 is the auto-injected intent check; find the joint_sweep result
    r = next(x for x in results[0]["results"] if x["kind"] == "joint_sweep")
    assert r["kind"] == "joint_sweep"
    assert r["passed"] is True


def test_runner_forwards_flex_parts_to_sweep(tmp_path):
    """Step.flex_parts → spec _flex_parts → ignored by linear_sweep
    overlap calculation.
    """
    from agents.cad.checks.types import Step
    from agents.cad.runner import _run_assembly_steps
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS
    from agents.cad.checks.tests.fixtures import box

    actor = box(5, 5, 5, center=(0, 0, 12))
    flex = box(2, 2, 1, center=(0, 0, 7))   # in the sweep path, declared flex
    rigid_clear = box(20, 20, 1, center=(0, 0, -10))  # not in sweep path

    step = Step(
        label="insert",
        actor=actor,
        motion=(0.0, 0.0, -10.0),
        against=[flex, rigid_clear],
        flex_parts=[flex],
        checks=[{
            "kind": "linear_sweep",
            "label": "fwd_flex",
            "severity": "blocker",
            "max_overlap_mm3": 1.0,
        }],
    )

    def assembly_steps():
        return [step]

    ns = {"assembly_steps": assembly_steps}
    results, errs = _run_assembly_steps(ns, MATERIAL_DEFAULTS["PLA"])
    assert errs == []
    assert len(results) == 1
    # index 0 is the auto-injected intent check; find the user linear_sweep result
    res = next(x for x in results[0]["results"] if x["kind"] == "linear_sweep")
    assert res["passed"] is True
    assert res["evidence"]["n_flex_parts"] == 1


def test_runner_emits_intent_joints_bound_warn_when_joint_missing():
    """Each Step without a joint produces an automatic warn result
    labeled `<step>_intent`, in addition to whatever checks the spec
    listed.
    """
    from agents.cad.checks.types import Step
    from agents.cad.runner import _run_assembly_steps
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS
    from agents.cad.checks.tests.fixtures import box

    actor = box(5, 5, 5, center=(0, 0, 12))
    floor = box(20, 20, 1, center=(0, 0, -0.5))

    step = Step(
        label="insert",
        actor=actor,
        motion=(0.0, 0.0, -10.0),
        against=[floor],
        joint=None,     # no anchor — expect warn
        checks=[{
            "kind": "linear_sweep",
            "label": "drop", "severity": "blocker",
            "max_overlap_mm3": 1.0,
        }],
    )

    def assembly_steps():
        return [step]

    ns = {"assembly_steps": assembly_steps}
    results, errs = _run_assembly_steps(ns, MATERIAL_DEFAULTS["PLA"])
    labels = {r["label"]: r for r in results[0]["results"]}
    assert "insert_intent" in labels
    intent = labels["insert_intent"]
    assert intent["passed"] is False
    assert intent["severity"] == "warn"
    assert intent["kind"] == "intent_joints_bound"
