"""Public dataclasses + literal types for the check suite.

Frozen dataclasses everywhere — predicates and the runner must not mutate
shared state. CheckSpec is a TypedDict because real-world model.py code
will write `{"kind": "min_distance", ...}` literals, and a dict is the
ergonomic representation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal, TypedDict

Severity = Literal["blocker", "warn", "info"]


class FitClass(str, Enum):
    """Named fit categories for FDM mating features.

    Per-side clearances in mm (PRESS may be negative = interference).
    HEATSET_M3 / CLEARANCE_M3 are absolute diameters in mm.
    """
    PRESS = "press"
    TRANSITION = "transition"
    SLIDE = "slide"
    FREE = "free"
    SNAP = "snap"
    HEATSET_M3 = "heatset_m3"
    CLEARANCE_M3 = "clearance_m3"


class CheckSpec(TypedDict, total=False):
    kind: str            # required
    label: str           # required
    severity: Severity   # required
    # All remaining keys are predicate-specific; see static.py / swept.py /
    # printability.py for the per-kind signatures.


@dataclass(frozen=True)
class CheckResult:
    label: str
    kind: str
    severity: Severity
    passed: bool
    evidence: dict[str, Any]
    threshold: float | None


@dataclass(frozen=True)
class MaterialProfile:
    material: str
    layer_mm: float
    slip_per_side_mm: float            # FitClass.SLIDE
    press_per_side_mm: float           # FitClass.PRESS (may be negative)
    max_overhang_deg: float
    max_bridge_mm: float
    transition_per_side_mm: float      # FitClass.TRANSITION
    free_per_side_mm: float            # FitClass.FREE
    snap_clearance_mm: float           # FitClass.SNAP
    heatset_m3_pilot_mm: float         # FitClass.HEATSET_M3 — pilot Ø
    clearance_m3_diameter_mm: float    # FitClass.CLEARANCE_M3 — hole Ø
    heatset_vendor: str                # vendor PN the pilot is calibrated to
    min_wall_mm: float = 1.6           # slicer-reliable wall (4× 0.4 nozzle)

    def fit(self, fc: FitClass) -> float:
        return {
            FitClass.PRESS: self.press_per_side_mm,
            FitClass.TRANSITION: self.transition_per_side_mm,
            FitClass.SLIDE: self.slip_per_side_mm,
            FitClass.FREE: self.free_per_side_mm,
            FitClass.SNAP: self.snap_clearance_mm,
            FitClass.HEATSET_M3: self.heatset_m3_pilot_mm,
            FitClass.CLEARANCE_M3: self.clearance_m3_diameter_mm,
        }[fc]


@dataclass(frozen=True)
class Step:
    label: str
    actor: Any                          # build123d Part — typed Any to avoid hard dep here
    motion: tuple[float, float, float]
    against: list[Any]
    checks: list[CheckSpec]
    severity: Severity = "blocker"
    transient: bool = False
    joint: Any | None = None            # optional build123d Joint
    param_range: tuple[float, float] | None = None  # mm for Linear, deg for Revolute
    flex_parts: list[Any] = field(default_factory=list)  # parts that deflect during motion


@dataclass(frozen=True)
class PrintSpec:
    label: str
    part: Any
    print_orientation: tuple[float, float, float]
    checks: list[CheckSpec]
    show_faces: list[Any] | None = None
    material_override: str | None = None
