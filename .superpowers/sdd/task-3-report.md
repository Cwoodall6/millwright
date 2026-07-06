# Task 3 Report

## Tests written
- `agents/cad/tests/test_drawing.py::test_write_drawing_writes_artifacts`
- `agents/cad/tests/test_drawing.py::test_lint_json_records_parseable_svg`

## RED command/output summary
Command: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`

Result: expected failure before implementation.

Summary:
- 2 failed, 4 warnings
- Both failures were `ModuleNotFoundError: No module named 'agents.cad.drawing'` from importing `from agents.cad.drawing import write_drawing`.
- This matched the task brief's expected RED failure.

## GREEN command/output summary
Command: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`

Result: pass after implementation.

Summary:
- 2 passed, 4 warnings
- Warnings were build123d deprecation warnings from dependency import paths.

## Files changed
- `agents/cad/drawing.py`
- `agents/cad/tests/test_drawing.py`

## Commit hashes
- `b78de7a9240cc789d299e2597ff73138a083e0af` - initial drawing module and tests
- `b745f806b79987b45dfecd2caab533c1435cb1f5` - initial task report
- `9fc64b9a8f706baf638192918305a61807ef7397` - drawing generation review fixes
- `aea45f7671e83776f8bd883af67fcb4fbe33a6f9` - drawing helper API fixes

## Self-review notes
- Implemented the requested `DrawingArtifacts` dataclass and `write_drawing` interface.
- Uses the installed `build123d_drafting` helper classes directly: `Dimension`, `TitleBlock`, and `lint_drawing`.
- Rasterization uses `resvg_py.svg_to_bytes` directly, with no CairoSVG or Pillow placeholder fallback.
- Focused tests cover artifact creation through the real helper classes, parseable SVG lint, byte accounting, dependency failure behavior, and warning serialization.
- Did not implement runner integration, per-part integration, CAD-mini changes, or later task scope.

## Review fix evidence
- Removed the native projection-only fallback path so `write_drawing` requires the drawing helper module and helper classes.
- Removed the CairoSVG and Pillow rasterization fallbacks so PNG creation depends on `resvg_py.svg_to_bytes`.
- Added focused tests proving missing `build123d_drafting` and missing `resvg_py` fail instead of producing fallback artifacts.
- Added focused coverage that any `write_drawing` warnings are serialized to `drawing-lint.json`.
- Ran `uv sync --extra dev` because the worktree virtualenv was missing `build123d-drafting-helpers` and `resvg-py`.
- Focused test command after fix: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`
- Result: 5 passed, 4 dependency deprecation warnings.

## API fix evidence
- Replaced the infeasible `build123d_drafting.make_drawing` call with the installed 0.13.0 helper classes: `Dimension`, `TitleBlock`, and `lint_drawing`.
- Drawing generation now projects the supplied shape with `shape.project_to_viewport`, exports vector artifacts with build123d `ExportSVG` and `ExportDXF`, and rasterizes SVG to PNG with `resvg_py.svg_to_bytes`.
- `drawing.dims.json` now records useful metadata for `title_block`, `dim_width`, and `dim_depth`, including helper names, labels, measured lengths, title data, and placement/bounding boxes.
- `drawing-lint.json` includes a `warnings` list plus parse and byte fields: `svg_parseable`, `svg_bytes`, `dxf_bytes`, and `png_bytes`.
- Production code has no `make_drawing`, Pillow, CairoSVG, placeholder, or fallback success path.
- RED focused test command after updating tests first: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`
- RED result: 3 failed, 1 passed, 4 dependency deprecation warnings. Failures were expected `ImportError: cannot import name 'make_drawing' from 'build123d_drafting'`.
- GREEN focused test command after implementation: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`
- GREEN result: 4 passed, 4 dependency deprecation warnings.

## Final verification evidence
- Focused test command after all Task 3 fixes: `.venv/bin/pytest agents/cad/tests/test_drawing.py -v`
- Final result: 4 passed, 4 build123d dependency deprecation warnings.
