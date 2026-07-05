# agents/cad — build123d CAD harness

Parametric 3D parts → STL/STEP/PNG previews. One model per project.

## Entry point

```sh
mech cad <project>          # canonical
python agents/cad/runner.py --project projects/<name> --name <run-tag>   # direct
```

Reads: `projects/<name>/cad/model.py`. Writes: `projects/<name>/cad/runs/<tag>/`.

Run **from repo root** with `.venv` active. Never run `python model.py` standalone — it skips manifest, checks, and exports.

## Skill

For non-trivial CAD (≥ 2 parts, fasteners, off-the-shelf components, PCB integration, or anything cosmetic) under Claude Code, invoke `/cad-design`. It runs a 6-phase workflow (Interview → Gather → Research → Plan → Design → Review) and writes `guidelines.md`, `investigation.json`, `design.md` per project.

For local MoE LLM use, invoke `/cad-mini` instead — a stripped workflow that reuses this package's `parts.py` and `checks/` but forks `runner.py` to drop all rendering and per-part exports. See `agents/cad_mini/` and `.claude/skills/cad-mini/SKILL.md`.

For one-shot trivial geometry, write `model.py` and run `mech cad` directly.

## Layout

- `runner.py` — entry point. Loads `model.py`, runs checks, writes exports.
- `parts.py` — labeled-part walker + `build_assembly()` helper.
- `organic.py` — BSpline/sweep/loft helpers (pure build123d).
- `investigation.py` — validates the investigation pack (used by `mech cad-check`).
- `checks/` — geometry guardrails (overhang, bridge, intent joints, etc.).
- `plan_render/` — preview image rendering.
- `freecad_assembly.py` + `freecad/` — FreeCAD assembly fit-test bridge: hands the seated part STEPs to a `freecadcmd` subprocess that checks interference + joint motion and saves an inspectable `.FCStd`.
- `templates/` — scaffold copied into new projects (includes `labeled_assembly/` golden fixture).
- `refs/` — reference docs (see below).

## Refs

| File | When to use |
|---|---|
| `refs/prompting-guide.md` | Prompt-to-CAD intent capture, noun classification, part-vs-context rules, mechanical-domain checklist, and acceptance templates |
| `refs/build123d-cookbook.md` | Common build123d patterns (preferred first stop) |
| `refs/build123d-docs/` | Full upstream build123d RST docs - grep when cookbook misses |
| `refs/fasteners.md` | M-screw sizing, heat-set inserts |
| `refs/mechanical-primitives.md` | Standard library primitives to use before hand-modeling gears, bearings, threads, shafts, and hardware |
| `refs/print-constraints.md` | FDM defaults (overhang, bridge, layer height) |
| `refs/assembly-patterns.md` | Common mechanical patterns (snap, press-fit, hinge) |
| `refs/aesthetic-doctrine.md` | Form rules for visible parts |
| `refs/pcb-mating.md` | Consume `manifest.contract` from PCB agent |
| `refs/investigation-checklist.md` | What `mech cad-check` enforces |
| `refs/organic-shapes.md` | Pure-build123d sweep/loft/BSpline helpers for organic forms |
| `refs/parts-decomposition.md` | When to split `assemble()` into named parts |

## Intent contract

Before non-trivial geometry, classify every noun in the prompt. The
categories are `printed_part`, `reference_geometry`,
`off_the_shelf_component`, `stock_material`, `tooling_fixture`,
`manufacturing_process`, and `environment`. Any noun that could be either a
printed part or context is a clarification blocker.

The contract must name:

- printed parts that will be labeled and exported;
- not-printed references, purchased parts, stock materials, and environments;
- every mating interface and its intended fit/tolerance;
- motion ranges and joints when parts slide, rotate, hinge, snap, or thread;
- visual and dimensional acceptance criteria.

Example blocker: "0.5 in wood" may mean a stock panel, a printed test coupon,
a spacing reference, or the mating part. Do not model it as `wood_receiver`
unless the user explicitly asks for a wood/test coupon part.

Record the contract in `guidelines.md` / `design.md` for `/cad-design`, and
judge the final render against it during visual review.

## Output structure

`projects/<name>/cad/runs/<tag>/`:

- `model.stl` — single-part export (`model.step` only with `--step`)
- `assembled.stl` — multi-part assembly, written only when `assemble()` has ≥2 parts (`assembled.step` also needs `--step`)
- `parts/<name>/{model.stl,preview.png,preview-shaded.png}` — per-labeled-part exports (`model.step` with `--step`, or forced on when `assembly_steps()` is declared — the FreeCAD phase imports per-part STEPs)
- `preview.png`, `preview-shaded.png` — single-part previews. `preview.png` is a
  dimensioned line-art sheet: FRONT/RIGHT/TOP true-scale wireframes with extent
  dimension lines (mm) + hole-Ø callouts, plus a hidden-line ISO — use it to
  reference faces and dimensions when debugging
- `assembled.png`, `assembled-shaded.png` — assembly previews (multi-part only)
- `assembly.FCStd` — FreeCAD assembly of the seated parts; pairwise interference + per-step joint motion are tested in FreeCAD (blocker on failure), and the file opens for visual inspection. Requires `freecadcmd` on PATH or via `$FREECADCMD`.

Paths are surfaced via `manifest.agents.cad.exports.*` and `manifest.agents.cad.parts.<name>.*`.

## Edit loop

1. Write smallest model that could satisfy the request.
2. Run the harness from repo root.
3. Fix one error class at a time; re-run.
4. Inspect generated preview after the runner passes.
5. Done only when runner + preview both satisfy intent.

---

## Internal contracts

### Named-part contract (v2 manifest schema)

`assemble()` may return a `Part`, `Solid`, or `Compound`. Every top-level
labeled shape must carry a non-empty `.label` matching
`^[a-z][a-z0-9_]{0,31}$` and avoiding the reserved name `current` and
anything starting with `_`. Duplicate labels are a blocker.

Only the canonical Compound form is accepted:

- `Compound(label="root", children=[body, lid])` — assembly-tree form, the only form the runner accepts.
- `agents.cad.parts.build_assembly([body, lid])` — sugar for the above.
- `Compound([body, lid])` — positional form, **rejected**. build123d 0.10.0 strips `.label` from inner shapes during the TopoDS_Compound copy. The runner raises a clear error pointing at the canonical fix.

### Per-part exports

After a successful run the runner writes:

- `runs/<tag>/parts/<name>/{model.stl,preview.png,preview-shaded.png}` (+ `model.step` with `--step` or when `assembly_steps()` is declared)
- `<project>/cad/by-part/<name>` symlink → `../current/parts/<name>/model.stl`
- `manifest.agents.cad.parts[<name>]` (CadAgentRecord, schema v2)

### --part flag

`mech cad <project> --part body,lid` regenerates only the listed parts.
Unlisted parts are copied from the previous successful run. Unknown
labels are a blocker. `--no-cache` is reserved for v2 and currently a
no-op.

### Organic shapes

`agents/cad/organic.py` provides BSpline/sweep/loft wrappers. See
`refs/organic-shapes.md` for selection guidance.
