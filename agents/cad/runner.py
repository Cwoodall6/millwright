"""Validation + export harness for the build123d CAD agent.

Adapted from cad-agent/runner.py (April 2026 — pre-monorepo).

Usage:
    python agents/cad/runner.py --project projects/<name> [--file path/to/model.py]

What it does:
    1. Loads the project's manifest.json (creates a fresh one if absent
       — though `mech new` always creates one).
    2. Execs the model file in an isolated namespace that has MANIFEST
       (the manifest dict) injected.
    3. Locates a `result` Part/Solid/Compound (or calls `build()`).
    4. Validates: is_valid, finite positive volume, sane bounding box.
    5. Resolves a fresh run dir under <project>/cad/runs/<run_name>/,
       suffixing -2, -3, ... if needed.
    6. Writes model.py, model.stl, preview.png (model.step only with
       --step). assembled.{stl,png} from assemble() only when the assembly
       has more than one part (assembled.step also needs --step). Optional
       interference check results from interference_checks().
    7. Updates the project's manifest.json `agents.cad` block.
    8. Updates the <project>/cad/current symlink.
    9. Prints a single JSON document on the last line of stdout.

Exit code 0 on success, 1 on failure.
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

import build123d as b3d

# Make orchestrator/shared importable when run as `python agents/cad/runner.py`
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from orchestrator.manifest import load_manifest, update_agent  # noqa: E402
from shared.artifact_paths import normalize_export_paths        # noqa: E402
from shared.manifest_schema import (                            # noqa: E402
    AgentRecord,
    CadAgentRecord,
    FilletSummary as MFilletSummary,
    HoleSummary as MHoleSummary,
    Manifest,
    PartRecord,
)
from agents.cad.checks.types import MaterialProfile             # noqa: E402
from agents.cad.parts import LabelError, collect_parts          # noqa: E402
from agents.cad.dimensioner import (                            # noqa: E402
    Features as DimFeatures,
    extract_features,
)


NAME_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")
MAX_DIMENSION_MM = 5_000.0


def _load_calibration_override(path: Path) -> dict[str, Any]:
    """Read projects/<name>/cad/calibration.json if present.

    v1 schema: a flat object mapping MaterialProfile field names to
    override values. Unknown keys are passed through (the profile loader
    silently ignores fields that don't exist on MaterialProfile).
    """
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


# ─── core validation logic ─────────────────────────────────────────────────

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


def _load_material_profile(
    manifest: Manifest,
    calibration: dict[str, Any] | None = None,
) -> tuple["MaterialProfile", bool]:
    """Resolve the run's MaterialProfile.

    Override precedence (lowest → highest):
        MATERIAL_DEFAULTS  <  manifest.cad.material_profile  <  calibration

    Returns (profile, fell_back_to_default). fell_back is True when no
    cad.material_profile was supplied at all, or when the declared
    material is not in MATERIAL_DEFAULTS (in which case PETG defaults
    are used but the declared name is preserved).
    """
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS

    declared = (manifest.cad.material_profile
                if manifest.cad and manifest.cad.material_profile else None)
    if declared is None:
        base = MATERIAL_DEFAULTS["PETG"]
        fell_back = True
        material_name = base.material
        declared_fields: dict[str, Any] = {}
    else:
        fallback_key = declared.material if declared.material in MATERIAL_DEFAULTS else "PETG"
        base = MATERIAL_DEFAULTS[fallback_key]
        fell_back = fallback_key != declared.material
        material_name = declared.material
        declared_fields = {
            k: v for k, v in declared.model_dump().items()
            if v is not None and k != "material"
        }

    overrides = dict(calibration or {})
    overrides.pop("material", None)  # never override the material name

    def _pick(field: str) -> Any:
        if field in overrides:
            return overrides[field]
        if field in declared_fields:
            return declared_fields[field]
        return getattr(base, field)

    return (
        MaterialProfile(
            material=material_name,
            layer_mm=_pick("layer_mm"),
            slip_per_side_mm=_pick("slip_per_side_mm"),
            press_per_side_mm=_pick("press_per_side_mm"),
            max_overhang_deg=_pick("max_overhang_deg"),
            max_bridge_mm=_pick("max_bridge_mm"),
            transition_per_side_mm=_pick("transition_per_side_mm"),
            free_per_side_mm=_pick("free_per_side_mm"),
            snap_clearance_mm=_pick("snap_clearance_mm"),
            heatset_m3_pilot_mm=_pick("heatset_m3_pilot_mm"),
            clearance_m3_diameter_mm=_pick("clearance_m3_diameter_mm"),
            heatset_vendor=_pick("heatset_vendor"),
            min_wall_mm=_pick("min_wall_mm"),
        ),
        fell_back,
    )


# Rendering lives in agents/cad/render.py. These shims keep the historical
# runner._render_png* names importable (tests and older callers use them).
from agents.cad.render import (                                  # noqa: E402
    render_lineart as _render_png,
    render_shaded_views as _render_png_shaded,
    render_retail_preview as _render_png_retail,
    render_section as _render_section,
)


def _count_assembly_parts(assembled) -> int:
    """Number of top-level children in the canonical root Compound.

    A bare Part/Solid (or a childless Compound) counts as one part.
    """
    children = list(getattr(assembled, "children", []) or [])
    return len(children) if children else 1


def _run_assembly(ns, run_dir, with_step: bool = False):
    """Call assemble() and, for multi-part designs, write assembled.* files.

    Single-part assemblies skip the file exports — assembled.{stl,step,png*}
    would duplicate the top-level model exports byte-for-byte. The assembled
    shape is still returned so per-part exports and checks run either way.

    Returns (assembled_or_None, errors, exports) where exports maps report
    keys ("assembled_stl", ...) to written paths.
    """
    f = ns.get("assemble")
    if not callable(f):
        return None, [], {}
    errors: list[str] = []
    try:
        assembled = f()
    except Exception as exc:
        return None, [f"assemble() raised: {exc!r}"], {}
    exports: dict[str, str] = {}
    if _count_assembly_parts(assembled) < 2:
        return assembled, errors, exports
    try:
        stl_path = run_dir / "assembled.stl"
        b3d.export_stl(assembled, str(stl_path))
        exports["assembled_stl"] = str(stl_path)
        if with_step:
            step_path = run_dir / "assembled.step"
            b3d.export_step(assembled, str(step_path))
            exports["assembled_step"] = str(step_path)
        png_path = run_dir / "assembled.png"
        _render_png(assembled, png_path)
        exports["assembled_png"] = str(png_path)
        shaded_path = run_dir / "assembled-shaded.png"
        if _render_png_shaded(assembled, shaded_path):
            exports["assembled_png_shaded"] = str(shaded_path)
        section_path = run_dir / "assembled-section.png"
        if _render_section(assembled, section_path,
                           **_section_kwargs(ns.get("SECTION"))):
            exports["assembled_png_section"] = str(section_path)
    except Exception as exc:
        errors.append(f"assembled export failed: {exc!r}")
    return assembled, errors, exports


def _write_features_sidecar(features: DimFeatures, path: Path) -> None:
    """Serialize Features to JSON (rich Hole/Fillet records, no summaries).

    The summaries live only in the manifest, derived from the same data.
    Written with stable sort/indentation for clean diffs across runs.
    """
    payload = {
        "schema_version": 1,
        "holes": [
            {
                "diameter_mm": h.diameter_mm,
                "depth_mm":    h.depth_mm,
                "center":      list(h.center),
                "axis":        list(h.axis),
            }
            for h in features.holes
        ],
        "fillets": [
            {"radius_mm": f.radius_mm, "edge_length_mm": f.edge_length_mm}
            for f in features.fillets
        ],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _export_part(shape, out_dir: Path, section: Any = None,
                 with_step: bool = False, drawings: bool = True,
                 title: str = "PART", number: str = "") -> tuple[dict[str, str], DimFeatures, list[str]]:
    """Write STL/PNG/PNG-shaded/PNG-section + features.json for one labeled part.

    STEP is written only when with_step is set (the --step flag, or forced by
    the FreeCAD assembly phase, which imports per-part STEPs).

      exports  - paths dict; includes "step"/"features_json" iff written.
      features - Features extracted from the shape; always present (may be empty).
      warnings - per-part feature/artifact warnings; caller decides whether each is blocking.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    stl_path      = out_dir / "model.stl"
    step_path     = out_dir / "model.step"
    png_path      = out_dir / "preview.png"
    shaded_path   = out_dir / "preview-shaded.png"
    section_path  = out_dir / "preview-section.png"
    retail_path   = out_dir / "preview-retail.png"
    features_path = out_dir / "features.json"

    b3d.export_stl(shape, str(stl_path))
    _render_png(shape, png_path)

    exports = {"stl": str(stl_path), "png": str(png_path)}
    if with_step:
        b3d.export_step(shape, str(step_path))
        exports["step"] = str(step_path)
    if _render_png_shaded(shape, shaded_path):
        exports["png_shaded"] = str(shaded_path)
    if _render_png_retail(shape, retail_path):
        exports["png_retail"] = str(retail_path)
    if _render_section(shape, section_path, **_section_kwargs(section)):
        exports["png_section"] = str(section_path)

    analysis_exports, analysis_warnings = _write_analysis_artifacts(
        shape,
        out_dir,
        label=out_dir.name,
        title=title,
        number=number,
        drawings=drawings,
    )
    exports.update(analysis_exports)
    features = extract_features(shape)             # never raises
    warnings = list(features.warnings)
    warnings.extend(analysis_warnings)
    try:
        _write_features_sidecar(features, features_path)
        exports["features_json"] = str(features_path)
    except OSError as exc:
        warnings.append(f"features.json write failed for {out_dir.name}: {exc!r}")

    return exports, features, warnings


def _run_per_part_exports(
    assembled,
    run_dir: Path,
    parts_focus: set[str],
    prev_run_dir: Path | None,
    prev_part_records: dict[str, dict] | None = None,
    section: Any = None,
    with_step: bool = False,
    drawings: bool = True,
) -> tuple[dict[str, PartRecord], list[str]]:
    """Walk the labeled parts of `assembled` and write per-part exports.

    When parts_focus is non-empty, only those labels regenerate; the others
    are copied from prev_run_dir/parts/<name>/. Unknown names in parts_focus
    are an error.

    `prev_part_records`, when provided, supplies the previous manifest's
    parts dict (raw model_dump'd) so that copied-over parts inherit their
    prior holes/fillets summary lists. Without it, copied parts get empty
    summaries (the sidecar copy on disk still has the rich data).
    """
    errors: list[str] = []
    try:
        labeled = collect_parts(assembled)
    except LabelError as exc:
        return {}, [f"labeled-part walk failed: {exc}"]

    known = {lp.name for lp in labeled}
    unknown = parts_focus - known
    if unknown:
        return {}, [f"--part: unknown part name(s) {sorted(unknown)!r}; "
                    f"valid labels: {sorted(known)!r}"]

    records: dict[str, PartRecord] = {}
    parts_root = run_dir / "parts"
    for lp in labeled:
        part_dir = parts_root / lp.name
        regenerate = (not parts_focus) or (lp.name in parts_focus)
        holes_summary: list[MHoleSummary] = []
        fillets_summary: list[MFilletSummary] = []
        features_json_path: str | None = None

        if regenerate:
            try:
                exports, features, part_warnings = _export_part(
                    lp.shape,
                    part_dir,
                    section,
                    with_step=with_step,
                    drawings=drawings,
                    title=lp.name.upper(),
                    number=run_dir.name,
                )
            except Exception as exc:
                errors.append(f"per-part export failed for {lp.name!r}: {exc!r}")
                continue
            errors.extend(part_warnings)
            holes_summary = [
                MHoleSummary(diameter_mm=s.diameter_mm, count=s.count)
                for s in features.holes_summary
            ]
            fillets_summary = [
                MFilletSummary(radius_mm=s.radius_mm, count=s.count)
                for s in features.fillets_summary
            ]
            features_json_path = exports.get("features_json")
        else:
            if prev_run_dir is None:
                errors.append(
                    f"--part used but no previous run found to copy {lp.name!r} from"
                )
                continue
            src = prev_run_dir / "parts" / lp.name
            if not src.exists():
                errors.append(
                    f"--part: previous run missing parts/{lp.name}; cannot copy"
                )
                continue
            part_dir.mkdir(parents=True, exist_ok=True)
            artifact_names = [
                "model.stl", "model.step", "preview.png",
                "preview-shaded.png", "preview-retail.png",
                "preview-section.png", "features.json",
                "inspection.json",
            ]
            if drawings:
                artifact_names.extend([
                    "drawing.svg", "drawing.dxf", "drawing.png",
                    "drawing.dims.json", "drawing-lint.json",
                ])
            for fname in artifact_names:
                fsrc = src / fname
                if fsrc.exists():
                    shutil.copy2(fsrc, part_dir / fname)
            exports = {
                "stl":  str(part_dir / "model.stl"),
                "png":  str(part_dir / "preview.png"),
            }
            if (part_dir / "model.step").exists():
                exports["step"] = str(part_dir / "model.step")
            if (part_dir / "preview-shaded.png").exists():
                exports["png_shaded"] = str(part_dir / "preview-shaded.png")
            if (part_dir / "preview-retail.png").exists():
                exports["png_retail"] = str(part_dir / "preview-retail.png")
            if (part_dir / "features.json").exists():
                features_json_path = str(part_dir / "features.json")
            if (part_dir / "inspection.json").exists():
                exports["inspection_json"] = str(part_dir / "inspection.json")
            if drawings:
                if (part_dir / "drawing.svg").exists():
                    exports["drawing_svg"] = str(part_dir / "drawing.svg")
                if (part_dir / "drawing.dxf").exists():
                    exports["drawing_dxf"] = str(part_dir / "drawing.dxf")
                if (part_dir / "drawing.png").exists():
                    exports["drawing_png"] = str(part_dir / "drawing.png")
                if (part_dir / "drawing.dims.json").exists():
                    exports["drawing_dims_json"] = str(part_dir / "drawing.dims.json")
                if (part_dir / "drawing-lint.json").exists():
                    exports["drawing_lint_json"] = str(part_dir / "drawing-lint.json")
            # Inherit the prior manifest's summary lists for this part.
            if prev_part_records and lp.name in prev_part_records:
                prev = prev_part_records[lp.name]
                holes_summary = [
                    MHoleSummary(**h) for h in prev.get("holes", [])
                ]
                fillets_summary = [
                    MFilletSummary(**f) for f in prev.get("fillets", [])
                ]

        bbox = lp.shape.bounding_box()
        records[lp.name] = PartRecord(
            stl=exports["stl"],
            step=exports.get("step"),
            png=exports["png"],
            png_shaded=exports.get("png_shaded"),
            bbox_mm=[round(bbox.size.X, 3), round(bbox.size.Y, 3), round(bbox.size.Z, 3)],
            parent=None,
            regenerated=regenerate,
            holes=holes_summary,
            fillets=fillets_summary,
            features_json=features_json_path,
            inspection_json=exports.get("inspection_json"),
            drawing_svg=exports.get("drawing_svg"),
            drawing_dxf=exports.get("drawing_dxf"),
            drawing_png=exports.get("drawing_png"),
            drawing_dims_json=exports.get("drawing_dims_json"),
            drawing_lint_json=exports.get("drawing_lint_json"),
        )
    return records, errors


def _update_by_part_symlinks(project_root: Path, names: list[str]) -> None:
    """Re-target <project>/cad/by-part/<name> -> ../current/parts/<name>/model.stl.

    Removes symlinks for names no longer in `names`. Caller must invoke
    this only on a successful run after _update_current_symlink ran.
    """
    by_part = project_root / "cad" / "by-part"
    by_part.mkdir(parents=True, exist_ok=True)
    target_base = Path("..") / "current" / "parts"
    keep = set(names)
    for name in names:
        link = by_part / name
        if link.is_symlink():
            link.unlink()
        elif link.exists():
            # Replace any non-symlink (file or dir) with the canonical symlink.
            if link.is_dir():
                shutil.rmtree(link)
            else:
                link.unlink()
        link.symlink_to(target_base / name / "model.stl")
    for entry in by_part.iterdir():
        if entry.name not in keep:
            if entry.is_symlink() or entry.is_file():
                entry.unlink()
            elif entry.is_dir():
                shutil.rmtree(entry)


def _run_interference_checks(ns):
    f = ns.get("interference_checks")
    if not callable(f):
        return [], []
    errors: list[str] = []
    try:
        checks = f()
    except Exception as exc:
        return [], [f"interference_checks() raised: {exc!r}"]
    if not isinstance(checks, list):
        return [], [f"interference_checks() must return a list, got {type(checks).__name__}"]
    results = []
    for i, check in enumerate(checks):
        if not isinstance(check, dict):
            errors.append(f"check #{i} is not a dict")
            continue
        label = check.get("label", f"check_{i}")
        a = check.get("a"); b = check.get("b")
        threshold = float(check.get("max_overlap_mm3", 1.0))
        if a is None or b is None:
            errors.append(f"check {label!r} missing 'a' or 'b'")
            continue
        rotate_a = check.get("rotate_a"); rotate_b = check.get("rotate_b")
        try:
            a_eff = a.rotate(rotate_a[0], rotate_a[1]) if rotate_a else a
            b_eff = b.rotate(rotate_b[0], rotate_b[1]) if rotate_b else b
            intersection = a_eff & b_eff
            overlap = float(intersection.volume) if intersection is not None else 0.0
        except Exception as exc:
            results.append({"label": label, "passed": False, "error": f"intersection failed: {exc!r}"})
            continue
        passed = overlap <= threshold
        results.append({
            "label": label,
            "overlap_mm3": round(overlap, 3),
            "threshold_mm3": threshold,
            "passed": passed,
        })
    return results, errors


# ─── static check phase ───────────────────────────────────────────────────

_STATIC_DISPATCH = None  # lazy-init to avoid circular import at module load


def _static_dispatch():
    global _STATIC_DISPATCH
    if _STATIC_DISPATCH is None:
        from agents.cad.checks import static as st
        _STATIC_DISPATCH = {
            "min_distance": st.min_distance,
            "overlap_volume": st.overlap_volume,
            "clearance_shell": st.clearance_shell,
        }
    return _STATIC_DISPATCH


def _harness_error(label: str, kind: str, severity: str, exc: Exception) -> "CheckResult":
    """Wrap a predicate / hook exception as a deterministic CheckResult.

    Evidence is sanitized: no traceback, no repr (which leaks memory addrs),
    no absolute paths. The exception type name + string form is recorded.
    """
    from agents.cad.checks.types import CheckResult
    msg = f"{type(exc).__name__}: {exc}"
    # Strip "at 0x..." memory-address patterns
    msg = re.sub(r" at 0x[0-9a-fA-F]+", "", msg)
    return CheckResult(
        label=label, kind="harness_error", severity="blocker", passed=False,
        evidence={"of_kind": kind, "of_severity": severity, "exception": msg},
        threshold=None,
    )


def _wrap_legacy_interference(ns) -> list[dict]:
    f = ns.get("interference_checks")
    if not callable(f):
        return []
    raw = f() or []
    out = []
    for i, d in enumerate(raw):
        label = d.get("label", f"interference_{i}")
        out.append({
            "kind": "overlap_volume", "label": label, "severity": "blocker",
            "a": d["a"], "b": d["b"],
            "max_mm3": float(d.get("max_overlap_mm3", 1.0)),
        })
    return out


def _run_static_checks(ns, profile) -> tuple[list, list[str]]:
    from agents.cad.checks.types import CheckResult
    results: list[CheckResult] = []
    errs: list[str] = []
    dispatch = _static_dispatch()

    specs: list[dict] = []
    f = ns.get("static_checks")
    if callable(f):
        try:
            raw = f()
            if raw is None:
                raw = []
            if not isinstance(raw, list):
                errs.append(
                    f"static_checks() must return list[dict], got {type(raw).__name__}"
                )
            else:
                specs.extend(raw)
        except Exception as exc:
            errs.append(f"static_checks() raised: {exc!r}")
    specs.extend(_wrap_legacy_interference(ns))

    for spec in specs:
        kind = spec.get("kind")
        fn = dispatch.get(kind)
        if fn is None:
            results.append(_harness_error(spec.get("label", "?"), str(kind),
                                          spec.get("severity", "blocker"),
                                          KeyError(f"unknown kind {kind!r}")))
            continue
        try:
            results.append(fn(spec))
        except Exception as exc:
            results.append(_harness_error(spec.get("label", "?"), str(kind),
                                          spec.get("severity", "blocker"), exc))

    return results, errs


# ─── assembly check phase ────────────────────────────────────────────────

_ASSEMBLY_DISPATCH = None


def _assembly_dispatch():
    global _ASSEMBLY_DISPATCH
    if _ASSEMBLY_DISPATCH is None:
        from agents.cad.checks import swept as sw
        from agents.cad.checks import intent as it
        _ASSEMBLY_DISPATCH = {
            "linear_sweep": sw.linear_sweep,
            "joint_sweep": sw.joint_sweep,
            "intent_joints_bound": it.intent_joints_bound,
        }
    return _ASSEMBLY_DISPATCH


# NOTE (v1): Each step is evaluated against the user-declared `against` list
# as-is.  The runner does NOT advance the actor's transform between steps;
# multi-step pose tracking is forward-compatible scaffolding — the `transient`
# field exists on the Step dataclass but is not consumed here.
def _run_assembly_steps(ns, profile) -> tuple[list, list[str]]:
    from agents.cad.checks.types import Step
    out: list[dict] = []
    errs: list[str] = []
    dispatch = _assembly_dispatch()

    f = ns.get("assembly_steps")
    if not callable(f):
        return out, errs

    try:
        steps = f() or []
    except Exception as exc:
        return out, [f"assembly_steps() raised: {exc!r}"]
    if not isinstance(steps, list):
        return out, [f"assembly_steps() must return list[Step], got {type(steps).__name__}"]

    for step in steps:
        if not isinstance(step, Step):
            errs.append(f"assembly_steps() entry not a Step: {type(step).__name__}")
            continue

        # Auto-emit an intent_joints_bound check for every step. Severity
        # is `warn` for v1 — promote to `blocker` after one green run
        # cycle (see spec §Migration).
        auto_intent = {
            "kind": "intent_joints_bound",
            "label": f"{step.label}_intent",
            "severity": "warn",
            "actor": step.actor,
            "motion": step.motion,
            "joint": step.joint,
        }
        effective_checks = [auto_intent, *step.checks]

        step_results = []
        for spec in effective_checks:
            spec_with_step = dict(spec)
            spec_with_step.setdefault("severity", step.severity)
            spec_with_step.setdefault("actor", step.actor)
            spec_with_step.setdefault("motion", step.motion)
            spec_with_step.setdefault("against", step.against)
            spec_with_step["_flex_parts"] = list(step.flex_parts)
            spec_with_step["_layer_mm"] = profile.layer_mm if profile is not None else 0.2
            kind = spec_with_step.get("kind")
            fn = dispatch.get(kind)
            if fn is None:
                step_results.append(_harness_error(
                    spec_with_step.get("label", "?"), str(kind),
                    spec_with_step.get("severity", step.severity),
                    KeyError(f"unknown kind {kind!r}"),
                ))
                continue
            try:
                step_results.append(fn(spec_with_step))
            except Exception as exc:
                step_results.append(_harness_error(
                    spec_with_step.get("label", "?"), str(kind),
                    spec_with_step.get("severity", step.severity), exc,
                ))
        out.append({"step": step.label, "results": [r.__dict__ for r in step_results]})

    return out, errs


# ─── printability check phase ────────────────────────────────────────────

_PRINT_DISPATCH = None


def _printability_dispatch():
    global _PRINT_DISPATCH
    if _PRINT_DISPATCH is None:
        from agents.cad.checks import printability as pr
        _PRINT_DISPATCH = {
            "overhang_angles": pr.overhang_angles,
            "bridge_spans": pr.bridge_spans,
            "show_face_supports": pr.show_face_supports,
        }
    return _PRINT_DISPATCH


def _run_printability(ns, profile) -> tuple[list, list[str]]:
    from agents.cad.checks.types import PrintSpec
    results = []
    errs: list[str] = []
    dispatch = _printability_dispatch()

    f = ns.get("printability_checks")
    if not callable(f):
        return results, errs
    try:
        specs = f() or []
    except Exception as exc:
        return results, [f"printability_checks() raised: {exc!r}"]
    if not isinstance(specs, list):
        return results, [f"printability_checks() must return list[PrintSpec], got {type(specs).__name__}"]

    for ps in specs:
        if not isinstance(ps, PrintSpec):
            errs.append(f"printability_checks() entry not PrintSpec: {type(ps).__name__}")
            continue
        for spec in ps.checks:
            full = dict(spec)
            full["_part"] = ps.part
            full["_print_orientation"] = ps.print_orientation
            full["_show_faces"] = ps.show_faces
            full["_max_bridge_mm"] = profile.max_bridge_mm if profile is not None else 0.0
            kind = full.get("kind")
            fn = dispatch.get(kind)
            if fn is None:
                results.append(_harness_error(full.get("label", "?"), str(kind),
                                              full.get("severity", "warn"),
                                              KeyError(f"unknown kind {kind!r}")))
                continue
            try:
                results.append(fn(full))
            except Exception as exc:
                results.append(_harness_error(full.get("label", "?"), str(kind),
                                              full.get("severity", "warn"), exc))

    return results, errs


# ─── geometry-vs-intent + wall phase ─────────────────────────────────────

def _load_acceptance(project_root: Path) -> tuple[dict | None, str | None]:
    """Read projects/<name>/cad/acceptance.json. Returns (data, error)."""
    path = project_root / "cad" / "acceptance.json"
    if not path.exists():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"acceptance.json unreadable: {exc}"
    if not isinstance(data, dict):
        return None, "acceptance.json must be a JSON object"
    return data, None


def _summaries_for_audit(shape, part_records: dict[str, PartRecord]) -> dict[str, dict]:
    """Per-part hole/fillet summaries in plain-dict form for the audit checks."""
    if part_records:
        return {
            name: {
                "holes":   [{"diameter_mm": h.diameter_mm, "count": h.count}
                            for h in rec.holes],
                "fillets": [{"radius_mm": f.radius_mm, "count": f.count}
                            for f in rec.fillets],
            }
            for name, rec in part_records.items()
        }
    features = extract_features(shape)
    return {
        "model": {
            "holes":   [{"diameter_mm": s.diameter_mm, "count": s.count}
                        for s in features.holes_summary],
            "fillets": [{"radius_mm": s.radius_mm, "count": s.count}
                        for s in features.fillets_summary],
        }
    }


def _run_geometry_checks(
    ns, project_root: Path, shape, part_records: dict[str, PartRecord],
) -> tuple[list, list[str]]:
    """Dimension audit (acceptance.json) + fillet-family discipline.

    These run unconditionally — no model.py opt-in. Opt-in checks are
    exactly how intent divergence slipped through before.
    """
    from agents.cad.checks.geometry import dimension_audit, fillet_family

    results: list = []
    errs: list[str] = []

    acceptance, acc_err = _load_acceptance(project_root)
    if acc_err:
        errs.append(acc_err)

    summaries = _summaries_for_audit(shape, part_records)
    bbox = shape.bounding_box()
    bbox_mm = (bbox.size.X, bbox.size.Y, bbox.size.Z)

    expectations = (acceptance or {}).get("dimensional") or []
    if expectations:
        spec = {"kind": "dimension_audit", "label": "dimension_audit",
                "severity": "blocker", "expectations": expectations,
                "summaries": summaries, "bbox_mm": bbox_mm}
        try:
            results.append(dimension_audit(spec))
        except Exception as exc:
            results.append(_harness_error("dimension_audit", "dimension_audit",
                                          "blocker", exc))
    # No expectations → no audit result; legacy projects keep clean summaries.
    # The skill's cad-check advisory layer nags about the missing file instead.

    family = ns.get("FILLET_FAMILY")
    if isinstance(family, (list, tuple)) and family:
        spec = {"kind": "fillet_family", "label": "fillet_family",
                "severity": "warn", "family": list(family),
                "summaries": summaries}
        try:
            results.append(fillet_family(spec))
        except Exception as exc:
            results.append(_harness_error("fillet_family", "fillet_family",
                                          "warn", exc))

    return results, errs


def _run_wall_checks(shape, assembled, profile) -> tuple[list, list[str]]:
    """Min-wall ray scan, per labeled part when available, else whole model.

    Warn severity at launch — promote to blocker once calibrated against
    the existing project corpus (see plan: wall-check false positives).
    """
    from agents.cad.checks.wall import min_wall

    targets: list[tuple[str, Any]] = []
    if assembled is not None:
        try:
            targets = [(lp.name, lp.shape) for lp in collect_parts(assembled)]
        except LabelError:
            targets = []
    if not targets:
        targets = [("model", shape)]

    results: list = []
    errs: list[str] = []
    for name, part_shape in targets:
        spec = {"kind": "min_wall", "label": f"min_wall_{name}",
                "severity": "warn", "part": part_shape,
                "min_mm": profile.min_wall_mm}
        try:
            results.append(min_wall(spec))
        except Exception as exc:
            results.append(_harness_error(f"min_wall_{name}", "min_wall",
                                          "warn", exc))
    return results, errs


# ─── path / run-dir handling ──────────────────────────────────────────────

def _sanitize_name(raw: str) -> str:
    cleaned = NAME_PATTERN.sub("-", raw.strip()).strip("-.")
    return cleaned or "run"


def _resolve_run_dir(runs_dir: Path, name: str) -> Path:
    base = runs_dir / name
    if not base.exists():
        return base
    n = 2
    while True:
        candidate = runs_dir / f"{name}-{n}"
        if not candidate.exists():
            return candidate
        n += 1


def _update_current_symlink(runs_dir: Path, run_dir: Path) -> None:
    link = runs_dir.parent / "current"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(Path("runs") / run_dir.name)


def _section_kwargs(section: Any) -> dict[str, Any]:
    """Sanitize a model.py `SECTION = {"axis": ..., "offset_frac": ...}` export."""
    if not isinstance(section, dict):
        return {}
    out: dict[str, Any] = {}
    if isinstance(section.get("axis"), str):
        out["axis"] = section["axis"]
    if isinstance(section.get("offset_frac"), (int, float)):
        out["offset_frac"] = float(section["offset_frac"])
    return out


def _export(shape, out_dir: Path, section: Any = None,
            with_step: bool = False) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stl_path = out_dir / "model.stl"
    step_path = out_dir / "model.step"
    png_path = out_dir / "preview.png"
    shaded_path = out_dir / "preview-shaded.png"
    section_path = out_dir / "preview-section.png"
    retail_path = out_dir / "preview-retail.png"
    b3d.export_stl(shape, str(stl_path))
    _render_png(shape, png_path)
    exports = {"stl": str(stl_path), "png": str(png_path)}
    if with_step:
        b3d.export_step(shape, str(step_path))
        exports["step"] = str(step_path)
    if _render_png_shaded(shape, shaded_path):
        exports["png_shaded"] = str(shaded_path)
    if _render_png_retail(shape, retail_path):
        exports["png_retail"] = str(retail_path)
    if _render_section(shape, section_path, **_section_kwargs(section)):
        exports["png_section"] = str(section_path)
    return exports


def _write_analysis_artifacts(
    shape,
    out_dir: Path,
    *,
    label: str,
    title: str,
    number: str,
    drawings: bool,
) -> tuple[dict[str, str], list[str]]:
    exports: dict[str, str] = {}
    warnings: list[str] = []

    from agents.cad.inspection import write_inspection

    inspection_path = out_dir / "inspection.json"
    _report, inspection_warnings = write_inspection(shape, inspection_path, label=label)
    if not inspection_path.exists():
        raise RuntimeError(f"inspection {label} did not write {inspection_path.name}")
    exports["inspection_json"] = str(inspection_path)
    warnings.extend(f"inspection {label}: {w}" for w in inspection_warnings)

    if drawings:
        try:
            from agents.cad.drawing import write_drawing

            artifacts = write_drawing(shape, out_dir, title=title, number=number)
            if artifacts.svg:
                exports["drawing_svg"] = str(artifacts.svg)
            if artifacts.dxf:
                exports["drawing_dxf"] = str(artifacts.dxf)
            if artifacts.png:
                exports["drawing_png"] = str(artifacts.png)
            if artifacts.dims_json:
                exports["drawing_dims_json"] = str(artifacts.dims_json)
            if artifacts.lint_json:
                exports["drawing_lint_json"] = str(artifacts.lint_json)
            warnings.extend(f"drawing {label}: {w}" for w in artifacts.warnings)
        except Exception as exc:
            warnings.append(f"drawing {label}: {type(exc).__name__}: {exc}")

    return exports, warnings


def _normalize_part_record_paths(project_root: Path, rec: PartRecord) -> PartRecord:
    paths = {
        field: value
        for field in (
            "stl", "step", "png", "png_shaded", "features_json",
            "inspection_json", "drawing_svg", "drawing_dxf", "drawing_png",
            "drawing_dims_json", "drawing_lint_json",
        )
        if (value := getattr(rec, field)) is not None
    }
    return rec.model_copy(update=normalize_export_paths(project_root, paths))


def _manifest_part_records(
    project_root: Path, parts: dict[str, PartRecord],
) -> dict[str, PartRecord]:
    return {
        name: _normalize_part_record_paths(project_root, rec)
        for name, rec in parts.items()
    }


# ─── summary + gating ────────────────────────────────────────────────────

def _summarize(report: dict) -> dict:
    n_blocker = 0
    n_warn = 0
    n_info = 0

    def _walk(rlist):
        nonlocal n_blocker, n_warn, n_info
        for r in rlist:
            if r["passed"]:
                if r["severity"] == "info":
                    n_info += 1
                continue
            if r["severity"] == "blocker":
                n_blocker += 1
            elif r["severity"] == "warn":
                n_warn += 1
            else:
                n_info += 1

    checks = report.get("checks", {})
    _walk(checks.get("static", []))
    for step in checks.get("assembly", []):
        _walk(step["results"])
    _walk(checks.get("printability", []))
    _walk(checks.get("geometry", []))
    _walk(checks.get("wall", []))
    _walk(checks.get("freecad", []))
    return {"n_blocker_fail": n_blocker, "n_warn_fail": n_warn, "n_info": n_info}


# ─── main ─────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--file", default=None, type=Path,
                        help="Override path to model.py")
    parser.add_argument("--name", default="",
                        help="Run label (defaults to model-YYYYMMDD-HHMMSS)")
    parser.add_argument(
        "--part", default="",
        help="Comma-separated part labels to regenerate. Unlisted parts are "
             "copied from the previous successful run.",
    )
    parser.add_argument(
        "--no-cache", action="store_true",
        help="Reserved for v2; no-op in v1 (everything regenerates by default).",
    )
    parser.add_argument(
        "--step", action="store_true",
        help="Also export STEP files (model.step, assembled.step, per-part "
             "model.step). Off by default; the FreeCAD assembly phase forces "
             "per-part STEPs on regardless since it imports them.",
    )
    drawing_group = parser.add_mutually_exclusive_group()
    drawing_group.add_argument(
        "--drawings",
        dest="drawings",
        action="store_true",
        default=True,
        help="Write build123d-drafting drawing artifacts (default).",
    )
    drawing_group.add_argument(
        "--no-drawings",
        dest="drawings",
        action="store_false",
        help="Skip drawing artifacts while still writing inspection.json.",
    )
    args = parser.parse_args()

    project_root: Path = args.project.resolve()
    model_path: Path = (args.file or project_root / "cad" / "model.py").resolve()
    manifest_path = project_root / "manifest.json"
    runs_dir = project_root / "cad" / "runs"

    raw_name = args.name or f"model-{datetime.now():%Y%m%d-%H%M%S}"
    run_name = _sanitize_name(raw_name)

    parts_focus: set[str] = set()
    if args.part.strip():
        parts_focus = {p.strip() for p in args.part.split(",") if p.strip()}
    report: dict[str, Any] = {
        "status": "error", "model": str(model_path), "errors": [],
        "metrics": {}, "params": {}, "exports": {},
        "run_dir": None, "run_name": run_name,
    }

    if not model_path.exists():
        report["errors"].append(f"model file not found: {model_path}")
        print(json.dumps(report))
        return 1
    if not manifest_path.exists():
        report["errors"].append(f"manifest.json not found at {manifest_path} — run `mech new` first")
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
    if isinstance(ns.get("PARAMS"), dict):
        report["params"] = {
            k: v for k, v in ns["PARAMS"].items()
            if isinstance(v, (int, float, str, bool, list, tuple, dict))
        }

    errors = _validate(shape)
    artifact_warnings: list[str] = []
    bbox = shape.bounding_box()
    report["metrics"] = {
        "volume_mm3": round(float(shape.volume), 3),
        "bbox_mm": {"x": round(bbox.size.X, 3), "y": round(bbox.size.Y, 3), "z": round(bbox.size.Z, 3)},
        "center_mm": {"x": round(bbox.center().X, 3), "y": round(bbox.center().Y, 3), "z": round(bbox.center().Z, 3)},
        "is_valid": bool(getattr(shape, "is_valid", False)),
    }

    run_dir = _resolve_run_dir(runs_dir, run_name)
    report["run_dir"] = str(run_dir)
    report["run_name"] = run_dir.name

    try:
        report["exports"] = _export(
            shape, run_dir, section=ns.get("SECTION"), with_step=args.step)
        analysis_exports, analysis_warnings = _write_analysis_artifacts(
            shape,
            run_dir,
            label="model",
            title=project_root.name.upper(),
            number=run_dir.name,
            drawings=args.drawings,
        )
        report["exports"].update(analysis_exports)
        artifact_warnings.extend(analysis_warnings)
        shutil.copy2(model_path, run_dir / "model.py")
    except Exception as exc:
        errors.append(f"export failed: {exc!r}")
        report["traceback"] = traceback.format_exc()
        if run_dir.exists() and not any(run_dir.iterdir()):
            run_dir.rmdir()
            report["run_dir"] = None

    assembled = None
    if not errors and run_dir.exists():
        assembled, asm_errors, asm_exports = _run_assembly(
            ns, run_dir, with_step=args.step)
        errors.extend(asm_errors)
        report["exports"].update(asm_exports)

    part_records: dict[str, PartRecord] = {}
    if not errors and run_dir.exists() and assembled is not None:
        prev_run_dir: Path | None = None
        prev_part_records: dict[str, dict] | None = None
        current = runs_dir.parent / "current"
        if current.is_symlink():
            target = current.resolve()
            if target.exists():
                prev_run_dir = target
                # Pull the prior part records out of the on-disk manifest so the
                # --part skip-regenerate branch inherits summaries.
                try:
                    prior_cad = (
                        load_manifest(manifest_path)
                        .agents.get("cad")
                    )
                    if isinstance(prior_cad, CadAgentRecord):
                        prev_part_records = {
                            name: rec.model_dump(mode="json")
                            for name, rec in prior_cad.parts.items()
                        }
                except Exception:
                    prev_part_records = None
        # The FreeCAD assembly phase imports per-part STEPs, so force them on
        # whenever that phase will run (assemble + assembly_steps declared).
        freecad_needs_step = callable(ns.get("assembly_steps"))
        part_records, part_errs = _run_per_part_exports(
            assembled, run_dir, parts_focus, prev_run_dir, prev_part_records,
            section=ns.get("SECTION"),
            with_step=args.step or freecad_needs_step,
            drawings=args.drawings,
        )
        for warning in part_errs:
            if warning.startswith(("inspection ", "drawing ")):
                artifact_warnings.append(warning)
            else:
                errors.append(warning)
        if part_records:
            report["parts"] = {
                name: rec.model_dump(mode="json") for name, rec in part_records.items()
            }

    calibration = _load_calibration_override(project_root / "cad" / "calibration.json")
    profile, profile_fell_back = _load_material_profile(manifest, calibration=calibration)
    static_results, static_errs = _run_static_checks(ns, profile)
    errors.extend(static_errs)
    report.setdefault("checks", {})
    report["checks"]["material_profile"] = {
        k: getattr(profile, k) for k in
        ("material", "layer_mm", "slip_per_side_mm", "press_per_side_mm",
         "max_overhang_deg", "max_bridge_mm",
         "transition_per_side_mm", "free_per_side_mm", "snap_clearance_mm",
         "heatset_m3_pilot_mm", "clearance_m3_diameter_mm", "heatset_vendor",
         "min_wall_mm")
    }
    from agents.cad.checks.hashing import hash_material_profile
    report["checks"]["material_profile_hash"] = hash_material_profile(profile)
    report["checks"]["calibration_override"] = calibration
    report["checks"]["material_default_used"] = profile_fell_back
    report["checks"]["static"] = [r.__dict__ for r in static_results]

    # Legacy emission preserved for dashboards.
    legacy = _run_interference_checks(ns)
    if legacy[0]:
        report["interference_checks"] = legacy[0]

    # Surface blocker failures as top-level errors.
    for r in static_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"static check {r.label!r} ({r.kind}) failed")

    assembly_results, assembly_errs = _run_assembly_steps(ns, profile)
    errors.extend(assembly_errs)
    report["checks"]["assembly"] = assembly_results
    for step in assembly_results:
        for r in step["results"]:
            if not r["passed"] and r["severity"] == "blocker":
                errors.append(f"assembly step {step['step']!r} check {r['label']!r} failed")

    # FreeCAD assembly fit-test: import the seated parts, check pairwise
    # interference + sweep each step's joint, save an inspectable .FCStd.
    # Runs only for multi-part designs that exported parts and declare motion;
    # empty part_records means the labeled-part walk already failed upstream.
    if (callable(ns.get("assemble")) and callable(ns.get("assembly_steps"))
            and part_records):
        from agents.cad.freecad_assembly import run_freecad_assembly
        fc_results, fc_errs, fcstd = run_freecad_assembly(
            assembled, ns, part_records, run_dir, profile)
        errors.extend(fc_errs)
        report["checks"]["freecad"] = [r.__dict__ for r in fc_results]
        for r in fc_results:
            if not r.passed and r.severity == "blocker":
                errors.append(
                    f"freecad assembly check {r.label!r} ({r.kind}) failed")
        if fcstd:
            report["exports"]["assembly_fcstd"] = fcstd

    printability_results, print_errs = _run_printability(ns, profile)
    errors.extend(print_errs)
    report["checks"]["printability"] = [r.__dict__ for r in printability_results]
    for r in printability_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"printability check {r.label!r} failed")

    geometry_results, geo_errs = _run_geometry_checks(ns, project_root, shape, part_records)
    errors.extend(geo_errs)
    report["checks"]["geometry"] = [r.__dict__ for r in geometry_results]
    for r in geometry_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"geometry check {r.label!r} ({r.kind}) failed")

    wall_results, wall_errs = _run_wall_checks(shape, assembled, profile)
    errors.extend(wall_errs)
    report["checks"]["wall"] = [r.__dict__ for r in wall_results]
    for r in wall_results:
        if not r.passed and r.severity == "blocker":
            errors.append(f"wall check {r.label!r} failed")

    if artifact_warnings:
        report["warnings"] = artifact_warnings

    report["checks"]["summary"] = _summarize(report)
    summary = report["checks"]["summary"]

    if errors or summary["n_blocker_fail"] > 0:
        if errors:
            report["errors"] = errors
        report["status"] = "error"
        print(json.dumps(report))
        return 1

    if summary["n_warn_fail"] > 0 or artifact_warnings:
        report["status"] = "ok-with-warnings"
        new_status = "ok"   # AgentRecord.status only accepts ok/error/skipped;
                            # warnings persist in AgentRecord.warnings
    else:
        report["status"] = "ok"
        new_status = "ok"

    # Collect warning labels for AgentRecord.warnings
    warning_labels = []
    for r in report["checks"].get("static", []):
        if not r["passed"] and r["severity"] == "warn":
            warning_labels.append(f"{r['label']}: {r['kind']}")
    for step in report["checks"].get("assembly", []):
        for r in step["results"]:
            if not r["passed"] and r["severity"] == "warn":
                warning_labels.append(f"{step['step']}/{r['label']}: {r['kind']}")
    for r in report["checks"].get("printability", []):
        if not r["passed"] and r["severity"] == "warn":
            warning_labels.append(f"{r['label']}: {r['kind']}")
    for group in ("geometry", "wall", "freecad"):
        for r in report["checks"].get(group, []):
            if not r["passed"] and r["severity"] == "warn":
                warning_labels.append(f"{r['label']}: {r['kind']}")
    warning_labels.extend(artifact_warnings)

    manifest_exports = normalize_export_paths(project_root, report["exports"])
    manifest_parts = _manifest_part_records(project_root, part_records)
    manifest_assembly = normalize_export_paths(
        project_root,
        {
            k: v for k, v in report["exports"].items()
            if k.startswith("assembled_")
        },
    )

    record = CadAgentRecord(
        last_run=run_dir.name,
        status=new_status,
        exports=manifest_exports,
        warnings=warning_labels,
        parts=manifest_parts,
        assembly=manifest_assembly,
    )
    update_agent(manifest_path, "cad", record)
    _update_current_symlink(runs_dir, run_dir)
    if part_records:
        _update_by_part_symlinks(project_root, list(part_records.keys()))

    print(
        f"OK  volume={report['metrics']['volume_mm3']} mm^3  "
        f"bbox={report['metrics']['bbox_mm']}  "
        f"exports={list(report['exports'])}"
    )
    print(f"run_dir: {report['run_dir']}")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
