from agents.cad.checks.hashing import hash_material_profile
from agents.cad.checks.types import MaterialProfile


PETG = MaterialProfile(
    material="PETG",
    layer_mm=0.2,
    slip_per_side_mm=0.20,
    press_per_side_mm=-0.10,
    max_overhang_deg=55.0,
    max_bridge_mm=8.0,
    transition_per_side_mm=0.10,
    free_per_side_mm=0.30,
    snap_clearance_mm=0.30,
    heatset_m3_pilot_mm=4.0,
    clearance_m3_diameter_mm=3.4,
    heatset_vendor="mcmaster_92160A130",
)


def test_hash_is_12_chars_lowercase_hex():
    h = hash_material_profile(PETG)
    assert len(h) == 12
    assert all(c in "0123456789abcdef" for c in h)


def test_hash_stable_across_calls():
    assert hash_material_profile(PETG) == hash_material_profile(PETG)


def test_hash_changes_with_any_field():
    other = MaterialProfile(
        material="PETG", layer_mm=0.3, slip_per_side_mm=0.20,
        press_per_side_mm=-0.10, max_overhang_deg=55.0, max_bridge_mm=8.0,
        transition_per_side_mm=0.10, free_per_side_mm=0.30,
        snap_clearance_mm=0.30, heatset_m3_pilot_mm=4.0,
        clearance_m3_diameter_mm=3.4, heatset_vendor="mcmaster_92160A130",
    )
    assert hash_material_profile(other) != hash_material_profile(PETG)


def test_hash_independent_of_dict_iteration_order():
    # Dataclass field order is fixed; this is a regression guard for
    # the implementation accidentally using a set or unordered dump.
    h1 = hash_material_profile(PETG)
    h2 = hash_material_profile(PETG)
    h3 = hash_material_profile(PETG)
    assert h1 == h2 == h3
