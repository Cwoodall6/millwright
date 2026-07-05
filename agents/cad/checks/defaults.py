"""Per-material print constraint defaults.

These values mirror agents/cad/refs/print-constraints.md. Update both
when changing — the refs doc is the human-facing source, this table is
the machine-readable mirror. ABS sits between PLA and PETG; values are
the conservative end of community ranges.

Heat-set pilot diameters are pinned to McMaster 92160A130 M3 brass
inserts (4.0 mm short). Projects using a different vendor must override
via projects/<name>/calibration.json — vendor PN is recorded in
heatset_vendor so the override has a record of what's being replaced.
"""
from __future__ import annotations

from agents.cad.checks.types import MaterialProfile

_MCMASTER_M3 = "mcmaster_92160A130"

MATERIAL_DEFAULTS: dict[str, MaterialProfile] = {
    "PLA": MaterialProfile(
        material="PLA",
        layer_mm=0.2,
        slip_per_side_mm=0.20,
        press_per_side_mm=-0.05,
        max_overhang_deg=60.0,
        max_bridge_mm=10.0,
        transition_per_side_mm=0.10,
        free_per_side_mm=0.30,
        snap_clearance_mm=0.30,
        heatset_m3_pilot_mm=4.0,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor=_MCMASTER_M3,
        min_wall_mm=1.6,
    ),
    "PETG": MaterialProfile(
        material="PETG",
        layer_mm=0.2,
        slip_per_side_mm=0.20,
        press_per_side_mm=-0.10,
        max_overhang_deg=55.0,
        max_bridge_mm=8.0,
        transition_per_side_mm=0.10,
        free_per_side_mm=0.30,
        snap_clearance_mm=0.40,
        heatset_m3_pilot_mm=4.1,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor=_MCMASTER_M3,
        min_wall_mm=1.6,
    ),
    "PA": MaterialProfile(
        material="PA",
        layer_mm=0.2,
        slip_per_side_mm=0.30,
        press_per_side_mm=-0.10,
        max_overhang_deg=50.0,
        max_bridge_mm=6.0,
        transition_per_side_mm=0.15,
        free_per_side_mm=0.45,
        snap_clearance_mm=0.50,
        heatset_m3_pilot_mm=4.1,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor=_MCMASTER_M3,
        min_wall_mm=2.0,
    ),
    "ABS": MaterialProfile(
        material="ABS",
        layer_mm=0.2,
        slip_per_side_mm=0.20,
        press_per_side_mm=-0.10,
        max_overhang_deg=55.0,
        max_bridge_mm=7.0,
        transition_per_side_mm=0.10,
        free_per_side_mm=0.35,
        snap_clearance_mm=0.40,
        heatset_m3_pilot_mm=4.1,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor=_MCMASTER_M3,
        min_wall_mm=1.6,
    ),
}
