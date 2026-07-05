from agents.cad.checks.defaults import MATERIAL_DEFAULTS
from agents.cad.checks.types import MaterialProfile


def test_known_materials_present():
    for name in ("PLA", "PETG", "PA", "ABS"):
        assert name in MATERIAL_DEFAULTS, f"missing {name}"


def test_petg_defaults_match_refs():
    # Mirrors agents/cad/refs/print-constraints.md PETG row.
    p = MATERIAL_DEFAULTS["PETG"]
    assert isinstance(p, MaterialProfile)
    assert p.material == "PETG"
    assert p.layer_mm == 0.2
    assert p.slip_per_side_mm == 0.20
    assert p.press_per_side_mm == -0.10
    assert p.max_overhang_deg == 55.0
    assert p.max_bridge_mm == 8.0


def test_pla_overhang_more_lenient_than_petg():
    assert MATERIAL_DEFAULTS["PLA"].max_overhang_deg > MATERIAL_DEFAULTS["PETG"].max_overhang_deg


def test_defaults_are_frozen():
    import dataclasses
    p = MATERIAL_DEFAULTS["PETG"]
    assert dataclasses.is_dataclass(p)
    import pytest
    with pytest.raises(Exception):
        p.layer_mm = 0.3
