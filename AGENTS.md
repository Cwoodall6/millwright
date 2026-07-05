# Mechatronics — agent guidance

For non-trivial CAD work (≥ 2 parts, fasteners, off-the-shelf components,
PCB integration, or anything with a cosmetic dimension), invoke the
`/cad-design` skill at the start of the task. It walks a 5-phase workflow
(Gather → Research → Plan → Design → Review) that captures constraints,
researches components, plans manufacturability and aesthetics, then writes
`model.py` and `design.md` per project.

For one-shot trivial geometry (a single bracket from given dims), write
`model.py` directly and run `mech cad <project>`.

For local MoE LLM use (64–128k context, e.g. GLM-4.5-Air, Qwen3
235B-A22B), invoke `/cad-mini` instead. It's a stripped workflow: short
plan comment → `model.py` → `mech cad-mini <project>` → iterate. No
interview, no visual companion, no investigation pack. Reuses the same
parts contract and check modules as `/cad-design`. See
`.claude/skills/cad-mini/SKILL.md` and `agents/cad_mini/`.

For image-to-mesh (organic/sculptural shapes, e.g. a figurine from a photo),
invoke `/mesh-design`. It drives `mech mesh <project> --image <path> --size <mm>`,
which runs a local Hunyuan3D shape model (Apple Silicon MPS, shape-only) and
writes a print-ready `model.stl`. One-time setup: `./tools/install_hunyuan.sh`.
See `.claude/skills/mesh-design/SKILL.md` and `agents/mesh/`.

The skill cites these reference docs:
- `agents/cad/refs/fasteners.md` — fastener sizing
- `agents/cad/refs/build123d-cookbook.md` + `agents/cad/refs/build123d-docs/` — build123d patterns and full upstream docs
- `agents/cad/refs/print-constraints.md` — FDM defaults
- `agents/cad/refs/assembly-patterns.md` — common mechanical patterns
- `agents/cad/refs/aesthetic-doctrine.md` — form rules
- `agents/cad/refs/pcb-mating.md` — consuming MANIFEST.contract from build123d
- `agents/cad/refs/organic-shapes.md` — pure-build123d sweep/loft/BSpline helpers for organic forms
- `agents/cad/refs/parts-decomposition.md` — when to split `assemble()` into named parts
