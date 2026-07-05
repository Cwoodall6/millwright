from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent


def _run(tmp_path: Path, model_src: str) -> tuple[int, dict]:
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


def test_harness_error_doesnt_kill_phase(tmp_path):
    src = dedent("""
        from build123d import Box, Part, Pos
        a = Part() + Box(10, 10, 10)
        b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
        result = a + b

        def static_checks():
            return [
                {"kind": "bogus_kind", "label": "bad", "severity": "blocker",
                 "a": a, "b": b},
                {"kind": "overlap_volume", "label": "good",
                 "severity": "blocker", "a": a, "b": b, "max_mm3": 1.0},
            ]
    """)
    rc, report = _run(tmp_path, src)
    assert rc == 1   # harness_error forces exit 1
    labels = [r["label"] for r in report["checks"]["static"]]
    assert "bad" in labels and "good" in labels
    # good still ran and passed
    good = next(r for r in report["checks"]["static"] if r["label"] == "good")
    assert good["passed"] is True


def test_hook_returning_wrong_type_surfaces_error(tmp_path):
    src = dedent("""
        from build123d import Box, Part
        result = Part() + Box(10, 10, 10)
        def static_checks():
            return "not a list"
    """)
    rc, report = _run(tmp_path, src)
    assert rc == 1
    # The runner must detect the wrong type and surface it as a top-level error;
    # the JSON report must still be emitted (exit 1, not a crash).
    assert any("static_checks" in e and "str" in e for e in report["errors"])


# §11 acceptance #3: one passing static, one passing assembly,
# one warning printability, one blocker printability → exit 1.
# Removing the blocker → exit 0 with status ok-with-warnings.

_WITH_BLOCKER_SRC = dedent("""
    import math
    from build123d import Box, Part, Pos, Polygon, extrude, BuildSketch, BuildPart, Plane
    from agents.cad.checks.types import PrintSpec, Step

    a = Part() + Box(10, 10, 10)
    b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
    peg = (Part() + Box(5, 5, 5)).moved(Pos(0, 0, 12))
    floor = (Part() + Box(20, 20, 1)).moved(Pos(0, 0, -0.5))
    with BuildPart() as ctx:
        with BuildSketch(Plane.XZ) as sk:
            base = math.tan(math.radians(65)) * 10
            Polygon((0, 10), (0, 0), (base, 10))
        extrude(amount=10.0)
    wedge = ctx.part
    cube = Part() + Box(8, 8, 8)
    result = a + b + peg + floor + wedge + cube
    bottom = [f for f in cube.faces() if f.normal_at().Z < -0.5][0]

    def static_checks():
        return [{"kind": "overlap_volume", "label": "ab", "severity": "blocker",
                 "a": a, "b": b, "max_mm3": 1.0}]

    def assembly_steps():
        return [Step(label="drop", actor=peg, motion=(0, 0, -10), against=[floor],
                     checks=[{"kind": "linear_sweep", "label": "no_collision",
                               "severity": "blocker", "max_overlap_mm3": 1.0}])]

    def printability_checks():
        return [
            PrintSpec(label="wedge", part=wedge, print_orientation=(0, 0, -1),
                      checks=[{"kind": "overhang_angles", "label": "warn_overhang",
                                "severity": "warn", "max_deg": 55.0}]),
            PrintSpec(label="cube", part=cube, print_orientation=(0, 0, -1),
                      show_faces=[bottom],
                      checks=[{"kind": "show_face_supports", "label": "block_bottom",
                                "severity": "blocker"}]),
        ]
""")

_CLEAN_SRC = dedent("""
    import math
    from build123d import Box, Part, Pos, Polygon, extrude, BuildSketch, BuildPart, Plane
    from agents.cad.checks.types import PrintSpec, Step

    a = Part() + Box(10, 10, 10)
    b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
    peg = (Part() + Box(5, 5, 5)).moved(Pos(0, 0, 12))
    floor = (Part() + Box(20, 20, 1)).moved(Pos(0, 0, -0.5))
    with BuildPart() as ctx:
        with BuildSketch(Plane.XZ) as sk:
            base = math.tan(math.radians(65)) * 10
            Polygon((0, 10), (0, 0), (base, 10))
        extrude(amount=10.0)
    wedge = ctx.part
    cube = Part() + Box(8, 8, 8)
    result = a + b + peg + floor + wedge + cube

    def static_checks():
        return [{"kind": "overlap_volume", "label": "ab", "severity": "blocker",
                 "a": a, "b": b, "max_mm3": 1.0}]

    def assembly_steps():
        return [Step(label="drop", actor=peg, motion=(0, 0, -10), against=[floor],
                     checks=[{"kind": "linear_sweep", "label": "no_collision",
                               "severity": "blocker", "max_overlap_mm3": 1.0}])]

    def printability_checks():
        return [
            PrintSpec(label="wedge", part=wedge, print_orientation=(0, 0, -1),
                      checks=[{"kind": "overhang_angles", "label": "warn_overhang",
                                "severity": "warn", "max_deg": 55.0}]),
        ]
""")


def test_synthetic_fixture_acceptance(tmp_path):
    """§11 acceptance #3: one passing static, one passing assembly,
    one warning printability, one blocker printability → exit 1.
    Removing the blocker → exit 0 with status ok-with-warnings."""
    rc1, r1 = _run(tmp_path / "with_blocker", _WITH_BLOCKER_SRC)
    assert rc1 == 1
    assert r1["checks"]["summary"]["n_blocker_fail"] >= 1
    assert r1["checks"]["summary"]["n_warn_fail"] >= 1

    rc2, r2 = _run(tmp_path / "clean", _CLEAN_SRC)
    assert rc2 == 0
    assert r2["status"] == "ok-with-warnings"
    assert r2["checks"]["summary"]["n_blocker_fail"] == 0
    assert r2["checks"]["summary"]["n_warn_fail"] >= 1


def _run_with_acceptance(tmp_path: Path, model_src: str, acceptance: dict) -> tuple[int, dict]:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    (project / "cad" / "acceptance.json").write_text(json.dumps(acceptance))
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


_HOLE_SRC = dedent("""
    from build123d import Box, Cylinder, Part, Pos
    result = Part() + Box(20, 20, 5) - Pos(5, 5, 0) * Cylinder(1.5, 10) \\
             - Pos(-5, -5, 0) * Cylinder(1.5, 10)
""")


def test_dimension_audit_gates_exit_status(tmp_path):
    """Declared 3.2 mm holes, modeled 3.0 mm → geometry blocker → exit 1."""
    rc, report = _run_with_acceptance(tmp_path, _HOLE_SRC, {
        "schema_version": 1,
        "dimensional": [{"id": "m3", "feature": "hole",
                         "diameter_mm": 3.2, "count": 2, "tol_mm": 0.05}],
    })
    assert rc == 1
    geo = report["checks"]["geometry"]
    audit = next(r for r in geo if r["kind"] == "dimension_audit")
    assert audit["passed"] is False
    assert report["checks"]["summary"]["n_blocker_fail"] >= 1


def test_dimension_audit_passes_matching_geometry(tmp_path):
    rc, report = _run_with_acceptance(tmp_path, _HOLE_SRC, {
        "schema_version": 1,
        "dimensional": [{"id": "m3", "feature": "hole",
                         "diameter_mm": 3.0, "count": 2, "tol_mm": 0.05}],
    })
    assert rc == 0
    audit = next(r for r in report["checks"]["geometry"]
                 if r["kind"] == "dimension_audit")
    assert audit["passed"] is True


def test_min_wall_warns_but_does_not_block(tmp_path):
    """0.8 mm walls → wall warn → exit 0 with ok-with-warnings."""
    src = dedent("""
        from build123d import Box, Part, Pos
        outer = Part() + Box(30, 30, 15)
        cavity = Pos(0, 0, 2) * Box(28.4, 28.4, 15)
        result = outer - cavity
    """)
    rc, report = _run(tmp_path, src)
    assert rc == 0
    assert report["status"] == "ok-with-warnings"
    wall = report["checks"]["wall"]
    assert any(not r["passed"] and r["severity"] == "warn" for r in wall)


def test_fillet_family_orphan_warns(tmp_path):
    src = dedent("""
        from build123d import Axis, Box, Part, fillet
        FILLET_FAMILY = [2.0]
        part = Part() + Box(20, 20, 10)
        # Vertical-edge fillets leave detectable arc edges (loop fillets don't).
        result = fillet(part.edges().filter_by(Axis.Z), 0.8)
    """)
    rc, report = _run(tmp_path, src)
    assert rc == 0
    fam = next(r for r in report["checks"]["geometry"]
               if r["kind"] == "fillet_family")
    assert fam["passed"] is False
    assert fam["severity"] == "warn"


def test_shaded_render_soft_fallback(monkeypatch, tmp_path):
    """If f3d import fails, _export still succeeds and omits png_shaded."""
    import builtins
    from agents.cad import runner

    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name == "f3d":
            raise ImportError("simulated missing dep")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    import build123d as b3d
    shape = b3d.Box(10, 10, 10)
    exports = runner._export(shape, tmp_path)
    assert "png" in exports
    assert "png_shaded" not in exports
    assert (tmp_path / "preview.png").exists()
    assert not (tmp_path / "preview-shaded.png").exists()
