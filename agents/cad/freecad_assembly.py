"""Venv-side bridge to the FreeCAD assembly fit-test.

The runner lives in the project venv (build123d / py3.13); FreeCAD ships its
own embedded Python. So this module never imports FreeCAD — it builds a JSON
spec from the assembled compound + `assembly_steps()`, hands the seated STEP
exports to a `freecadcmd` subprocess (`freecad/assembly_runner.py`), and parses
the subprocess's `results.json` back into `CheckResult`s.

The subprocess checks (a) pairwise solid interference at the seated pose and
(b) interference through each step's joint sweep, and saves an inspectable
`assembly.FCStd`. Failures are blockers — a fit-test that can't run (FreeCAD
missing) is itself a blocker, since skipping it would hide an unverified
assembly.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import build123d as b3d

from agents.cad.checks.swept import _auto_n_samples
from agents.cad.checks.types import CheckResult
from agents.cad.parts import collect_parts

_SCRIPT = Path(__file__).parent / "freecad" / "assembly_runner.py"
_MACOS_DEFAULT = Path(
    "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"
)
_TIMEOUT_S = 300


def _freecad_cmd() -> str | None:
    """Resolve the headless FreeCAD binary, or None if unavailable.

    Order: $FREECADCMD → PATH (`freecadcmd`) → the standard macOS app bundle.
    """
    env = os.environ.get("FREECADCMD")
    if env and Path(env).exists():
        return env
    on_path = shutil.which("freecadcmd")
    if on_path:
        return on_path
    if _MACOS_DEFAULT.exists():
        return str(_MACOS_DEFAULT)
    return None


def _label_map(assembled) -> dict[int, str]:
    """id(shape) → label for every part in the assembled compound."""
    return {id(lp.shape): lp.name for lp in collect_parts(assembled)}


def _joint_spec(step, layer_mm: float) -> dict | None:
    """Translate a Step's joint/motion into the subprocess's joint schema.

    Falls back to the raw `motion` vector when the step carries no joint, so
    motion-only steps are still swept. Returns None for unsupported joints
    (Cylindrical/Ball) — the caller records a harness error for those.
    """
    joint = step.joint
    if joint is None:
        length = (step.motion[0] ** 2 + step.motion[1] ** 2 + step.motion[2] ** 2) ** 0.5
        if length == 0:
            return None
        direction = [c / length for c in step.motion]
        return {
            "joint": "linear",
            "axis_pos": [0.0, 0.0, 0.0],
            "axis_dir": direction,
            "range": [0.0, length],
            "n_samples": max(8, int(length / max(layer_mm * 1.25, 1e-6)) + 1),
        }

    axis = joint.relative_axis
    axis_pos = [axis.position.X, axis.position.Y, axis.position.Z]
    axis_dir = [axis.direction.X, axis.direction.Y, axis.direction.Z]
    if isinstance(joint, b3d.LinearJoint):
        rng = list(step.param_range or joint.linear_range)
        kind = "linear"
    elif isinstance(joint, b3d.RevoluteJoint):
        rng = list(step.param_range or joint.angular_range)
        kind = "revolute"
    else:
        return None
    return {
        "joint": kind,
        "axis_pos": axis_pos,
        "axis_dir": axis_dir,
        "range": rng,
        "n_samples": _auto_n_samples(joint, rng, layer_mm=layer_mm),
    }


def _build_spec(assembled, steps, part_records, run_dir, epsilon, layer_mm):
    """Assemble the JSON spec + a list of harness-error strings."""
    errs: list[str] = []
    id2label = _label_map(assembled)

    parts: list[dict] = []
    for label, rec in part_records.items():
        step_path = rec.step if hasattr(rec, "step") else rec.get("step")
        if not step_path:
            errs.append(
                f"freecad: part {label!r} has no STEP export; "
                "cannot import into FreeCAD (re-run with --step)")
            continue
        parts.append({"label": label, "step": step_path})

    step_specs: list[dict] = []
    for step in steps:
        actor_label = id2label.get(id(step.actor))
        if actor_label is None:
            errs.append(f"freecad: step {step.label!r} actor not in assembly")
            continue
        against = [id2label[id(p)] for p in step.against if id(p) in id2label]
        js = _joint_spec(step, layer_mm)
        if js is None:
            errs.append(
                f"freecad: step {step.label!r} joint type unsupported or zero motion; skipped"
            )
            continue
        step_specs.append({
            "label": step.label,
            "actor": actor_label,
            "against": against,
            **js,
        })

    spec = {
        "epsilon_mm3": epsilon,
        "fcstd_out": str(run_dir / "assembly.FCStd"),
        "results_out": str(run_dir / "freecad_results.json"),
        "parts": parts,
        "steps": step_specs,
    }
    return spec, errs


def _results_to_checks(results: dict, epsilon: float) -> list[CheckResult]:
    out: list[CheckResult] = []

    static = results.get("static", {})
    offenders = static.get("offenders", [])
    out.append(CheckResult(
        label="seated_interference",
        kind="freecad_interference",
        severity="blocker",
        passed=not offenders,
        evidence={
            "max_overlap_mm3": static.get("max_overlap_mm3", 0.0),
            "offenders": offenders,
        },
        threshold=epsilon,
    ))

    for step in results.get("steps", []):
        blocked = step.get("blocked_at_param")
        out.append(CheckResult(
            label=f"{step['label']}_motion",
            kind="freecad_motion",
            severity="blocker",
            passed=blocked is None,
            evidence={
                "max_overlap_mm3": step.get("max_overlap_mm3", 0.0),
                "blocked_at_param": blocked,
                "blocked_against": step.get("blocked_against"),
            },
            threshold=epsilon,
        ))
    return out


def run_freecad_assembly(
    assembled,
    ns,
    part_records,
    run_dir: Path,
    profile,
    epsilon_mm3: float = 1.0,
) -> tuple[list[CheckResult], list[str], str | None]:
    """Run the FreeCAD fit-test. Returns (checks, harness_errors, fcstd_path)."""
    fc = _freecad_cmd()
    if fc is None:
        return [CheckResult(
            label="freecad_available",
            kind="freecad_assembly",
            severity="blocker",
            passed=False,
            evidence={"error": (
                "FreeCAD not found. Install FreeCAD or point $FREECADCMD at "
                "its headless `freecadcmd` binary to run the assembly fit-test."
            )},
            threshold=None,
        )], [], None

    # Everything below is best-effort: any unexpected failure becomes a
    # harness-error string, never an exception that takes down the runner.
    try:
        steps = ns["assembly_steps"]() or []
        layer_mm = profile.layer_mm if profile is not None else 0.2
        spec, errs = _build_spec(
            assembled, steps, part_records, run_dir, epsilon_mm3, layer_mm)

        if not spec["parts"]:
            return [], errs + ["freecad: no exported parts to assemble"], None

        spec_path = run_dir / "freecad_spec.json"
        spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")

        proc = subprocess.run(
            [fc, str(_SCRIPT)],
            env={**os.environ, "MECH_FC_SPEC": str(spec_path)},
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_S,
        )
    except Exception as exc:
        return [], [f"freecad: assembly fit-test setup failed: {exc!r}"], None

    results_path = Path(spec["results_out"])
    if proc.returncode != 0 or not results_path.exists():
        tail = (proc.stderr or proc.stdout or "").strip()[-500:]
        return [CheckResult(
            label="freecad_run",
            kind="freecad_assembly",
            severity="blocker",
            passed=False,
            evidence={"error": f"freecadcmd failed (rc={proc.returncode})", "stderr_tail": tail},
            threshold=None,
        )], errs, None

    results = json.loads(results_path.read_text(encoding="utf-8"))
    checks = _results_to_checks(results, epsilon_mm3)
    fcstd = results.get("fcstd")
    if fcstd and not Path(fcstd).exists():
        fcstd = None
    return checks, errs, fcstd
