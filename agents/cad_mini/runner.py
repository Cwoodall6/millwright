"""cad-mini runner — stripped CAD harness for local MoE LLMs.

Reads projects/<name>/cad/model.py, validates the returned shape, writes
STL + STEP + report.json. No PNG, no GIF, no per-part exports, no
dimensioner sidecar. See agents/cad_mini/__init__.py for full scope.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import traceback
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import Any

# Make orchestrator/shared importable when run as `python agents/cad_mini/runner.py`
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import build123d as b3d

from orchestrator.manifest import load_manifest
from shared.manifest_schema import Manifest


MAX_DIMENSION_MM = 5_000.0  # matches agents/cad/runner.py


def _load_result(model_path: Path, manifest: Manifest) -> tuple[Any, dict[str, Any]]:
    source = model_path.read_text(encoding="utf-8")
    ns: dict[str, Any] = {
        "__name__": "__model__",
        "__file__": str(model_path),
        "MANIFEST": manifest.model_dump(mode="json"),
    }
    exec(compile(source, str(model_path), "exec"), ns)
    if "result" in ns:
        shape = ns["result"]
    elif callable(ns.get("build")):
        shape = ns["build"]()
    else:
        raise RuntimeError(
            "model.py must define a top-level `result` variable "
            "or a `build()` function returning a Part/Solid/Compound."
        )
    if not isinstance(shape, (b3d.Part, b3d.Solid, b3d.Compound)):
        raise TypeError(
            f"`result` is {type(shape).__name__}; expected Part/Solid/Compound"
        )
    return shape, ns


def _validate(shape: Any) -> list[str]:
    errors: list[str] = []
    try:
        if not shape.is_valid:
            errors.append("OCC reports the shape is not valid")
    except Exception as exc:
        errors.append(f"is_valid check raised: {exc!r}")
    try:
        vol = float(shape.volume)
        if vol <= 0:
            errors.append(f"non-positive volume: {vol}")
    except Exception as exc:
        errors.append(f"volume read failed: {exc!r}")
    try:
        bbox = shape.bounding_box()
        size = bbox.size
        for axis, value in zip("xyz", (size.X, size.Y, size.Z)):
            if value <= 0:
                errors.append(f"bounding box has zero/negative extent on {axis}")
            if value > MAX_DIMENSION_MM:
                errors.append(
                    f"bounding box {axis} = {value:.1f} mm exceeds "
                    f"{MAX_DIMENSION_MM:.0f} mm sanity cap"
                )
    except Exception as exc:
        errors.append(f"bounding box read failed: {exc!r}")
    return errors


def _export(shape: Any, out_dir: Path, with_step: bool = False) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stl_path = out_dir / "model.stl"
    b3d.export_stl(shape, str(stl_path))
    exports = {"stl": str(stl_path)}
    if with_step:
        step_path = out_dir / "model.step"
        b3d.export_step(shape, str(step_path))
        exports["step"] = str(step_path)
    return exports


def _sanitize_name(raw: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in raw).strip("-_") or "model"


def _resolve_run_dir(runs_dir: Path, name: str) -> Path:
    runs_dir.mkdir(parents=True, exist_ok=True)
    return runs_dir / name


def _update_current_symlink(runs_dir: Path, run_dir: Path) -> None:
    current = runs_dir.parent / "current"
    if current.is_symlink() or current.is_file():
        current.unlink()
    elif current.exists():
        shutil.rmtree(current)
    current.symlink_to(Path("runs") / run_dir.name)


_LABEL_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_RESERVED_LABELS = {"current"}


def _validate_assembly_contract(assembled: Any) -> list[str]:
    """Enforce the canonical Compound(label='root', children=[...]) form.

    Mirrors agents/cad/runner.py's contract check but inlined here so the
    error string is owned by cad-mini and we can keep the hint short.

    Note: positional Compound([a, b]) in build123d produces a Compound with
    label='' and children=[] — the geometry is present but children are stripped.
    We reject any Compound from assemble() that is missing label='root'.
    """
    if not isinstance(assembled, b3d.Compound):
        return []
    label = getattr(assembled, "label", "")
    if label != "root":
        return [
            "assembly: top-level Compound missing label='root'. "
            "Fix: use agents.cad.parts.build_assembly([...]) "
            "or Compound(label='root', children=[...]). "
            "Positional Compound([a, b]) strips .label from children."
        ]
    children = list(getattr(assembled, "children", []) or [])
    if not children:
        return []
    seen: set[str] = set()
    errors: list[str] = []
    for child in children:
        child_label = getattr(child, "label", "")
        if not child_label:
            errors.append(
                "assembly: child shape has empty .label. "
                "Fix: assign .label='<name>' before calling build_assembly."
            )
            continue
        if child_label in _RESERVED_LABELS or child_label.startswith("_"):
            errors.append(
                f"assembly: child label {child_label!r} is reserved. "
                "Fix: rename (avoid 'current' and leading underscore)."
            )
        if not _LABEL_RE.match(child_label):
            errors.append(
                f"assembly: child label {child_label!r} violates "
                "^[a-z][a-z0-9_]{0,31}$. Fix: lowercase, start with letter."
            )
        if child_label in seen:
            errors.append(
                f"assembly: duplicate child label {child_label!r}. "
                "Fix: rename one of the parts."
            )
        seen.add(child_label)
    return errors


def _run_assembly(
    ns: dict[str, Any], run_dir: Path, with_step: bool = False,
) -> tuple[Any | None, list[str], dict[str, str]]:
    """If model.py defines `assemble()`, build the assembly and, when it has
    more than one part, export combined STL (+ STEP with --step). Single-part
    assemblies skip the files — they would duplicate the model exports.
    Returns (assembled_shape_or_None, errors, exports).
    Does NOT write per-part directories — that is intentional for cad-mini.
    """
    assemble = ns.get("assemble")
    if not callable(assemble):
        return None, [], {}
    try:
        assembled = assemble()
    except Exception as exc:
        return None, [f"assemble() raised: {exc!r}"], {}
    if not isinstance(assembled, (b3d.Part, b3d.Solid, b3d.Compound)):
        return None, [
            f"assemble() returned {type(assembled).__name__}; expected Part/Solid/Compound"
        ], {}
    contract_errors = _validate_assembly_contract(assembled)
    if contract_errors:
        return None, contract_errors, {}
    children = list(getattr(assembled, "children", []) or [])
    if len(children) < 2:
        return assembled, [], {}
    exports: dict[str, str] = {}
    try:
        stl_path = run_dir / "assembled.stl"
        b3d.export_stl(assembled, str(stl_path))
        exports["assembled_stl"] = str(stl_path)
        if with_step:
            step_path = run_dir / "assembled.step"
            b3d.export_step(assembled, str(step_path))
            exports["assembled_step"] = str(step_path)
    except Exception as exc:
        return assembled, [f"assembly export failed: {exc!r}"], exports
    return assembled, [], exports


def _load_material_profile_simple(manifest: Manifest):
    """cad-mini uses a single FDM default (PLA) unless the manifest
    declares a recognized material. Override precedence:
        MATERIAL_DEFAULTS  <  manifest.cad.material_profile
    No calibration override is read; cad-mini intentionally omits
    project-level calibration.json to keep the surface small.
    Returns (profile, fell_back_to_default).
    """
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS
    from agents.cad.checks.types import MaterialProfile

    declared = (manifest.cad.material_profile
                if manifest.cad and manifest.cad.material_profile else None)
    if declared is None:
        base = MATERIAL_DEFAULTS["PLA"]
        return base, True

    fallback_key = declared.material if declared.material in MATERIAL_DEFAULTS else "PLA"
    base = MATERIAL_DEFAULTS[fallback_key]
    fell_back = fallback_key != declared.material
    declared_fields = {
        k: v for k, v in declared.model_dump().items()
        if v is not None and k != "material"
    }
    merged_kwargs = {
        "material": fallback_key,
        "layer_mm": declared_fields.get("layer_mm", base.layer_mm),
        "slip_per_side_mm": declared_fields.get("slip_per_side_mm", base.slip_per_side_mm),
        "press_per_side_mm": declared_fields.get("press_per_side_mm", base.press_per_side_mm),
        "max_overhang_deg": declared_fields.get("max_overhang_deg", base.max_overhang_deg),
        "max_bridge_mm": declared_fields.get("max_bridge_mm", base.max_bridge_mm),
        "transition_per_side_mm": declared_fields.get("transition_per_side_mm", base.transition_per_side_mm),
        "free_per_side_mm": declared_fields.get("free_per_side_mm", base.free_per_side_mm),
        "snap_clearance_mm": declared_fields.get("snap_clearance_mm", base.snap_clearance_mm),
        "heatset_m3_pilot_mm": declared_fields.get("heatset_m3_pilot_mm", base.heatset_m3_pilot_mm),
        "clearance_m3_diameter_mm": declared_fields.get("clearance_m3_diameter_mm", base.clearance_m3_diameter_mm),
        "heatset_vendor": declared_fields.get("heatset_vendor", base.heatset_vendor),
        "min_wall_mm": declared_fields.get("min_wall_mm", base.min_wall_mm),
    }
    return MaterialProfile(**merged_kwargs), fell_back


def _run_mini_geometry_checks(ns: dict[str, Any], shape: Any, profile) -> tuple[list, list[str]]:
    """cad-mini's text-only fidelity checks: EXPECTED audit, FILLET_FAMILY, min_wall.

    Mini has no acceptance.json (no Phase 3); expectations come from an
    optional module-level `EXPECTED` list in model.py with the same entry
    shape as acceptance.json's `dimensional` block:

        EXPECTED = [
            {"id": "m3", "feature": "hole", "diameter_mm": 3.2, "count": 2},
        ]
    """
    from agents.cad.checks.geometry import dimension_audit, fillet_family
    from agents.cad.checks.wall import min_wall
    from agents.cad.dimensioner import extract_features

    results: list = []
    errs: list[str] = []

    features = extract_features(shape)  # never raises
    summaries = {
        "model": {
            "holes":   [{"diameter_mm": s.diameter_mm, "count": s.count}
                        for s in features.holes_summary],
            "fillets": [{"radius_mm": s.radius_mm, "count": s.count}
                        for s in features.fillets_summary],
        }
    }
    bbox = shape.bounding_box()

    expected = ns.get("EXPECTED")
    if isinstance(expected, list) and expected:
        try:
            results.append(dimension_audit({
                "kind": "dimension_audit", "label": "dimension_audit",
                "severity": "blocker", "expectations": expected,
                "summaries": summaries,
                "bbox_mm": (bbox.size.X, bbox.size.Y, bbox.size.Z),
            }))
        except Exception as exc:
            errs.append(f"dimension_audit raised: {exc!r}")

    family = ns.get("FILLET_FAMILY")
    if isinstance(family, (list, tuple)) and family:
        try:
            results.append(fillet_family({
                "kind": "fillet_family", "label": "fillet_family",
                "severity": "warn", "family": list(family),
                "summaries": summaries,
            }))
        except Exception as exc:
            errs.append(f"fillet_family raised: {exc!r}")

    try:
        results.append(min_wall({
            "kind": "min_wall", "label": "min_wall", "severity": "warn",
            "part": shape, "min_mm": profile.min_wall_mm,
        }))
    except Exception as exc:
        errs.append(f"min_wall raised: {exc!r}")

    return results, errs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--file", default=None, type=Path,
                        help="Override path to model.py")
    parser.add_argument("--name", default="",
                        help="Run label (defaults to model-YYYYMMDD-HHMMSS)")
    parser.add_argument("--render", action="store_true",
                        help="Also write preview-shaded.png (for the human; "
                             "the mini agent never reads images).")
    parser.add_argument("--drawings", action="store_true",
                        help="Also write build123d-drafting drawing artifacts. "
                             "Off by default for cad-mini.")
    parser.add_argument("--step", action="store_true",
                        help="Also export STEP files (model.step, "
                             "assembled.step). Off by default.")
    args = parser.parse_args()

    project_root: Path = args.project.resolve()
    model_path: Path = (args.file or project_root / "cad" / "model.py").resolve()
    manifest_path = project_root / "manifest.json"
    runs_dir = project_root / "cad" / "runs"

    raw_name = args.name or f"model-{datetime.now():%Y%m%d-%H%M%S}"
    run_name = _sanitize_name(raw_name)

    report: dict[str, Any] = {
        "status": "error", "model": str(model_path), "errors": [],
        "metrics": {}, "exports": {},
        "run_dir": None, "run_name": run_name,
    }

    if not model_path.exists():
        report["errors"].append(f"model file not found: {model_path}")
        print(json.dumps(report))
        return 1
    if not manifest_path.exists():
        report["errors"].append(f"manifest.json not found at {manifest_path}")
        print(json.dumps(report))
        return 1

    manifest = load_manifest(manifest_path)

    captured = StringIO()
    try:
        with redirect_stdout(captured), redirect_stderr(captured):
            shape, ns = _load_result(model_path, manifest)
    except Exception:
        report["errors"].append("model script raised during import/build")
        report["traceback"] = traceback.format_exc()
        report["script_output"] = captured.getvalue()
        print(captured.getvalue(), file=sys.stderr)
        print(json.dumps(report))
        return 1

    report["script_output"] = captured.getvalue()

    errors = _validate(shape)
    try:
        bbox = shape.bounding_box()
        report["metrics"] = {
            "volume_mm3": round(float(shape.volume), 3),
            "bbox_mm": {"x": round(bbox.size.X, 3), "y": round(bbox.size.Y, 3), "z": round(bbox.size.Z, 3)},
            "is_valid": bool(getattr(shape, "is_valid", False)),
        }
    except Exception as exc:
        errors.append(f"metrics computation failed: {exc!r}")

    run_dir = _resolve_run_dir(runs_dir, run_name)
    report["run_dir"] = str(run_dir)
    report["run_name"] = run_dir.name

    if errors:
        report["errors"] = errors
        print(json.dumps(report))
        return 1

    try:
        report["exports"] = _export(shape, run_dir, with_step=args.step)
        from agents.cad.inspection import write_inspection

        inspection_path = run_dir / "inspection.json"
        _inspection, inspection_warnings = write_inspection(shape, inspection_path, label="model")
        report["exports"]["inspection_json"] = str(inspection_path)
        report.setdefault("warnings", []).extend(f"inspection: {w}" for w in inspection_warnings)
        if args.drawings:
            try:
                from agents.cad.drawing import write_drawing

                artifacts = write_drawing(
                    shape,
                    run_dir,
                    title=project_root.name.upper(),
                    number=run_dir.name,
                )
                if artifacts.svg:
                    report["exports"]["drawing_svg"] = str(artifacts.svg)
                if artifacts.dxf:
                    report["exports"]["drawing_dxf"] = str(artifacts.dxf)
                if artifacts.png:
                    report["exports"]["drawing_png"] = str(artifacts.png)
                if artifacts.dims_json:
                    report["exports"]["drawing_dims_json"] = str(artifacts.dims_json)
                if artifacts.lint_json:
                    report["exports"]["drawing_lint_json"] = str(artifacts.lint_json)
                report.setdefault("warnings", []).extend(f"drawing: {w}" for w in artifacts.warnings)
            except Exception as exc:
                report.setdefault("warnings", []).append(f"drawing: {exc!r}")
        shutil.copy2(model_path, run_dir / "model.py")
    except Exception as exc:
        errors.append(f"export failed: {exc!r}")
        report["traceback"] = traceback.format_exc()
        report["errors"] = errors
        print(json.dumps(report))
        return 1

    assembled, asm_errors, asm_exports = _run_assembly(
        ns, run_dir, with_step=args.step)
    if asm_errors:
        report["errors"] = asm_errors
        print(json.dumps(report))
        return 1
    report["exports"].update(asm_exports)

    from agents.cad.runner import (
        _run_static_checks, _run_assembly_steps, _run_printability, _summarize,
    )

    profile, profile_fell_back = _load_material_profile_simple(manifest)
    report["checks"] = {}
    report["checks"]["material_profile"] = {
        k: getattr(profile, k) for k in
        ("material", "layer_mm", "slip_per_side_mm", "press_per_side_mm",
         "max_overhang_deg", "max_bridge_mm",
         "transition_per_side_mm", "free_per_side_mm", "snap_clearance_mm",
         "heatset_m3_pilot_mm", "clearance_m3_diameter_mm", "heatset_vendor",
         "min_wall_mm")
    }
    report["checks"]["material_default_used"] = profile_fell_back

    static_results, static_errs = _run_static_checks(ns, profile)
    report["checks"]["static"] = [r.__dict__ for r in static_results]
    errors.extend(static_errs)
    for r in static_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"static: {r.label}: {r.kind} failed")

    assembly_results, asm_step_errs = _run_assembly_steps(ns, profile)
    report["checks"]["assembly"] = assembly_results
    errors.extend(asm_step_errs)
    for step in assembly_results:
        for r in step["results"]:
            if not r["passed"] and r["severity"] == "blocker":
                errors.append(f"assembly: {step['step']}/{r['label']}: {r['kind']} failed")

    printability_results, print_errs = _run_printability(ns, profile)
    report["checks"]["printability"] = [r.__dict__ for r in printability_results]
    errors.extend(print_errs)
    for r in printability_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"printability: {r.label}: {r.kind} failed")

    geometry_results, geo_errs = _run_mini_geometry_checks(ns, shape, profile)
    errors.extend(geo_errs)
    report["checks"]["geometry"] = [
        r.__dict__ for r in geometry_results if r.kind != "min_wall"
    ]
    report["checks"]["wall"] = [
        r.__dict__ for r in geometry_results if r.kind == "min_wall"
    ]
    for r in geometry_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"geometry: {r.label}: {r.kind} failed")

    if args.render:
        from agents.cad.render import render_shaded_views
        if render_shaded_views(shape, run_dir / "preview-shaded.png"):
            report["exports"]["png_shaded"] = str(run_dir / "preview-shaded.png")

    report["checks"]["summary"] = _summarize(report)
    summary = report["checks"]["summary"]

    if errors or summary["n_blocker_fail"] > 0:
        report["errors"] = errors
        report["status"] = "error"
        (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))
        return 1

    report["status"] = "ok-with-warnings" if summary["n_warn_fail"] > 0 or report.get("warnings") else "ok"
    _update_current_symlink(runs_dir, run_dir)
    # Write report.json sidecar after status is finalised
    (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
