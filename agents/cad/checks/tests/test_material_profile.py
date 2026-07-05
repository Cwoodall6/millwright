from __future__ import annotations

from agents.cad.checks.defaults import MATERIAL_DEFAULTS
from agents.cad.checks.types import MaterialProfile
from agents.cad.runner import _load_material_profile
from shared.manifest_schema import CadConfig, MaterialProfile as MPSchema, Manifest


def _bare_manifest(**cad_kwargs) -> Manifest:
    cad = CadConfig(**cad_kwargs) if cad_kwargs else None
    return Manifest(schema_version=1, project_name="t", agents={}, contract=None, cad=cad)


def test_missing_cad_block_falls_back_to_petg():
    profile, fell_back = _load_material_profile(_bare_manifest())
    assert profile == MATERIAL_DEFAULTS["PETG"]
    assert fell_back is True


def test_manifest_material_with_no_overrides_uses_defaults():
    m = _bare_manifest(material_profile=MPSchema(material="PLA"))
    profile, fell_back = _load_material_profile(m)
    assert profile == MATERIAL_DEFAULTS["PLA"]
    assert fell_back is False


def test_manifest_field_overrides_default_per_key():
    m = _bare_manifest(material_profile=MPSchema(material="PETG", max_overhang_deg=45.0))
    profile, _ = _load_material_profile(m)
    assert profile.max_overhang_deg == 45.0
    # Unset fields keep PETG defaults.
    assert profile.max_bridge_mm == MATERIAL_DEFAULTS["PETG"].max_bridge_mm


def test_unknown_material_falls_back_to_petg_and_flags():
    m = _bare_manifest(material_profile=MPSchema(material="MYSTERY_FOAM"))
    profile, fell_back = _load_material_profile(m)
    # The resolved profile uses PETG numerics but keeps the declared name.
    assert profile.material == "MYSTERY_FOAM"
    assert profile.max_overhang_deg == MATERIAL_DEFAULTS["PETG"].max_overhang_deg
    assert fell_back is True


def test_runner_loads_extended_fit_fields_from_manifest(tmp_path):
    from agents.cad.runner import _load_material_profile
    from shared.manifest_schema import Manifest, CadConfig, MaterialProfile as MfProfile

    manifest = Manifest(
        schema_version=1,
        project_name="probe",
        cad=CadConfig(
            material_profile=MfProfile(
                material="PLA",
                snap_clearance_mm=0.42,           # explicit override
                heatset_m3_pilot_mm=4.25,         # explicit override
                heatset_vendor="voltive_M3_short",
            ),
        ),
    )
    profile, fell_back = _load_material_profile(manifest)
    assert profile.material == "PLA"
    assert profile.snap_clearance_mm == 0.42
    assert profile.heatset_m3_pilot_mm == 4.25
    assert profile.heatset_vendor == "voltive_M3_short"
    # Unspecified fields fall back to PLA defaults
    assert profile.transition_per_side_mm == 0.10
    assert fell_back is False
