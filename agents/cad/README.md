# CAD Sub-Agent

build123d-based harness. Validates and exports a single CAD model defined
in `projects/<name>/cad/model.py`.

## Workflow

For non-trivial CAD (≥ 2 parts, fasteners, off-the-shelf components, PCB
integration, or anything cosmetic), invoke the `/cad-design` skill — it
drives a 6-phase workflow (Interview → Gather → Research → Plan → Design → Review),
writes `guidelines.md`, `investigation.json`, and `design.md`, then runs the
CAD harness after advisory investigation warnings are resolved or documented.
Use `mech cad-check <project>` to validate the investigation pack. See
`.claude/skills/cad-design/SKILL.md`.

For one-shot trivial geometry, write `model.py` directly and run
`mech cad <project>`.

## Local-model quickstart

Local models should use the CAD runner as the source of truth. Running
`python model.py` only proves the file imports in one context; it does not
validate the project manifest, checks, exports, previews, or run directory.

Run CAD validation from the repository root:

```sh
cd /Users/chazw/Developer/mechatronics
source .venv/bin/activate
python agents/cad/runner.py --project projects/<project-name> --name <run-name> 2>&1
```

Do:

- activate `.venv` before running the CAD harness;
- run from the repository root;
- use the JSON result, generated previews, and exported files as completion evidence;
- inspect existing working CAD projects and `refs/build123d-cookbook.md` before using unfamiliar build123d APIs;
- use Python `help()` or `inspect.signature()` when an API signature is uncertain.

Do not:

- run `runner.py` from inside `projects/<name>/cad`;
- declare success from `python model.py` alone;
- invent build123d aliases or keyword arguments without validating them;
- rewrite large models repeatedly without running the harness between edits.

### Local CAD edit loop

Use this loop for every direct `model.py` edit:

1. Write the smallest coherent model that could satisfy the request.
2. Run the CAD runner from the repository root.
3. If the runner fails, fix one error class at a time.
4. Re-run the runner.
5. Once the runner passes, inspect the generated preview image in the run directory.
6. If the preview does not satisfy the user intent or quality guardrails, revise the model and run again.
7. Only finish after both runner validation and preview review pass.

### Intent contract before geometry

For any request with mating parts, contextual stock material, fasteners,
motion, safety-sensitive use, or undefined "fit", write a short intent
contract before touching geometry. Use `refs/prompting-guide.md`.

The contract must classify every noun as one of:

- `printed_part` - exported and labeled in `assemble()`;
- `reference_geometry` - context only, not exported unless explicitly requested;
- `off_the_shelf_component` - purchased component or simplified keepout;
- `stock_material` - wood, sheet, tube, extrusion, fabric, foam, etc.;
- `tooling_fixture`, `manufacturing_process`, or `environment`.

If a noun could be either a printed part or context, ask before modeling.
Example: "0.5 in wood" may be a real stock panel, a test coupon, a spacing
constraint, or a part to print. Do not silently convert it into a printable
block.

For multi-part work, the contract must list printed parts, not-printed
references, interfaces, and falsifiable acceptance criteria. The rendered
visual review must judge that contract, not just geometry validity.


### CAD quality guardrails

Before claiming CAD work is complete, check:

- The preview matches the requested object and form.
- The geometry is coherent, not merely valid.
- Cosmetic requests are visible in the shape.
- Screw holes, counterbores, fasteners, clearances, and load paths are plausible.
- The design is printable in the requested material and likely orientation.
- The model has no obvious placeholders, dead code, unfinished helper functions, or hidden `pass` blocks.

A runner status of `ok` is necessary but not sufficient. If the preview is ugly,
misleading, disconnected, or not aligned with the request, continue the edit loop.

## Model API

```python
# Required: top-level `result` Part/Solid/Compound, OR `build()` returning one.
result = my_part

# Optional:
def assemble() -> Compound: ...               # exported as assembled.{stl,step,png}

def static_checks() -> list[CheckSpec]: ...    # final-position predicates
def assembly_steps() -> list[Step]: ...        # motion-bearing predicates
def printability_checks() -> list[PrintSpec]:  # per-part orientation predicates

# Deprecated (kept for back-compat — auto-wrapped as overlap_volume blockers):
def interference_checks() -> list[dict]: ...

PARAMS = {"key": value, ...}                   # JSON-friendly values copied to the report

# Injected by the runner:
MANIFEST  # dict — the project's manifest.json contents (see refs/pcb-mating.md)
```

See `agents/cad/checks/__init__.py` for the full predicate catalogue.
The spec `docs/superpowers/specs/2026-05-15-cad-mock-assembly-design.md`
defines the type contract and gating semantics.

### Material profile

Projects set their material via `manifest.json`:

```json
{
  "cad": {
    "material_profile": {
      "material": "PETG",
      "layer_mm": 0.2
    }
  }
}
```

Unset fields fall back to defaults in `agents/cad/checks/defaults.py`.

### Gating

Each check declares `severity`: `blocker` (exit 1), `warn` (exit 0,
status `ok-with-warnings`), or `info` (recorded only). The exit-code
matrix is documented in the spec §4.1.

## Outputs (per run)

`projects/<name>/cad/runs/<run_name>/` contains:

- `model.py` (copy of source for reproducibility)
- `model.stl`, `model.step`, `preview.png`
- `assembled.stl`, `assembled.step`, `assembled.png` (if `assemble()` defined)

The `<project>/cad/current` symlink always points at the latest successful run.

## Refs

- `refs/prompting-guide.md` - prompt-to-CAD intent capture, noun classification, part-vs-context rules, mechanical-domain checklist, and acceptance templates.
- `refs/pcb-mating.md` - how to consume `MANIFEST` (mounting holes, connectors, board outline).
- `refs/investigation-checklist.md` - adaptive engineering evidence checklist for `investigation.json`.
- `refs/fasteners.md` - M2/M2.5/M3/M4 sizing tables.
- `refs/mechanical-primitives.md` - standard library primitives to use before hand-modeling gears, bearings, threads, shafts, and hardware.
- `refs/build123d-cookbook.md` - patterns from real runs.
- `refs/print-constraints.md` - FDM defaults (PLA / PETG / PA).
- `refs/assembly-patterns.md` - snap-fits, inserts, bosses, hinges.
- `refs/aesthetic-doctrine.md` - 8 rules for deliberate form.
- `refs/organic-shapes.md` - pure-build123d sweep/loft/BSpline helpers for organic forms.
- `refs/parts-decomposition.md` - when to split `assemble()` into named parts.
- See also the spec: `docs/superpowers/specs/2026-04-30-mechatronics-pipeline-design.md`.

## Named-part contract (v2 manifest schema)

`assemble()` may return a `Part`, `Solid`, or `Compound`. Every top-level
labeled shape must carry a non-empty `.label` matching
`^[a-z][a-z0-9_]{0,31}$` and avoiding the reserved name `current` and
anything starting with `_`. Duplicate labels are a blocker.

Only the canonical Compound form is accepted:

- `Compound(label="root", children=[body, lid])` — assembly-tree form, the only form the runner accepts.
- `agents.cad.parts.build_assembly([body, lid])` — sugar for the above.
- `Compound([body, lid])` — positional form, **rejected**. build123d 0.10.0 strips `.label` from inner shapes during the TopoDS_Compound copy. The runner raises a clear error pointing at the canonical fix.

## Per-part exports

After a successful run the runner writes:

- `runs/<tag>/parts/<name>/{model.stl,model.step,preview.png,preview-shaded.png}`
- `<project>/cad/by-part/<name>` symlink → `../current/parts/<name>/model.stl`
- `manifest.agents.cad.parts[<name>]` (CadAgentRecord, schema v2)

## --part flag

`mech cad <project> --part body,lid` regenerates only the listed parts.
Unlisted parts are copied from the previous successful run. Unknown
labels are a blocker. `--no-cache` is reserved for v2 and currently a
no-op.

## Organic shapes

`agents/cad/organic.py` provides BSpline/sweep/loft wrappers. See
`refs/organic-shapes.md` for selection guidance.
