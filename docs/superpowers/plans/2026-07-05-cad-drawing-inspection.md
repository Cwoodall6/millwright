# CAD Drawing and Inspection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add first-class geometry inspection and build123d-drafting drawing artifacts to Millwright CAD runs for the top-level model and every labeled part.

**Architecture:** Add focused `agents.cad.inspection` and `agents.cad.drawing` modules, then wire them into the existing runner export paths. Keep existing preview PNGs and f3d shaded renders; new drawing artifacts are additive and warning-level on failure in the first slice.

**Tech Stack:** Python 3.13, build123d, build123d-drafting-helpers, resvg-py, defusedxml, Pydantic v2, pytest, existing Millwright manifest models.

## Global Constraints

- Keep existing `preview.png`, `preview-shaded.png`, `preview-retail.png`, `preview-section.png`, `features.json`, STL, and STEP behavior.
- Full CAD runner generates drawings by default and accepts `--drawings` / `--no-drawings`.
- CAD-mini does not generate drawing images unless `--drawings` is passed.
- Inspection JSON is textual and should be produced by full CAD and CAD-mini runs.
- Drawing failures are warning-level in this slice; they must not fail an otherwise valid CAD run.
- Top-level model and every labeled part get inspection and drawing artifacts in full CAD runs.
- Per-part `--part` copy behavior copies drawing and inspection artifacts for skipped parts when present.
- Manifest paths remain project-relative through `normalize_export_paths` and `PartRecord` fields.
- Do not change `agents/cad/plan_render`; it is a schematic planning renderer, not the CAD drawing pipeline.
- Do not remove `cairosvg` in this slice.
- Do not add MCP server, live viewer, sandbox, HTTP transport, or part-library behavior in this slice.

---

## File Structure

Create:

- `agents/cad/inspection.py` - builds structured geometry reports and writes `inspection.json`.
- `agents/cad/drawing.py` - generates SVG/DXF/PNG drawing artifacts, sidecar metadata, and lint JSON.
- `agents/cad/tests/test_inspection.py` - focused inspection module tests.
- `agents/cad/tests/test_drawing.py` - focused drawing module tests.
- `agents/cad/tests/test_runner_drawing_exports.py` - full runner integration tests for top-level and per-part artifacts.
- `agents/cad_mini/tests/test_runner_drawings_flag.py` - CAD-mini drawing flag behavior.

Modify:

- `pyproject.toml` - add drawing dependencies.
- `shared/manifest_schema.py` - add typed optional drawing/inspection fields to `PartRecord`.
- `shared/tests/test_manifest_schema_v3.py` - schema acceptance for new optional fields.
- `agents/cad/runner.py` - call inspection/drawing modules and copy new per-part artifacts.
- `agents/cad_mini/runner.py` - write inspection JSON and opt-in drawing artifacts.
- `agents/cad_mini/tests/test_runner_no_png.py` - keep no-image default while allowing JSON inspection.

---

### Task 1: Schema and Dependency Contract

**Files:**
- Modify: `pyproject.toml:6-14`
- Modify: `shared/manifest_schema.py:92-103`
- Modify: `shared/tests/test_manifest_schema_v3.py`

**Interfaces:**
- Produces: `PartRecord.inspection_json`, `drawing_svg`, `drawing_dxf`, `drawing_png`, `drawing_dims_json`, `drawing_lint_json` as `str | None` fields.
- Consumes: Existing `normalize_export_paths(project_root, exports)` behavior for top-level export dicts.

- [ ] **Step 1: Add failing schema test**

Add this test to `shared/tests/test_manifest_schema_v3.py`:

```python
def test_part_record_accepts_drawing_and_inspection_artifacts():
    from shared.manifest_schema import PartRecord

    rec = PartRecord(
        stl="cad/current/parts/body/model.stl",
        step="cad/current/parts/body/model.step",
        png="cad/current/parts/body/preview.png",
        png_shaded="cad/current/parts/body/preview-shaded.png",
        bbox_mm=[10.0, 20.0, 3.0],
        parent=None,
        regenerated=True,
        features_json="cad/current/parts/body/features.json",
        inspection_json="cad/current/parts/body/inspection.json",
        drawing_svg="cad/current/parts/body/drawing.svg",
        drawing_dxf="cad/current/parts/body/drawing.dxf",
        drawing_png="cad/current/parts/body/drawing.png",
        drawing_dims_json="cad/current/parts/body/drawing.dims.json",
        drawing_lint_json="cad/current/parts/body/drawing-lint.json",
    )

    assert rec.inspection_json == "cad/current/parts/body/inspection.json"
    assert rec.drawing_svg == "cad/current/parts/body/drawing.svg"
    assert rec.drawing_dxf == "cad/current/parts/body/drawing.dxf"
    assert rec.drawing_png == "cad/current/parts/body/drawing.png"
    assert rec.drawing_dims_json == "cad/current/parts/body/drawing.dims.json"
    assert rec.drawing_lint_json == "cad/current/parts/body/drawing-lint.json"
```

- [ ] **Step 2: Run schema test to verify it fails**

Run:

```bash
pytest shared/tests/test_manifest_schema_v3.py::test_part_record_accepts_drawing_and_inspection_artifacts -v
```

Expected: FAIL with Pydantic extra fields rejected or missing attributes.

- [ ] **Step 3: Add schema fields**

Modify `shared/manifest_schema.py` `PartRecord` to include these fields after `features_json`:

```python
    inspection_json: str | None = None
    drawing_svg: str | None = None
    drawing_dxf: str | None = None
    drawing_png: str | None = None
    drawing_dims_json: str | None = None
    drawing_lint_json: str | None = None
```

- [ ] **Step 4: Add dependencies**

Modify `pyproject.toml` dependencies to include:

```toml
  "build123d-drafting-helpers>=0.10.0",
  "defusedxml>=0.7.1",
  "resvg-py",
```

Keep the existing dependencies unchanged.

- [ ] **Step 5: Run schema test to verify it passes**

Run:

```bash
pytest shared/tests/test_manifest_schema_v3.py::test_part_record_accepts_drawing_and_inspection_artifacts -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml shared/manifest_schema.py shared/tests/test_manifest_schema_v3.py
git commit -m "feat: add CAD artifact schema fields"
```

---

### Task 2: Geometry Inspection Module

**Files:**
- Create: `agents/cad/inspection.py`
- Create: `agents/cad/tests/test_inspection.py`

**Interfaces:**
- Consumes: `agents.cad.dimensioner.extract_features(shape) -> Features`.
- Produces: `inspect_shape(shape: Any, *, label: str = "model") -> dict[str, Any]`.
- Produces: `write_inspection(shape: Any, path: Path, *, label: str = "model") -> tuple[dict[str, Any], list[str]]`.

- [ ] **Step 1: Write failing inspection tests**

Create `agents/cad/tests/test_inspection.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_inspect_shape_reports_measure_topology_and_features():
    import build123d as b3d

    from agents.cad.inspection import inspect_shape

    shape = b3d.Box(30, 20, 10) - b3d.Cylinder(radius=2.0, height=30)
    report = inspect_shape(shape, label="bracket")

    assert report["schema_version"] == 1
    assert report["label"] == "bracket"
    assert report["measure"]["volume_mm3"] > 0
    assert report["measure"]["area_mm2"] > 0
    assert report["measure"]["bbox_mm"] == pytest.approx({"x": 30.0, "y": 20.0, "z": 10.0})
    assert report["measure"]["topology"]["faces"] > 0
    assert report["measure"]["topology"]["edges"] > 0
    assert report["measure"]["topology"]["vertices"] > 0
    assert isinstance(report["measure"]["face_inventory"], list)
    assert report["features"]["holes_summary"] == [{"diameter_mm": 4.0, "count": 1}]
    assert report["features"]["holes"][0]["diameter_mm"] == pytest.approx(4.0, abs=0.01)
    assert "warnings" in report


def test_write_inspection_writes_stable_json(tmp_path: Path):
    import build123d as b3d

    from agents.cad.inspection import write_inspection

    out = tmp_path / "inspection.json"
    report, warnings = write_inspection(b3d.Box(5, 4, 3), out, label="box")

    assert warnings == []
    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded == report
    assert loaded["label"] == "box"
    assert loaded["measure"]["bbox_mm"] == {"x": 5.0, "y": 4.0, "z": 3.0}
```

- [ ] **Step 2: Run inspection tests to verify they fail**

Run:

```bash
pytest agents/cad/tests/test_inspection.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'agents.cad.inspection'`.

- [ ] **Step 3: Implement inspection module**

Create `agents/cad/inspection.py`:

```python
"""Structured geometry inspection for CAD run artifacts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.cad.dimensioner import extract_features


def _round(value: float, ndigits: int = 4) -> float:
    return round(float(value), ndigits)


def _bbox_dict(shape: Any) -> dict[str, float]:
    bbox = shape.bounding_box()
    return {
        "x": _round(bbox.size.X, 3),
        "y": _round(bbox.size.Y, 3),
        "z": _round(bbox.size.Z, 3),
    }


def _center_dict(shape: Any) -> dict[str, float]:
    bbox = shape.bounding_box()
    center = bbox.center()
    return {
        "x": _round(center.X, 3),
        "y": _round(center.Y, 3),
        "z": _round(center.Z, 3),
    }


def _topology(shape: Any) -> dict[str, int]:
    return {
        "faces": len(shape.faces()),
        "edges": len(shape.edges()),
        "vertices": len(shape.vertices()),
    }


def _face_inventory(shape: Any) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for face in shape.faces():
        key = str(getattr(face, "geom_type", None) or type(face).__name__)
        area = _round(getattr(face, "area", 0.0), 4)
        entry = grouped.setdefault(key, {"type": key, "count": 0, "area_mm2": 0.0})
        entry["count"] += 1
        entry["area_mm2"] = _round(entry["area_mm2"] + area, 4)
    return sorted(grouped.values(), key=lambda item: item["type"])


def _features(shape: Any) -> tuple[dict[str, Any], list[str]]:
    features = extract_features(shape)
    return (
        {
            "holes": [
                {
                    "diameter_mm": h.diameter_mm,
                    "depth_mm": h.depth_mm,
                    "center": list(h.center),
                    "axis": list(h.axis),
                }
                for h in features.holes
            ],
            "fillets": [
                {"radius_mm": f.radius_mm, "edge_length_mm": f.edge_length_mm}
                for f in features.fillets
            ],
            "holes_summary": [
                {"diameter_mm": h.diameter_mm, "count": h.count}
                for h in features.holes_summary
            ],
            "fillets_summary": [
                {"radius_mm": f.radius_mm, "count": f.count}
                for f in features.fillets_summary
            ],
        },
        list(features.warnings),
    )


def inspect_shape(shape: Any, *, label: str = "model") -> dict[str, Any]:
    feature_report, warnings = _features(shape)
    return {
        "schema_version": 1,
        "label": label,
        "measure": {
            "volume_mm3": _round(shape.volume, 4),
            "area_mm2": _round(shape.area, 4),
            "bbox_mm": _bbox_dict(shape),
            "center_mm": _center_dict(shape),
            "topology": _topology(shape),
            "face_inventory": _face_inventory(shape),
        },
        "features": feature_report,
        "warnings": warnings,
    }


def write_inspection(
    shape: Any,
    path: Path,
    *,
    label: str = "model",
) -> tuple[dict[str, Any], list[str]]:
    report = inspect_shape(shape, label=label)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report, list(report.get("warnings", []))
```

- [ ] **Step 4: Run inspection tests to verify they pass**

Run:

```bash
pytest agents/cad/tests/test_inspection.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add agents/cad/inspection.py agents/cad/tests/test_inspection.py
git commit -m "feat: add CAD inspection reports"
```

---

### Task 3: Drawing Module

**Files:**
- Create: `agents/cad/drawing.py`
- Create: `agents/cad/tests/test_drawing.py`

**Interfaces:**
- Produces: `DrawingArtifacts` dataclass.
- Produces: `write_drawing(shape: Any, out_dir: Path, *, title: str, number: str = "") -> DrawingArtifacts`.
- Consumes: `build123d_drafting.make_drawing` when installed through project dependencies.

- [ ] **Step 1: Write failing drawing tests**

Create `agents/cad/tests/test_drawing.py`:

```python
from __future__ import annotations

import json
from pathlib import Path


def test_write_drawing_writes_artifacts(tmp_path: Path):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(
        b3d.Box(20, 12, 6),
        tmp_path,
        title="BOX",
        number="RUN-001",
    )

    assert artifacts.svg == tmp_path / "drawing.svg"
    assert artifacts.dxf == tmp_path / "drawing.dxf"
    assert artifacts.png == tmp_path / "drawing.png"
    assert artifacts.lint_json == tmp_path / "drawing-lint.json"
    assert artifacts.svg.exists() and artifacts.svg.stat().st_size > 100
    assert artifacts.dxf.exists() and artifacts.dxf.stat().st_size > 100
    assert artifacts.png.exists() and artifacts.png.stat().st_size > 100
    assert artifacts.lint_json.exists()
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))
    assert lint["schema_version"] == 1
    assert lint["svg_exists"] is True
    assert lint["dxf_exists"] is True
    assert lint["png_exists"] is True
    assert isinstance(artifacts.warnings, tuple)


def test_lint_json_records_parseable_svg(tmp_path: Path):
    import build123d as b3d

    from agents.cad.drawing import write_drawing

    artifacts = write_drawing(b3d.Box(8, 8, 4), tmp_path, title="SMALL")
    lint = json.loads(artifacts.lint_json.read_text(encoding="utf-8"))

    assert lint["svg_parseable"] is True
    assert lint["svg_bytes"] == artifacts.svg.stat().st_size
    assert lint["png_bytes"] == artifacts.png.stat().st_size
```

- [ ] **Step 2: Run drawing tests to verify they fail**

Run:

```bash
pytest agents/cad/tests/test_drawing.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'agents.cad.drawing'`.

- [ ] **Step 3: Implement drawing module**

Create `agents/cad/drawing.py`:

```python
"""Engineering drawing artifact generation for CAD runs."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from defusedxml.ElementTree import parse as parse_xml


@dataclass(frozen=True, slots=True)
class DrawingArtifacts:
    svg: Path | None
    dxf: Path | None
    png: Path | None
    dims_json: Path | None
    lint_json: Path | None
    warnings: tuple[str, ...]


def _rasterize_svg(svg_path: Path, png_path: Path) -> None:
    import resvg_py

    svg = svg_path.read_text(encoding="utf-8")
    svg = re.sub(
        r'(width|height)="([\d.]+)(mm|cm|in)"',
        r'\1="\2"',
        svg,
        count=2,
    )
    png_bytes = bytes(
        resvg_py.svg_to_bytes(
            svg_string=svg,
            width=1200,
            background="#ffffff",
        )
    )
    png_path.write_bytes(png_bytes)


def _lint(svg_path: Path, dxf_path: Path, png_path: Path, dims_path: Path | None) -> dict[str, Any]:
    warnings: list[str] = []
    svg_parseable = False
    if svg_path.exists():
        try:
            parse_xml(svg_path)
            svg_parseable = True
        except Exception as exc:
            warnings.append(f"svg parse failed: {type(exc).__name__}: {exc}")
    else:
        warnings.append("drawing.svg missing")

    if not dxf_path.exists():
        warnings.append("drawing.dxf missing")
    if not png_path.exists():
        warnings.append("drawing.png missing")

    return {
        "schema_version": 1,
        "svg_exists": svg_path.exists(),
        "dxf_exists": dxf_path.exists(),
        "png_exists": png_path.exists(),
        "dims_json_exists": bool(dims_path and dims_path.exists()),
        "svg_parseable": svg_parseable,
        "svg_bytes": svg_path.stat().st_size if svg_path.exists() else 0,
        "dxf_bytes": dxf_path.stat().st_size if dxf_path.exists() else 0,
        "png_bytes": png_path.stat().st_size if png_path.exists() else 0,
        "warnings": warnings,
    }


def write_drawing(
    shape: Any,
    out_dir: Path,
    *,
    title: str,
    number: str = "",
) -> DrawingArtifacts:
    from build123d_drafting import make_drawing

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / "drawing"
    svg_path = out_dir / "drawing.svg"
    dxf_path = out_dir / "drawing.dxf"
    png_path = out_dir / "drawing.png"
    dims_path = out_dir / "drawing.dims.json"
    lint_path = out_dir / "drawing-lint.json"

    warnings: list[str] = []
    make_drawing(
        shape,
        out=str(stem),
        title=title,
        number=number,
        tolerance="ISO 2768-m",
        drawn_by="Millwright",
    )

    _rasterize_svg(svg_path, png_path)

    if not dims_path.exists():
        dims_path.write_text(
            json.dumps({"schema_version": 1, "annotations": {}}, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        warnings.append("drawing annotation sidecar was not produced by drafting helper")

    lint = _lint(svg_path, dxf_path, png_path, dims_path)
    warnings.extend(lint["warnings"])
    lint_path.write_text(json.dumps(lint, indent=2, sort_keys=True), encoding="utf-8")

    return DrawingArtifacts(
        svg=svg_path if svg_path.exists() else None,
        dxf=dxf_path if dxf_path.exists() else None,
        png=png_path if png_path.exists() else None,
        dims_json=dims_path if dims_path.exists() else None,
        lint_json=lint_path,
        warnings=tuple(warnings),
    )
```

- [ ] **Step 4: Run drawing tests to verify they pass**

Run:

```bash
pytest agents/cad/tests/test_drawing.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add agents/cad/drawing.py agents/cad/tests/test_drawing.py
git commit -m "feat: add CAD drawing artifacts"
```

---

### Task 4: Full CAD Runner Top-Level Integration

**Files:**
- Modify: `agents/cad/runner.py:913-934`
- Modify: `agents/cad/runner.py:989-1011`
- Modify: `agents/cad/runner.py:1073-1083`
- Create: `agents/cad/tests/test_runner_drawing_exports.py`

**Interfaces:**
- Consumes: `write_inspection(shape, path, label="model")` from Task 2.
- Consumes: `write_drawing(shape, out_dir, title=..., number=...)` from Task 3.
- Produces: `_write_analysis_artifacts(shape, out_dir, *, label, title, number, drawings) -> tuple[dict[str, str], list[str]]`.

- [ ] **Step 1: Write failing top-level runner test**

Create `agents/cad/tests/test_runner_drawing_exports.py`:

```python
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

REPO_ROOT = Path(__file__).resolve().parents[3]


def _run(project_root: Path, *extra_args: str) -> dict:
    runner = REPO_ROOT / "agents" / "cad" / "runner.py"
    env = {**os.environ, "MPLCONFIGDIR": str(project_root / "_mplconfig")}
    (project_root / "_mplconfig").mkdir(exist_ok=True)
    proc = subprocess.run(
        [sys.executable, str(runner), "--project", str(project_root), *extra_args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.stdout.strip(), proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "p"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(dedent("""
        from build123d import Box, Part
        result = Part() + Box(20, 12, 6)
    """), encoding="utf-8")
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "project_name": "p",
        "agents": {},
        "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }), encoding="utf-8")
    return project


def test_runner_writes_top_level_inspection_and_drawing_artifacts(tmp_path: Path):
    project = _project(tmp_path)
    report = _run(project)

    assert report["status"] in {"ok", "ok-with-warnings"}
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        path = Path(report["exports"][key])
        assert path.is_absolute()
        assert path.exists(), key

    manifest = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
    exports = manifest["agents"]["cad"]["exports"]
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert not Path(exports[key]).is_absolute()
        assert (project / exports[key]).exists(), key


def test_runner_no_drawings_keeps_inspection_and_skips_drawing_files(tmp_path: Path):
    project = _project(tmp_path)
    report = _run(project, "--no-drawings")

    assert report["status"] in {"ok", "ok-with-warnings"}
    assert Path(report["exports"]["inspection_json"]).exists()
    assert "drawing_svg" not in report["exports"]
    assert "drawing_png" not in report["exports"]
```

- [ ] **Step 2: Run top-level runner tests to verify they fail**

Run:

```bash
pytest agents/cad/tests/test_runner_drawing_exports.py::test_runner_writes_top_level_inspection_and_drawing_artifacts agents/cad/tests/test_runner_drawing_exports.py::test_runner_no_drawings_keeps_inspection_and_skips_drawing_files -v
```

Expected: FAIL because runner has no `--no-drawings` flag and no new export keys.

- [ ] **Step 3: Add runner helper**

Modify `agents/cad/runner.py` near `_export()`:

```python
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

    try:
        from agents.cad.inspection import write_inspection

        inspection_path = out_dir / "inspection.json"
        _report, inspection_warnings = write_inspection(shape, inspection_path, label=label)
        exports["inspection_json"] = str(inspection_path)
        warnings.extend(f"inspection {label}: {w}" for w in inspection_warnings)
    except Exception as exc:
        warnings.append(f"inspection {label}: {type(exc).__name__}: {exc}")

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
```

- [ ] **Step 4: Add drawing CLI flags**

Modify `main()` parser after `--step`:

```python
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
```

- [ ] **Step 5: Wire top-level artifacts after `_export()`**

Modify the export block in `main()` after `_export(...)` succeeds:

```python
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
```

Place this before `shutil.copy2(model_path, run_dir / "model.py")`. Add `artifact_warnings: list[str] = []` near `errors = _validate(shape)`, and append `artifact_warnings` to `warning_labels` before creating `CadAgentRecord`:

```python
    warning_labels.extend(artifact_warnings)
```

Do not append drawing or inspection warnings to `errors`; that would incorrectly fail an otherwise valid CAD run.

- [ ] **Step 6: Run top-level runner tests to verify they pass**

Run:

```bash
pytest agents/cad/tests/test_runner_drawing_exports.py::test_runner_writes_top_level_inspection_and_drawing_artifacts agents/cad/tests/test_runner_drawing_exports.py::test_runner_no_drawings_keeps_inspection_and_skips_drawing_files -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add agents/cad/runner.py agents/cad/tests/test_runner_drawing_exports.py
git commit -m "feat: wire CAD drawing artifacts"
```

---

### Task 5: Per-Part Drawing and Inspection Integration

**Files:**
- Modify: `agents/cad/runner.py:288-331`
- Modify: `agents/cad/runner.py:334-448`
- Modify: `agents/cad/tests/test_runner_drawing_exports.py`
- Modify: `agents/cad/tests/test_runner_part_flag.py:100-161`

**Interfaces:**
- Consumes: `_write_analysis_artifacts(...)` from Task 4.
- Produces: `_export_part(..., drawings: bool = True) -> tuple[dict[str, str], DimFeatures, list[str]]` with new artifact keys in `exports`.
- Produces: `PartRecord` values with optional drawing/inspection fields.

- [ ] **Step 1: Add failing per-part integration tests**

Append to `agents/cad/tests/test_runner_drawing_exports.py`:

```python
def test_runner_writes_per_part_inspection_and_drawing_artifacts(tmp_path: Path):
    project = tmp_path / "assembly"
    (project / "cad").mkdir(parents=True)
    (project / "cad" / "model.py").write_text(dedent("""
        from build123d import Box, Part, Pos
        from agents.cad.parts import build_assembly

        def _body():
            p = Part() + Box(20, 12, 6)
            p.label = "body"
            return p

        def _lid():
            p = (Part() + Box(20, 12, 2)).moved(Pos(0, 0, 4))
            p.label = "lid"
            return p

        result = _body()

        def assemble():
            return build_assembly([_body(), _lid()])
    """), encoding="utf-8")
    (project / "manifest.json").write_text(json.dumps({
        "schema_version": 1,
        "project_name": "assembly",
        "agents": {},
        "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }), encoding="utf-8")

    report = _run(project)
    assert report["status"] in {"ok", "ok-with-warnings"}
    manifest = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
    parts = manifest["agents"]["cad"]["parts"]
    assert set(parts) == {"body", "lid"}
    for rec in parts.values():
        for key in (
            "inspection_json",
            "drawing_svg",
            "drawing_dxf",
            "drawing_png",
            "drawing_dims_json",
            "drawing_lint_json",
        ):
            assert key in rec
            assert rec[key]
            assert not Path(rec[key]).is_absolute()
            assert (project / rec[key]).exists(), key
```

Append to `agents/cad/tests/test_runner_part_flag.py`:

```python
def test_part_flag_copies_drawing_and_inspection_for_skipped_parts(project: Path):
    first = _run(project)
    assert first["status"] == "ok", first
    manifest1 = json.loads((project / "manifest.json").read_text())
    lid_before = manifest1["agents"]["cad"]["parts"]["lid"]

    second = _run(project, "--part", "body")
    assert second["status"] == "ok", second
    manifest2 = json.loads((project / "manifest.json").read_text())
    lid_after = manifest2["agents"]["cad"]["parts"]["lid"]

    assert lid_after["regenerated"] is False
    for key in (
        "inspection_json",
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert lid_before[key]
        assert lid_after[key]
        assert (project / lid_after[key]).exists(), key
```

- [ ] **Step 2: Run per-part tests to verify they fail**

Run:

```bash
pytest agents/cad/tests/test_runner_drawing_exports.py::test_runner_writes_per_part_inspection_and_drawing_artifacts agents/cad/tests/test_runner_part_flag.py::test_part_flag_copies_drawing_and_inspection_for_skipped_parts -v
```

Expected: FAIL because per-part records do not include new artifact keys.

- [ ] **Step 3: Extend `_export_part` signature and implementation**

Modify `_export_part` signature:

```python
def _export_part(shape, out_dir: Path, section: Any = None,
                 with_step: bool = False, drawings: bool = True,
                 title: str = "PART", number: str = "") -> tuple[dict[str, str], DimFeatures, list[str]]:
```

After the existing section render block and before `extract_features(shape)`, add:

```python
    analysis_exports, analysis_warnings = _write_analysis_artifacts(
        shape,
        out_dir,
        label=out_dir.name,
        title=title,
        number=number,
        drawings=drawings,
    )
    exports.update(analysis_exports)
```

After `warnings = list(features.warnings)`, add:

```python
    warnings.extend(analysis_warnings)
```

- [ ] **Step 4: Pass drawing options from `_run_per_part_exports`**

Modify `_run_per_part_exports` signature:

```python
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
```

Update the `_export_part` call:

```python
                exports, features, part_warnings = _export_part(
                    lp.shape,
                    part_dir,
                    section,
                    with_step=with_step,
                    drawings=drawings,
                    title=lp.name.upper(),
                    number=run_dir.name,
                )
```

Update the call in `main()`:

```python
            with_step=args.step or freecad_needs_step,
            drawings=args.drawings,
```

- [ ] **Step 5: Copy drawing artifacts for skipped parts**

Extend the copied filenames tuple in `_run_per_part_exports`:

```python
            for fname in (
                "model.stl", "model.step", "preview.png",
                "preview-shaded.png", "preview-retail.png",
                "preview-section.png", "features.json",
                "inspection.json", "drawing.svg", "drawing.dxf",
                "drawing.png", "drawing.dims.json", "drawing-lint.json",
            ):
```

After copied export reconstruction for `features_json_path`, add:

```python
            if (part_dir / "inspection.json").exists():
                exports["inspection_json"] = str(part_dir / "inspection.json")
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
```

- [ ] **Step 6: Populate new `PartRecord` fields**

Modify `PartRecord(...)` construction:

```python
            inspection_json=exports.get("inspection_json"),
            drawing_svg=exports.get("drawing_svg"),
            drawing_dxf=exports.get("drawing_dxf"),
            drawing_png=exports.get("drawing_png"),
            drawing_dims_json=exports.get("drawing_dims_json"),
            drawing_lint_json=exports.get("drawing_lint_json"),
```

Place those after `features_json=features_json_path`.

- [ ] **Step 7: Update manifest path test field list**

In `agents/cad/tests/test_runner_part_flag.py::test_manifest_artifact_paths_are_project_relative`, extend the field tuple:

```python
        for field in (
            "stl", "step", "png", "png_shaded", "features_json",
            "inspection_json", "drawing_svg", "drawing_dxf", "drawing_png",
            "drawing_dims_json", "drawing_lint_json",
        ):
```

- [ ] **Step 8: Run per-part tests to verify they pass**

Run:

```bash
pytest agents/cad/tests/test_runner_drawing_exports.py::test_runner_writes_per_part_inspection_and_drawing_artifacts agents/cad/tests/test_runner_part_flag.py::test_part_flag_copies_drawing_and_inspection_for_skipped_parts agents/cad/tests/test_runner_part_flag.py::test_manifest_artifact_paths_are_project_relative -v
```

Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add agents/cad/runner.py agents/cad/tests/test_runner_drawing_exports.py agents/cad/tests/test_runner_part_flag.py
git commit -m "feat: add per-part drawing artifacts"
```

---

### Task 6: CAD-mini Inspection and Drawing Flag

**Files:**
- Modify: `agents/cad_mini/runner.py:317-330`
- Modify: `agents/cad_mini/runner.py:391-463`
- Modify: `agents/cad_mini/tests/test_runner_no_png.py`
- Create: `agents/cad_mini/tests/test_runner_drawings_flag.py`

**Interfaces:**
- Consumes: `write_inspection(shape, path, label="model")` from Task 2.
- Consumes: `write_drawing(shape, out_dir, title=..., number=...)` from Task 3 when `--drawings` is passed.
- Produces: CAD-mini `report["exports"]["inspection_json"]` by default.
- Produces: CAD-mini drawing export keys only when `--drawings` is passed.

- [ ] **Step 1: Update no-image default test**

Modify `agents/cad_mini/tests/test_runner_no_png.py` helper to keep rejecting drawings by default while allowing `inspection.json`:

```python
def _assert_no_image_artifacts(run_dir: Path) -> None:
    for ext in ("png", "gif", "jpg", "jpeg", "svg", "dxf"):
        matches = list(run_dir.rglob(f"*.{ext}"))
        assert not matches, f"unexpected {ext} artifact(s): {matches}"
```

Add assertions to both tests:

```python
    assert "inspection_json" in report["exports"]
    assert Path(report["exports"]["inspection_json"]).exists()
```

- [ ] **Step 2: Add failing CAD-mini drawings flag test**

Create `agents/cad_mini/tests/test_runner_drawings_flag.py`:

```python
from __future__ import annotations

from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def test_cad_mini_drawings_flag_writes_drawing_artifacts(single_part_project: Path):
    report = run_cad_mini(single_part_project, "--drawings")
    exports = report["exports"]

    assert Path(exports["inspection_json"]).exists()
    for key in (
        "drawing_svg",
        "drawing_dxf",
        "drawing_png",
        "drawing_dims_json",
        "drawing_lint_json",
    ):
        assert key in exports
        assert Path(exports[key]).exists(), key
```

- [ ] **Step 3: Run CAD-mini tests to verify they fail**

Run:

```bash
pytest agents/cad_mini/tests/test_runner_no_png.py agents/cad_mini/tests/test_runner_drawings_flag.py -v
```

Expected: FAIL because CAD-mini does not write inspection JSON and does not accept `--drawings`.

- [ ] **Step 4: Add CAD-mini parser flag**

Modify `agents/cad_mini/runner.py` parser after `--render`:

```python
    parser.add_argument("--drawings", action="store_true",
                        help="Also write build123d-drafting drawing artifacts. "
                             "Off by default for cad-mini.")
```

- [ ] **Step 5: Write CAD-mini inspection and optional drawings**

After `_export(shape, run_dir, with_step=args.step)` succeeds, add:

```python
        from agents.cad.inspection import write_inspection

        inspection_path = run_dir / "inspection.json"
        _inspection, inspection_warnings = write_inspection(shape, inspection_path, label="model")
        report["exports"]["inspection_json"] = str(inspection_path)
        report.setdefault("warnings", []).extend(f"inspection: {w}" for w in inspection_warnings)
        if args.drawings:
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
```

Keep this inside the existing `try` block so export setup failures are reported through the existing error path. Do not append drawing or inspection warnings to `errors`; CAD-mini must not fail solely because optional drawing evidence warned.

- [ ] **Step 6: Run CAD-mini tests to verify they pass**

Run:

```bash
pytest agents/cad_mini/tests/test_runner_no_png.py agents/cad_mini/tests/test_runner_drawings_flag.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add agents/cad_mini/runner.py agents/cad_mini/tests/test_runner_no_png.py agents/cad_mini/tests/test_runner_drawings_flag.py
git commit -m "feat: add cad-mini inspection artifacts"
```

---

### Task 7: Final Focused Verification

**Files:**
- No planned source changes.

**Interfaces:**
- Consumes all prior task outputs.
- Produces final evidence that focused behavior works together.

- [ ] **Step 1: Run focused schema tests**

Run:

```bash
pytest shared/tests/test_manifest_schema_v3.py::test_part_record_accepts_drawing_and_inspection_artifacts -v
```

Expected: PASS.

- [ ] **Step 2: Run focused inspection and drawing module tests**

Run:

```bash
pytest agents/cad/tests/test_inspection.py agents/cad/tests/test_drawing.py -v
```

Expected: PASS.

- [ ] **Step 3: Run focused full runner tests**

Run:

```bash
pytest agents/cad/tests/test_runner_drawing_exports.py agents/cad/tests/test_runner_part_flag.py::test_part_flag_copies_drawing_and_inspection_for_skipped_parts agents/cad/tests/test_runner_part_flag.py::test_manifest_artifact_paths_are_project_relative -v
```

Expected: PASS.

- [ ] **Step 4: Run focused CAD-mini tests**

Run:

```bash
pytest agents/cad_mini/tests/test_runner_no_png.py agents/cad_mini/tests/test_runner_drawings_flag.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit final verification note if test-only fixes were needed**

If Step 1 through Step 4 required code or test edits, commit those edits:

```bash
git add shared agents pyproject.toml
git commit -m "fix: stabilize CAD drawing tests"
```

If no edits were needed, do not create an empty commit.
