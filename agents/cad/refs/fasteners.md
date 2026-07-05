# Fasteners Reference

Library-driven sizing for metric threads used in FDM-printed projects. **`bd_warehouse.fastener` is canonical.** The dimension table below mirrors its defaults for at-a-glance reference; it is not the source of truth.

## Recommended API

```python
from bd_warehouse.fastener import (
    SocketHeadCapScrew, PanHeadScrew, HexNutWithFlange,
    HeatSetNut, ClearanceHole, InsertHole, ThreadedHole, IsoThread,
)
from build123d import Part

# A clearance hole for an M3 screw, "Close" fit (ISO ≈ 3.2 mm Ø):
screw = SocketHeadCapScrew(size="M3-0.5", length=10)
ClearanceHole(part, fastener=screw, fit="Close", depth=None)

# A heatset insert pocket sized for the standard Ruthex/Voxel M3 part:
nut = HeatSetNut(size="M3-0.5-Standard")
InsertHole(part, fastener=nut)

# A self-tapped pilot for M3 in plastic (use ThreadedHole with material="Plastic"):
ThreadedHole(part, fastener=screw, material="Plastic")
```

`fit` accepts `"Close"`, `"Normal"`, `"Loose"`. Use `"Close"` for assemblies where alignment matters (lid-to-case, screw-to-boss). Use `"Normal"` when wall-thickness variation needs slip. Avoid `"Loose"` unless the screw is clamping through layered plastic with shifting tolerances.

## Dimension reference (mirrors `bd_warehouse` defaults)

_Values rounded to 0.1 mm. Query the library for exact diameters; the table is for at-a-glance use only._

| Thread | Close clearance Ø | Normal clearance Ø | Self-tap pilot (plastic) | Socket-cap head Ø × h | Pan head Ø × h | Recommended boss OD | Heatset (Ruthex M-Standard) | Common lengths |
|--------|-------------------|--------------------|--------------------------|-----------------------|----------------|---------------------|------------------------------|----------------|
| M2     | 2.2               | 2.4                | 1.6                      | 3.5 × 2.0             | 3.8 × 1.6      | 5.6                 | OD 3.6, depth 4.0            | 4, 6, 8, 10, 12 |
| M2.5   | 2.7               | 2.9                | 2.05                     | 4.5 × 2.5             | 4.8 × 2.0      | 6.5                 | OD 4.6, depth 5.7            | 5, 6, 8, 10, 12 |
| M3     | 3.2               | 3.4                | 2.5                      | 5.5 × 3.0             | 6.0 × 2.4      | 8.0                 | OD 4.6, depth 5.7            | 6, 8, 10, 12, 16 |
| M4     | 4.3               | 4.5                | 3.3                      | 7.0 × 4.0             | 8.0 × 3.2      | 10.0                | OD 6.4, depth 8.1            | 8, 10, 12, 16, 20 |

If a project needs an exact value, query the library:

```python
from bd_warehouse.fastener import ClearanceHole, SocketHeadCapScrew
screw = SocketHeadCapScrew(size="M3-0.5", length=10)
print(screw.clearance_hole_diameters)   # {'Close': 3.2, 'Normal': 3.4, 'Loose': 3.6}
```

## Choosing a fastening strategy

**Self-tap** — `ThreadedHole(..., material="Plastic")`. The screw cuts threads in plastic; threads degrade with use.
- Use for: bottom plates, lids, anything fastened once or twice.
- Avoid: anything repeatedly disassembled.

**Heatset (threaded) insert** — `InsertHole(..., fastener=HeatSetNut(...))`. Install with a soldering iron at ~200 °C. Brass insert melts into the boss; gives metal-to-metal threads that survive thousands of cycles.
- Use for: serviceable assemblies, anything with a high screw count.
- Avoid: walls thinner than `insert OD + 3 mm`.

**Through-hole + nut on far side** — `ClearanceHole(...)` paired with a hex-pocket on the back face (see `assembly-patterns.md` § Captive nut pocket). No threads in plastic.
- Use for: structural connections, high torque.
- Avoid: when the back side isn't accessible after assembly.

## Layer-orientation rules

- **Self-tap holes:** drill axis perpendicular to layers. Holes parallel to layers split open at the layer line under torque.
- **Heatset inserts:** drill axis perpendicular to layers; insert installed from the top of the print (insert axis aligned with print Z).
- **Through-holes:** any orientation works structurally, but holes parallel to layers can show layer banding inside.

## Quick-pick decisions

| Situation | Pick | API call |
|-----------|------|----------|
| Pico/breakout PCB → standoffs in case | M2 self-tap, ≥ 6 mm | `ThreadedHole(part, fastener=SocketHeadCapScrew("M2-0.4", 6), material="Plastic")` |
| Lid → enclosure body (one-off) | M2/M2.5 self-tap, ≥ 8 mm | `ThreadedHole(part, fastener=PanHeadScrew("M2.5-0.45", 8), material="Plastic")` |
| Lid → enclosure body (serviceable) | M2.5/M3 heatset, 8–12 mm | `InsertHole(part, fastener=HeatSetNut("M3-0.5-Standard"))` |
| Mounting feet on heavy assembly | M3 through + captive nut | `ClearanceHole(part, fastener=SocketHeadCapScrew("M3-0.5", 16), fit="Normal")` + hex pocket |
| Anything load-bearing | M3+ heatset or through + nut | as above |

## Printed threads (rare but available)

For directly-printed ISO threads (no insert, no nut), use `IsoThread`:

```python
from bd_warehouse.thread import IsoThread
thread = IsoThread(major_diameter=8.0, pitch=1.25, length=12, external=False)
part = part - thread.moved(Pos(x, y, z))
```

Print at 0.12 mm layer height or finer; expect 2–4× the slicing time of a smooth hole. PETG holds threads better than PLA.
