# Organic shapes in build123d

Pure-build123d techniques for organic, ergonomic, and biomorphic forms.
Use these when interview answers call for cosmetic skins, swept curves,
or ridge blends. Helpers are in `agents/cad/organic.py`.

> **Deferred:** SDF→Solid bridge. The earlier draft of this ref
> documented an `sdf_to_solid()` helper that round-tripped a Python SDF
> expression through `b3d.import_stl`. That route was cut from v1 because
> `b3d.import_stl` produces a mesh-backed Shape that does not cleanly
> participate in build123d booleans or fillets (see
> `tutorial_stl_reconstruction.rst` upstream). A follow-up spec will
> scope SDF parts to terminal cosmetic skins after a prototype confirms
> the writer/importer chain.

## Selection guidance

| Shape class | Recommended technique |
|---|---|
| Precise tectonic geometry, mating surfaces | b123d core (existing patterns in `build123d-cookbook.md`) |
| Soft transitions, swept curves, ridge blends | `organic.swept_skin`, `organic.ridge_blend` |
| Sculpted surfaces from a control grid | `organic.control_grid_surface` |
| Hard-edge body + organic skin | Hybrid: keep the body in b123d core, expose the skin as its own labeled part in `assemble()`. Don't try to boolean a mesh-backed Shape into a b123d Solid. |

## Recipes

### Tapered bottle profile

```python
from build123d import Circle, Location, Polyline
from agents.cad.organic import swept_skin

rail = Polyline((0, 0, 0), (0, 0, 30), (0, 0, 60), (0, 0, 90)).wire()
sections = [
    Circle(15.0).wire(),
    Circle(20.0).wire().moved(Location((0, 0, 30))),
    Circle(18.0).wire().moved(Location((0, 0, 60))),
    Circle(8.0).wire().moved(Location((0, 0, 90))),
]
bottle = swept_skin(rail, sections)
```

### Headphone-cup ridge blend

```python
from build123d import Circle, Location
from agents.cad.organic import ridge_blend

outer = Circle(40.0).wire().moved(Location((0, 0, 0)))
inner = Circle(25.0).wire().moved(Location((0, 0, 8)))
ridge_face = ridge_blend(outer, inner)
```

### Sculpted lid surface from a 4×4 control grid

```python
from build123d import Vector
from agents.cad.organic import control_grid_surface

grid = [
    [Vector(x * 5, y * 5, 0.2 * x * y - 0.05 * (x - 2) ** 2)
     for x in range(4)]
    for y in range(4)
]
lid_top = control_grid_surface(grid)
```

## When NOT to reach for these

- Mating surfaces (fastener bosses, snap features, PCB cutouts) belong in
  b123d core. The runner's per-part checks expect analytic geometry for
  intent-joint and clearance predicates; mesh-derived surfaces produce
  unreliable check results.
- One-off curve roundovers — use `fillet()` directly on the affected edges.
