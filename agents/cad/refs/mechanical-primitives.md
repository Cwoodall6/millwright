# Mechanical Primitives Reference

Use this before hand-modeling standard mechanical features. The goal is simple: if a library primitive exists, use it or record a waiver in `cad/investigation.json.standard_primitives` before writing geometry.

## Rule

1. Prefer proven build123d or bd_warehouse primitives for functional geometry.
2. Hand-rolled substitutes need a waiver that explains why the standard primitive is unsuitable.
3. Decorative or nonfunctional representations are allowed only when the waiver says they are nonfunctional and the acceptance criteria do not claim mechanical performance.
4. Context and purchased parts should stay reference geometry unless the user explicitly asks to print them.

## Standard primitive index

| Topic | Use first | Source | Notes |
|---|---|---|---|
| Metric screws, nuts, washers | `bd_warehouse.fastener.SocketHeadCapScrew`, `PanHeadScrew`, `CounterSunkScrew`, `HexNut`, `PlainWasher` | `agents/cad/refs/fasteners.md`, bd_warehouse fastener docs | Use real hardware dimensions. Shallow-copy repeated unchanged hardware when building assemblies. |
| Clearance, insert, tap holes | `ClearanceHole`, `InsertHole`, `ThreadedHole`, `TapHole` | `agents/cad/refs/fasteners.md` | Do not guess pilot or clearance diameters when a helper covers the case. |
| Heat-set inserts | `HeatSetNut` plus `InsertHole` | `agents/cad/refs/fasteners.md` | Preferred for repeated service in printed parts. |
| Printed threads | `bd_warehouse.thread.IsoThread`, `AcmeThread`, `MetricTrapezoidalThread`, `PlasticBottleThread`; or `ThreadedHole` for simple tapped holes | bd_warehouse thread docs | Detailed threads are heavy. Use only when the thread itself matters. |
| Spur gears | `bd_warehouse.gear.SpurGear`, `SpurGearPlan`, `InvoluteToothProfile` | bd_warehouse gear docs | Center distance for two external spur gears: `module * (teeth_a + teeth_b) / 2`. Manual trapezoid teeth need a waiver. |
| Bearings and press seats | `bd_warehouse.bearing.SingleRowDeepGrooveBallBearing`, `PressFitHole` | bd_warehouse bearing docs and examples | Model bearing envelopes and seats from standard sizes. Do not eyeball shaft/bore geometry. |
| Shaft keys and keyways | `bd_warehouse.shaft_key.ShaftKey`, `Keyway` | bd_warehouse shaft key docs | Use for torque-transmitting hubs when a keyed shaft is requested. |
| Pipe and flanges | `bd_warehouse.pipe.Pipe`, `bd_warehouse.flange.*Flange` with built-in joints | bd_warehouse pipe/flange examples | Prefer library joints over raw positional math for pipe systems. |
| OpenBuilds and gantry parts | `bd_warehouse.open_builds.*` | bd_warehouse OpenBuilds docs | Use as reference or purchased components for CNC/robotics requests. |
| Joints and motion | build123d `RigidJoint`, `RevoluteJoint`, `LinearJoint`, `CylindricalJoint` | `agents/cad/refs/assembly-patterns.md`, build123d joint tutorial | Use joints for repeatable mating transforms or motion checks. Static display-only assemblies may use pre-positioned parts. |

## Investigation pack fields

When a standard topic is present, add one entry to `cad/investigation.json.standard_primitives`:

```json
{
  "id": "gear-library-choice",
  "domain": "mechanical_motion",
  "item": "12 tooth pinion and 36 tooth output gear",
  "canonical_api": "bd_warehouse.gear.SpurGear",
  "source": "agents/cad/refs/mechanical-primitives.md",
  "status": "use",
  "confidence": "HIGH"
}
```

If the standard primitive is intentionally not used:

```json
{
  "id": "decorative-gear-waiver",
  "domain": "mechanical_motion",
  "item": "decorative gear teeth",
  "status": "waived",
  "waiver": "Teeth are a nonfunctional visual index only; no torque transfer, meshing, or pitch accuracy is claimed.",
  "confidence": "HIGH"
}
```

## Examples worth consulting

- build123d joint tutorial: hinged box, screws, `RigidJoint`, `RevoluteJoint`, and assembly construction.
- build123d assemblies docs: labels, `Compound(children=[...])`, parent/child trees, and shallow copies for repeated unchanged parts.
- bd_warehouse `pillow_block.py`: bearing, press-fit hole, screw, clearance hole, repeated hardware assembly.
- bd_warehouse gear docs and VibeCAD gear pair: `SpurGear`, center distance, tooth counts, and shaft holes.
- bd_warehouse `pipe_and_flanges.py`: built-in joints and `connect_to` on purchased primitives.
