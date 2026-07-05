# CAD ↔ PCB Mating Reference

The CAD runner injects the project's `manifest.json` contents into the
model namespace as a top-level dict named `MANIFEST`. Use it to make the
enclosure's mounting holes, USB cutouts, and component-height envelope
match whatever the PCB agent has declared.

## Reading the contract

```python
# In your model.py
from build123d import Part, Cylinder, Locations, Mode

contract = MANIFEST.get("contract") or {}
holes = contract.get("mounting_holes", [])
```

## Placing standoffs on PCB mounting holes

```python
# `holes` items look like {"id": "h1", "xy_mm": [3.0, 3.0], "diameter_mm": 2.2}
for h in holes:
    x, y = h["xy_mm"]
    with Locations((x, y, 0)):
        Cylinder(radius=3.0, height=4.0)            # outer standoff
        Cylinder(radius=h["diameter_mm"] / 2 + 0.1, # clearance hole for screw
                 height=4.5, mode=Mode.SUBTRACT)
```

## Keepout for connectors

```python
# Each connector item: {"id": "usb", "side": "south", "xy_mm": [0, 30],
#                       "footprint_size_mm": [10, 6.5], "max_height_mm": 8}
for c in contract.get("connectors", []):
    cx, cy = c["xy_mm"]
    sx, sy = c["footprint_size_mm"]
    # Punch a slot through the wall for the cable
    with Locations((cx, cy, c["max_height_mm"] / 2)):
        Box(sx, wall_thickness * 3, c["max_height_mm"], mode=Mode.SUBTRACT)
```

## Importing the board outline

```python
from build123d import import_dxf

contract = MANIFEST.get("contract") or {}
outline_path = contract.get("board_outline_dxf")
if outline_path:
    outline_sketch = import_dxf(outline_path)
    # Use as the floor of the PCB pocket inside the enclosure.
```

## When MANIFEST is empty

On the first run of a new project — before the PCB agent has populated
the contract — `MANIFEST["contract"]` is `None` (or missing). The model
should fall back to its own default geometry in that case.

```python
contract = MANIFEST.get("contract") or {}
holes = contract.get("mounting_holes") or DEFAULT_HOLES   # local fallback
```

## Joint-based PCB mounting (preferred for assemblies that may change)

If the case geometry might shift during design iteration (corner radius bump, wall thickness change, height tweak), prefer a `RigidJoint` on the case so the PCB stays glued to its mounting feature rather than absolute coordinates.

```python
from build123d import import_step, RigidJoint, Plane, Pos

pcb = import_step("path/to/pcb.step")
RigidJoint("origin", to_part=pcb, joint_location=Plane.XY)

# In the case definition:
RigidJoint(
    "pcb_seat",
    to_part=case,
    joint_location=Plane.XY * Pos(case_offset_x, case_offset_y, standoff_height),
)

case.joints["pcb_seat"].connect_to(pcb.joints["origin"])
```

When the case is re-rendered with new `case_offset_x` or `standoff_height`, the PCB follows. See `assembly-patterns.md` § Joint-based positioning for the full Joint reference.
