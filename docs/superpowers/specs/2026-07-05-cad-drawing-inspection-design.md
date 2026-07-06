# CAD Drawing and Inspection Pipeline Design

Date: 2026-07-05
Status: Approved design direction, pending user review of this written spec

## Summary

Millwright should add a combined vertical slice that upgrades CAD run evidence from static preview images to first-class drawing and geometry inspection artifacts. The first implementation should generate inspection reports and build123d-drafting based drawings for both the top-level model and every labeled part, while preserving the existing f3d shaded previews and current manufacturing checks.

The goal is not to turn Millwright into build123d-mcp. Millwright remains a project-oriented CLI harness with manifest updates, material profiles, assembly checks, FreeCAD fit tests, and per-run artifacts. The build123d-mcp comparison shows two improvements worth adopting: inspectable engineering drawings and richer geometry evidence.

## Current Local Behavior

Millwright currently executes `model.py` with `exec()` inside the runner, validates the returned `Part`, `Solid`, or `Compound`, writes STL/optional STEP files, emits preview PNGs, runs checks, and updates the manifest.

Relevant current contracts:

- `agents/cad/runner.py` loads `result` or `build()` and validates the object type.
- `agents/cad/render.py` creates `preview.png` as a matplotlib line-art sheet and shaded previews through f3d.
- `agents/cad/dimensioner.py` extracts holes and fillets for summaries and sidecars.
- `agents/cad/README.md` requires visual review of generated previews before claiming CAD completion.
- `agents/cad/plan_render` is a separate schematic HTML/SVG planning renderer and should remain separate from CAD artifact generation.

## Upstream Lessons from build123d-mcp

The useful upstream patterns are:

1. Treat drawings as first-class outputs, not screenshots.
2. Use build123d `ExportSVG` / `ExportDXF` and `build123d-drafting-helpers` for drawings.
3. Rasterize SVG drawings with `resvg-py` for consistent PNG review.
4. Persist sidecar metadata so labels and annotations can be inspected after SVG export.
5. Add drawing lint to catch label mismatches, overlaps, page overflow, and structural SVG problems.
6. Use richer geometry inspection as the substrate for drawing callouts and acceptance checks.

Patterns not in first scope:

- Persistent MCP server sessions.
- Live viewer socket.
- Full sandbox and worker process architecture.
- HTTP transport.
- Part-library tools.
- Full build123d-mcp tool surface.

Those are valid future options, but they are not required for the first high-value CLI improvement.

## Goals

1. Generate reproducible engineering drawing artifacts for CAD runs.
2. Generate structured geometry inspection data for the top-level model and every labeled part.
3. Wire drawing and inspection artifacts into the run report and manifest.
4. Preserve existing preview, export, material profile, static, assembly, printability, geometry, wall, and FreeCAD behavior.
5. Add high-signal tests around artifacts and contracts.
6. Keep the first slice narrow enough to land without a broad architectural rewrite.

## Non-goals

1. Replace f3d shaded previews.
2. Replace `agents/cad/plan_render` schematic planning screens.
3. Replace all current checks with upstream build123d-mcp tools.
4. Add a persistent session or MCP server.
5. Add sandboxing in this slice.
6. Build full automatic GD&T or production-certified drawings.
7. Remove existing `preview.png` compatibility in the same change.

## Proposed Artifact Contract

For each successful full CAD run, write top-level artifacts under the run directory:

```text
cad/runs/<run>/
  inspection.json
  drawing.svg
  drawing.dxf
  drawing.png
  drawing.dims.json
  drawing-lint.json
  preview.png
  preview-shaded.png
  preview-retail.png
  preview-section.png
```

For each labeled part, write matching artifacts under the part directory:

```text
cad/runs/<run>/parts/<name>/
  inspection.json
  drawing.svg
  drawing.dxf
  drawing.png
  drawing.dims.json
  drawing-lint.json
  model.stl
  model.step
  preview.png
  preview-shaded.png
  preview-retail.png
  preview-section.png
  features.json
```

`preview.png` remains the current matplotlib line-art sheet for compatibility. The first implementation may additionally expose `drawing.png` as the preferred engineering drawing preview. A later cleanup may rename `preview.png` to `preview-lineart.png`, but this spec does not require that cutover.

## Manifest Contract

Extend `CadAgentRecord.exports` with top-level drawing and inspection paths when present:

```json
{
  "inspection_json": "cad/current/inspection.json",
  "drawing_svg": "cad/current/drawing.svg",
  "drawing_dxf": "cad/current/drawing.dxf",
  "drawing_png": "cad/current/drawing.png",
  "drawing_dims_json": "cad/current/drawing.dims.json",
  "drawing_lint_json": "cad/current/drawing-lint.json"
}
```

Extend each `parts.<name>` record with analogous paths if the schema already permits extra export fields. If the schema does not permit them, add typed optional fields rather than stuffing them into untyped metadata.

## Inspection Module

Add `agents/cad/inspection.py` as the single local source of truth for structured inspection.

Initial API:

```python
def inspect_shape(shape: Any, *, label: str = "model") -> InspectionReport: ...
def write_inspection(shape: Any, path: Path, *, label: str = "model") -> tuple[InspectionReport, list[str]]: ...
```

Initial report fields:

```json
{
  "schema_version": 1,
  "label": "model",
  "measure": {
    "volume_mm3": 0.0,
    "area_mm2": 0.0,
    "bbox_mm": {"x": 0.0, "y": 0.0, "z": 0.0},
    "center_mm": {"x": 0.0, "y": 0.0, "z": 0.0},
    "topology": {"faces": 0, "edges": 0, "vertices": 0},
    "face_inventory": []
  },
  "features": {
    "holes": [],
    "fillets": [],
    "holes_summary": [],
    "fillets_summary": []
  },
  "warnings": []
}
```

The first slice should reuse `agents.cad.dimensioner.extract_features()` for holes and fillets. It should add face inventory and surface area if straightforward through OCP/build123d APIs. Countersinks, bosses, hole patterns, cross-sections, center of mass, and inertia are future extensions unless they are cheap to adapt cleanly.

Inspection must never mask a successful run. Failures to produce optional inspection details should be recorded as warnings unless the entire JSON cannot be written.

## Drawing Module

Add `agents/cad/drawing.py`.

Initial API:

```python
def write_drawing(shape: Any, out_dir: Path, *, title: str, number: str = "") -> DrawingArtifacts: ...
```

`DrawingArtifacts` should include:

```python
@dataclass(frozen=True, slots=True)
class DrawingArtifacts:
    svg: Path | None
    dxf: Path | None
    png: Path | None
    dims_json: Path | None
    lint_json: Path | None
    warnings: tuple[str, ...]
```

Implementation path:

1. Prefer `build123d_drafting.make_drawing()` or `build_drawing()` for the drawing.
2. Write SVG and DXF to the output directory.
3. Rasterize SVG to PNG using `resvg-py`.
4. Save annotation metadata to `.dims.json` when available.
5. Run local drawing lint and write `drawing-lint.json`.
6. Return warnings instead of failing the whole CAD run for drawing quality issues in the first slice.

Drawing generation failures should be warning-level initially. The core CAD run should still succeed if geometry and existing checks pass. After drawing quality stabilizes, selected drawing failures can become blockers.

## Drawing Lint

Add minimal local lint in `agents/cad/drawing.py` or `agents/cad/drawing_lint.py`.

First checks:

1. SVG exists and parses under defused XML.
2. SVG has nonzero path/shape content.
3. PNG exists and is larger than a tiny threshold.
4. DXF exists and is larger than a tiny threshold.
5. `.dims.json` exists when drawing metadata is produced.
6. Lint report records warnings from the drafting helper if exposed.

Future checks:

1. Label value differs from measured length.
2. Annotation overlap.
3. Annotation out of page bounds.
4. Feature count mismatch between inspection and drawing callouts.
5. Native SVG text where path glyphs are expected.

## Runner Integration

Integrate after model export and per-part export, before final report status is printed.

Top-level flow:

1. Build and validate shape.
2. Export existing model artifacts.
3. Write top-level inspection.
4. Write top-level drawing artifacts.
5. Build assembly if present.
6. Export labeled parts as today.
7. For each labeled part, write inspection and drawing artifacts.
8. Run existing checks.
9. Add artifact paths and warnings to report.
10. Update manifest.

Per-part behavior should respect `--part` caching. If a part is copied from the previous successful run, its drawing and inspection artifacts should be copied with it when present. Missing copied drawing artifacts should not fail the run in the first slice, but should be recorded as warnings.

## CLI Flags

Add to full CAD runner:

```text
--drawings / --no-drawings
```

Default: drawings enabled for `millwright-cad`.

Add to CAD-mini only if simple:

```text
--drawings
```

Default: drawings disabled for `millwright-cad-mini`, preserving its stripped workflow.

Do not add an inspection flag in the first slice. Inspection JSON should always be produced because it is small, textual, and useful for checks.

## Dependency Changes

Add dependencies:

```toml
build123d-drafting-helpers>=0.10.0
resvg-py
```

Consider adding `defusedxml>=0.7.1` if lint parses SVG files.

Keep existing `cairosvg` until confirmed unused. Do not remove dependencies in this slice unless tests prove they are obsolete.

## Error Handling

Drawing and inspection phases should return structured warnings. They should not raise through the runner unless:

1. The output directory cannot be created.
2. JSON serialization fails for required `inspection.json`.
3. A bug in runner integration corrupts existing required exports.

Warnings should be appended to the same report warning path used for other non-blocking findings.

## Tests

Add focused tests only. Do not run project-wide suites for implementation-agent validation.

Required tests:

1. `agents/cad/tests/test_inspection.py`
   - simple box produces volume, bbox, topology, face inventory, and features keys.
   - holed part includes hole summary through existing dimensioner.
   - inspection write produces stable JSON.

2. `agents/cad/tests/test_drawing.py`
   - simple box drawing writes SVG, DXF, PNG, lint JSON.
   - SVG parses.
   - PNG is nontrivial size.
   - missing drafting dependency degrades to warnings without crashing if import is guarded, or test environment includes dependency and no guard is needed.

3. `agents/cad/checks/tests/test_runner_drawing_exports.py` or nearby runner integration test
   - CAD runner report includes drawing and inspection paths.
   - manifest exports include drawing and inspection paths.
   - per-part records include drawing and inspection paths for labeled assemblies.

4. `agents/cad_mini/tests/test_runner_no_drawings_default.py`
   - CAD-mini remains no-drawing by default.

## Migration and Compatibility

Backward compatibility rules:

1. Existing `preview.png` remains.
2. Existing `features.json` remains.
3. Existing manifest fields remain.
4. Existing scripts `millwright-cad` and `millwright-cad-mini` remain.
5. Existing full CAD runs succeed if drawing generation warns but does not fail.

Clean cutover can happen later after generated drawings are stable across real projects.

## Open Decisions Resolved

- First slice scope: top-level model plus every labeled part.
- Existing f3d previews: keep.
- Existing planning renderer: keep.
- Drawing failures: warning-level first.
- CAD-mini: drawings off by default.

## Acceptance Criteria

The implementation is complete when:

1. A successful full CAD run writes `inspection.json`, `drawing.svg`, `drawing.dxf`, `drawing.png`, `drawing.dims.json` when available, and `drawing-lint.json` for the top-level model.
2. A successful labeled assembly run writes equivalent artifacts for each labeled part.
3. The JSON report includes all written artifact paths.
4. The manifest includes normalized paths for all written top-level and per-part artifacts.
5. Existing preview and export artifacts still exist.
6. CAD-mini does not generate drawings unless explicitly requested.
7. Focused tests for inspection, drawing, runner wiring, and CAD-mini default behavior pass.

## Future Work

1. Post-export STEP re-import validity gate.
2. Rich countersink, counterbore, boss, and hole-pattern recognition.
3. Drawing label-vs-measure lint.
4. Annotation overlap and page bounds lint.
5. Shape comparison between runs.
6. Subprocess-bounded model execution and timeout.
7. Optional augura global printability report.
8. Later rename `preview.png` to `preview-lineart.png` once compatibility is managed.
