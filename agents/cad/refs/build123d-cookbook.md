# build123d Cookbook

Patterns from real CAD-agent runs (pomodoro-pico, hand-crank-charger, snap-fit boxes). Each entry is a self-contained example that compiles. When the rest of the system says "see the cookbook," start here.

## Sketch on a tilted face — `Plane(origin, z_dir, x_dir)`

When a face isn't axis-aligned (e.g. the angled front of a wedge enclosure), don't try to rotate the sketch — define a `Plane` whose `z_dir` is the outward normal of the face, then put the sketch on it.

```python
import math
from build123d import Plane, BuildSketch, Rectangle, extrude, Mode

tilt_deg = 10
tilt = math.radians(tilt_deg)
# Plane sitting on a wall that leans 10° back from vertical
window_plane = Plane(
    origin=(0, y_face, z_center),
    z_dir=(0, -math.cos(tilt), math.sin(tilt)),
    x_dir=(1, 0, 0),
)
with BuildSketch(window_plane):
    Rectangle(40, 16)
extrude(amount=wall * 3, both=True, mode=Mode.SUBTRACT)
```

## Polygon with `align=None`

`Polygon(*pts)` defaults to centering at the origin. When the points are already in absolute coords (e.g. computing a wedge profile from explicit Y/Z corners), pass `align=None` so build123d doesn't re-center:

```python
from build123d import BuildSketch, Plane, Polygon

with BuildSketch(Plane.YZ):
    Polygon(
        (Y_plinth_front, 0),
        (Y_back, 0),
        (Y_back, H_total),
        (Y_screen_top_front, H_total),
        (Y_screen_front, H_plinth),
        (Y_plinth_front, H_plinth),
        align=None,  # <- critical
    )
```

## Box with `align=(CENTER, CENTER, MIN)` — bottom on the bed

`Box` defaults to fully centered (XYZ all `CENTER`). For parts you want centered in XY but with the bottom face on the build plane, override Z:

```python
from build123d import Box, Align

Box(width, depth, height,
    align=(Align.CENTER, Align.CENTER, Align.MIN))
```

## Subtract with overcut — `Mode.SUBTRACT`

When subtracting a slot or cavity that should fully clear a wall, oversize the cutter slightly (1 mm into the boundary) so floating-point precision doesn't leave a thin film:

```python
from build123d import Box, Locations, Mode

# Cavity that opens through the bottom
with Locations((0, 0, -1)):  # start 1 mm below the bottom face
    Box(cavity_w, cavity_d, cavity_h + 2,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
        mode=Mode.SUBTRACT)
```

## `BuildPart()` vs functional API

Use the **builder context** (`with BuildPart() as bp:`) when you're stacking many add/subtract operations on a single part. Use the **functional API** (returning `Part` objects directly) when assembling pre-built parts into a compound.

```python
# Builder — many ops on one part
with BuildPart() as bp:
    Box(W, D, H)
    with Locations((0, 0, floor)):
        Box(W - 2*wall, D - 2*wall, H, mode=Mode.SUBTRACT)
return bp.part

# Functional — laying out separately-built parts for printing
parts = [_build_body(), _build_lid(), _build_button_cap()]
return Compound(parts)
```

## Layout-for-printing — `Compound([part1.moved(loc), part2.moved(loc)])`

For multi-part projects you want printed as one job, lay each part flat on the build plane and offset along +X with a gap:

```python
from build123d import Compound, Location

parts = []
x_cursor = 0.0
gap = 12.0
for part in (body, plate, cap):
    bbox = part.bounding_box()
    w = bbox.size.X
    offset_x = x_cursor + w / 2 - (bbox.min.X + bbox.max.X) / 2
    offset_z = -bbox.min.Z   # lift so bottom sits at Z=0
    parts.append(part.moved(Location((offset_x, 0, offset_z))))
    x_cursor += w + gap
return Compound(parts)
```

## Cylinder for standoffs — perpendicular to layers

For PCB standoffs in a horizontal-bottom enclosure, the cylinder axis is the print Z axis (parallel to the layer normal). Use the default `Cylinder(radius, height)` orientation; only rotate when the standoff sticks out of a side wall.

```python
from build123d import Cylinder, Locations, Align

# Vertical standoff from the floor up
with Locations((x, y, 0)):
    Cylinder(radius=2.8, height=4.0,
             align=(Align.CENTER, Align.CENTER, Align.MIN))
    # Drill the self-tap pilot
    Cylinder(radius=0.8, height=4.5,
             align=(Align.CENTER, Align.CENTER, Align.MIN),
             mode=Mode.SUBTRACT)
```

For standoffs from a vertical back wall (Pi Pico mounted vertically), rotate `(-90, 0, 0)`:

```python
with Locations((hx, inner_back_y - standoff_l, hz)):
    Cylinder(radius=2.8, height=standoff_l,
             rotation=(-90, 0, 0),
             align=(Align.CENTER, Align.CENTER, Align.MIN))
```

## Filleting cosmetic edges — `bp.edges().filter_by(...)` + `fillet`

Apply edge treatment in the builder context. Filter edges by location/direction so functional edges stay sharp:

```python
from build123d import BuildPart, Box, fillet, Axis

with BuildPart() as bp:
    Box(80, 60, 40)
    # Fillet only the four vertical edges (running parallel to Z)
    vertical_edges = bp.edges().filter_by(Axis.Z)
    fillet(vertical_edges, radius=2.0)
```

## Common errors

| Error | Cause | Fix |
|-------|-------|-----|
| `Polygon centered at origin when I gave absolute coords` | `align` defaults to `CENTER` | Pass `align=None` |
| `Subtraction leaves a thin shell` | Cutter exactly matches boundary | Oversize cutter by 1 mm and offset by -0.5 |
| `Tuple is not a Location` | Passed `(x, y, z)` directly into a context expecting `Location` | Wrap with `Location((x, y, z))` or use `Locations((x, y, z))` context |
| `BRep error during boolean op` | Two parts share a face exactly | Add a tiny offset (0.001 mm) or check the parent geometry |
| `is_valid is False after fillet` | Fillet radius too large for nearby features | Reduce radius, or filter to fewer edges |

## When the runner errors

The harness in `agents/cad/runner.py` reports errors as a JSON line. Common ones:

- `non-positive volume` — your part collapsed (a subtract removed everything). Check the cavity dimensions vs the body.
- `bounding box X exceeds 5000 mm sanity cap` — units bug; you probably mixed mm and m.
- `OCC reports the shape is not valid` — degenerate geometry (zero-volume, self-intersecting). Often caused by fillets too large or by subtracting an exactly-coincident shape.

The runner also prints captured stdout/stderr on failure — read the traceback in `script_output`.

## Declaring flex during insertion

When a moving part rides past snap tabs, spring fingers, or any feature
that deflects in real assembly, declare those features in
`Step.flex_parts`. The collision check subtracts them from the obstacle
list — no `max_overlap_mm3` inflation required.

```python
from agents.cad.checks.types import Step

insert_pcb = Step(
    label="insert_pcb",
    actor=pcb,
    motion=(0, 0, body_h + 5.0),
    against=[body],
    flex_parts=[tab1, tab2, tab3, tab4],   # ← deflecting features
    checks=[{
        "kind": "linear_sweep",
        "label": "pcb_path_clear",
        "severity": "blocker",
        "max_overlap_mm3": 1.0,            # keep this honest
    }],
)
```

Identity is the matching rule — pass the same Part instances you put in
`against`, before any fuse / boolean. If the tabs are fused into the
body, capture them in a local list before fusion AND pass the
pre-fusion shell separately in `against` so the obstacle list contains
the same `id()`s referenced in `flex_parts`. See
`projects/dice/cad/model.py:_build_body_with_tabs` for the pattern.

## Labeled assembly

Multi-part `assemble()` returns must carry a `.label` on every part and
must use the canonical `Compound(label=..., children=[...])` form (or
the `build_assembly([...])` helper). The positional `Compound([...])`
form is rejected by the runner — build123d 0.10.0 strips child labels
during that copy path.

```python
from build123d import Box, Part

from agents.cad.parts import build_assembly


def part_body() -> Part:
    p = Box(40, 30, 8)
    p.label = "body"
    return p


def part_lid() -> Part:
    p = Box(40, 30, 3)
    p.label = "lid"
    return p


def assemble():
    return build_assembly([part_body(), part_lid()])
```

Per-part exports land at `runs/<tag>/parts/<name>/{model.stl,model.step,
preview.png,preview-shaded.png}` and `<project>/cad/by-part/<name>` is a
symlink to the latest part STL. Label regex: `^[a-z][a-z0-9_]{0,31}$`.

## Patterned skins and lattices with clean borders

The classic failure (wall-hook v7): generate a lattice over a face, boolean
it off, and ship hex cells raggedly clipped at the border plus a few orphan
cells disconnected from the motif. The fix is a discipline, not a trick:
**cull whole cells, never clip them**, then re-center what survives.

```python
from build123d import *

face_w, face_h = 60.0, 80.0     # the face being patterned
margin = 3.0                     # uniform border, declared in PARAMS
pitch = 8.0                      # cell pitch, declared in PARAMS
cell_r = 3.2                     # hex circumradius

# 1. Keep-in region: the face outline shrunk by the margin.
with BuildSketch() as keepin_sk:
    Rectangle(face_w, face_h)
    offset(amount=-margin)
keepin = keepin_sk.sketch.face()

# 2. Candidate cells on a hex grid covering the whole face.
cells = []
with BuildSketch() as cells_sk:
    with HexLocations(radius=pitch / 2, x_count=12, y_count=14):
        RegularPolygon(cell_r, 6, mode=Mode.PRIVATE)
# (collect the located polygons however the construction provides them)

# 3. Cull: emit a cell ONLY if it is wholly inside the keep-in region.
kept = []
for cell in cells:
    inter = cell.intersect(keepin)
    if inter is not None and abs(inter.area - cell.area) < 1e-6:
        kept.append(cell)

# 4. Re-center the surviving pattern on the face's symmetry axis so the
#    margins come out equal — culling biases the pattern toward one side.
pattern = Sketch() + kept
pb = pattern.bounding_box()
pattern = pattern.moved(Pos(-pb.center().X, -pb.center().Y))

# 5. Sanity asserts — these run inside model.py at build time.
n_left  = sum(1 for c in kept if c.center().X < -1e-6)
n_right = sum(1 for c in kept if c.center().X > 1e-6)
assert kept, "lattice culled to zero cells — margin/pitch mismatch"
assert n_left == n_right, f"lattice asymmetric: {n_left} left vs {n_right} right"
```

Rules:
- The cull test is `intersection.area == cell.area` (full containment), not
  `area > 0` (any overlap). Partial cells are exactly the ragged-border bug.
- Mirror across the symmetry axis (or assert counts match, as above) —
  never let a grid generator decide symmetry for you.
- `margin` and `pitch` are PARAMS entries with source comments, and the
  border margin gets a `visual` acceptance criterion
  ("uniform ≥ 3 mm margin between lattice and outer edge, FRONT view").
- One motif per surface. Don't mix hexes and triangles unless the plan
  says so explicitly — orphan secondary motifs read as defects.

## Specific-idea fidelity checklist

When the brief names a concrete visual idea ("hex lattice", "wave-profile
grip", "three-slot vent"), run this before the first runner invocation:

1. **Name the motif** in design.md §3.5 (e.g. "hex lattice, pitch 8, margin 3").
2. **Count its elements in the plan** (e.g. "≈ 40 whole cells, no partials").
3. **Reproduce the count in code** with an `assert` (see lattice recipe).
4. **Parametrize** pitch/margin/depth in PARAMS — never inline literals.
5. **Mirror, never duplicate,** across the declared symmetry axis.
6. **Write one `acceptance.json` visual criterion per motif property**
   (containment, margin uniformity, count, symmetry) so the Phase 5
   visual review loop judges each one from a named render view.
