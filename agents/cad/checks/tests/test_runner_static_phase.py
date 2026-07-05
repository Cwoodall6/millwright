from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from textwrap import dedent


def _write_project(tmp_path: Path, model_src: str, manifest_extras: dict | None = None) -> Path:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(model_src)
    manifest = {
        "schema_version": 1, "project_name": "p", "agents": {}, "contract": None,
    }
    if manifest_extras:
        manifest.update(manifest_extras)
    (project / "manifest.json").write_text(json.dumps(manifest))
    return project


def _run(project: Path) -> tuple[int, dict]:
    repo = Path(__file__).resolve().parents[4]
    proc = subprocess.run(
        [sys.executable, "agents/cad/runner.py", "--project", str(project)],
        cwd=repo, capture_output=True, text=True,
    )
    report = json.loads(proc.stdout.splitlines()[-1])
    return proc.returncode, report


MODEL_TWO_BOXES = dedent("""
    from build123d import Box, Part
    from build123d import Pos
    a = Part() + Box(10, 10, 10)
    b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
    result = a + b

    def static_checks():
        return [
            {"kind": "overlap_volume", "label": "ab", "severity": "blocker",
             "a": a, "b": b, "max_mm3": 1.0},
        ]
""")


def test_static_phase_runs_and_passes(tmp_path):
    project = _write_project(tmp_path, MODEL_TWO_BOXES)
    rc, report = _run(project)
    assert rc == 0, report
    assert "checks" in report
    static = report["checks"]["static"]
    assert len(static) == 1
    assert static[0]["passed"] is True
    assert static[0]["label"] == "ab"


def test_legacy_interference_checks_wrapped_as_overlap_volume(tmp_path):
    src = dedent("""
        from build123d import Box, Part, Pos
        a = Part() + Box(10, 10, 10)
        b = (Part() + Box(10, 10, 10)).moved(Pos(11, 0, 0))
        result = a + b

        def interference_checks():
            return [{"label": "ab_legacy", "a": a, "b": b, "max_overlap_mm3": 1.0}]
    """)
    project = _write_project(tmp_path, src)
    rc, report = _run(project)
    assert rc == 0
    static = report["checks"]["static"]
    assert any(c["label"] == "ab_legacy" and c["kind"] == "overlap_volume"
               and c["severity"] == "blocker"
               for c in static)
    # Legacy block still emitted for back-compat dashboards.
    assert "interference_checks" in report


def test_static_blocker_failure_exits_one(tmp_path):
    src = dedent("""
        from build123d import Box, Part
        a = Part() + Box(10, 10, 10)
        b = Part() + Box(10, 10, 10)  # same position → fully overlapping
        result = a + b

        def static_checks():
            return [{"kind": "overlap_volume", "label": "ab_bad",
                     "severity": "blocker", "a": a, "b": b, "max_mm3": 1.0}]
    """)
    project = _write_project(tmp_path, src)
    rc, report = _run(project)
    assert rc == 1
    assert any("ab_bad" in e for e in report["errors"])
