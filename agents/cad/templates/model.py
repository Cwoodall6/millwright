"""Starter CAD model. Replace this with the actual design.

This file is exec'd in an isolated namespace by agents/cad/runner.py.
See agents/cad/README.md for the API contract:
  - top-level `result` (Part/Solid/Compound) is required, OR
  - top-level `build()` returning the same.
Optional:
  - `assemble()` — returns the assembled compound for visualization
  - `assembly_steps()` — returns list[Step] for swept collision checks
  - `static_checks()` — returns list[CheckSpec] for static interference checks
  - `printability_checks()` — returns list[PrintSpec] for FDM printability
  - `MANIFEST` is injected by the runner (the project's manifest.json contents)

Commonly-used imports (uncomment as needed after recording standard_primitives):
  from bd_warehouse.fastener import (
      SocketHeadCapScrew, HeatSetNut, ClearanceHole, InsertHole, ThreadedHole,
  )
  from bd_warehouse.gear import SpurGear
  from build123d import RigidJoint, RevoluteJoint, LinearJoint, Plane, Pos
"""

from build123d import Box, Part


def build() -> Part:
    return Box(20, 20, 5)


result = build()
