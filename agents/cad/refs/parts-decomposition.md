# When to split into named parts

The `agents/cad/` runner exports a separate STL/STEP/PNG per labeled
part of `assemble()`. Splitting is cheap; combining is not. Use this
ref to decide where part boundaries should fall.

## Boundary signals

Split when **any** of these apply:

- **Different print orientation.** A lid printed upright and a body
  printed on its base belong to different parts.
- **Different print material or color.** PETG body + TPU gasket → two
  parts.
- **Removable assembly.** Parts that mate via fasteners, snaps, or
  press-fit should be separable in the export tree.
- **Different edit cadence.** The PCB carrier you'll iterate weekly vs.
  the outer shell you'll touch once a year.
- **Cross-domain mating.** A part that consumes
  `MANIFEST.contract.mounting_holes` from the PCB agent (see
  `refs/pcb-mating.md`) is naturally its own named part.

## When NOT to split

- Internal ribs, gussets, or fillets that exist only for stiffness of a
  larger surface. Those belong to their parent's geometry.
- Faces of a single printed body that happen to look distinct (top vs.
  side). Surface treatment is not a part boundary.
- A union of two operations that produces a single coherent solid (e.g.
  body + boss). The boss is part of the body unless the boss is
  printable separately.

## Naming

- snake_case: `body`, `lid`, `pcb_carrier`, `gasket_top`.
- Avoid generic names (`part1`) and acronyms users won't recognize.
- Names map 1:1 to entries in `manifest.agents.cad.parts.*` and to
  `<project>/cad/by-part/<name>` symlinks. Renames break consumers.

## In the `assemble()` body

Use the canonical assembly-tree form (or the `build_assembly` helper):

```python
from build123d import Compound
from agents.cad.parts import build_assembly


def assemble() -> Compound:
    body = part_body();   body.label = "body"
    lid  = part_lid();    lid.label  = "lid"
    return build_assembly([body, lid])
```

The positional `Compound([body, lid])` form is **rejected** by the
runner — build123d 0.10.0 strips child labels during that copy path.
Existing positional-form projects must migrate when next touched.
