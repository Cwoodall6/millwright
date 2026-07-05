"""Starter CAD model. Replace this with the actual design.

This file is exec'd in an isolated namespace by agents/cad/runner.py.
See agents/cad/README.md for the API contract:
  - top-level `result` (Part/Solid/Compound) is required, OR
  - top-level `build()` returning the same.
Optional:
  - `assemble()` — returns the assembled compound for visualization
  - `interference_checks()` — returns a list of check dicts
  - `MANIFEST` is injected by the runner (the project's manifest.json contents)
"""

from build123d import Box, Part


def build() -> Part:
    return Box(20, 20, 5)


result = build()
