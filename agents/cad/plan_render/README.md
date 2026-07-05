# plan_render

Schematic SVG-in-HTML renderer for the `cad-design` skill's planning phases. Emits HTML fragments that the `superpowers/brainstorming` visual-companion server serves to the user's browser. Five screens — see the catalogue below.

This module is invoked exclusively as a CLI:

```
python -m agents.cad.plan_render <screen> --project-dir <project> --inputs <json> --out <html>
```

## Screens

| Screen | Phase | Interactive | Purpose |
|---|---|---|---|
| `approach-cards` | Phase 0 | yes | Pick one of 2–3 architectural approaches |
| `decomposition` | Phase 3a | no (review) | Confirm finalised parts + assembly order |
| `fastener-map` | Phase 3a | no (review) | Confirm fastener positions, head-face visibility, reach |
| `fillet-swatches` | Phase 3b | yes | Pick the project's fillet/chamfer family |
| `grid-overlay` | Phase 3b | yes | Pick the alignment grid pitch |

## JSON input contracts

Defined as dataclasses in `inputs.py` with strict validation. Unknown fields are rejected. See the spec doc for full schemas: `docs/superpowers/specs/2026-05-13-cad-html-plan-design.md` §4.2.

## Click events

Interactive screens wrap each option in `<div class="card" data-choice="<id>" onclick="toggleSelect(this)">`. The companion server appends each click to `$STATE_DIR/events` as a JSON line. The skill reads that file on the next turn.

## Coupling to the superpowers companion

This module writes HTML that depends on these superpowers CSS classes:
`cards`, `card`, `card-image`, `card-body`, `mockup`, `mockup-header`, `mockup-body`, `split`, `label`, `subtitle`. The companion's frame template provides them. The classes are upstream — changes there require coordinated updates here.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 2 | `project.toml` missing |
| 3 | inputs JSON failed schema validation |

## Tests

```bash
pytest agents/cad/plan_render/tests/ -v
```

Snapshot tests use a helper in `tests/conftest.py`. Regenerate snapshots:

```bash
SNAPSHOT_UPDATE=1 pytest agents/cad/plan_render/tests/test_screens.py -v
```

Inspect every regenerated file under `tests/fixtures/expected/` before committing.
