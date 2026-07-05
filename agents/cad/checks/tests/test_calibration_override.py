"""Per-project calibration.json overrides MATERIAL_DEFAULTS."""
from __future__ import annotations

import json


def test_calibration_override_returns_empty_when_file_absent(tmp_path):
    from agents.cad.runner import _load_calibration_override
    assert _load_calibration_override(tmp_path / "missing.json") == {}


def test_calibration_override_loads_flat_keys(tmp_path):
    from agents.cad.runner import _load_calibration_override
    p = tmp_path / "calibration.json"
    p.write_text(json.dumps({
        "snap_clearance_mm": 0.45,
        "heatset_vendor": "voltive_M3_short",
    }))
    overrides = _load_calibration_override(p)
    assert overrides == {
        "snap_clearance_mm": 0.45,
        "heatset_vendor": "voltive_M3_short",
    }


def test_calibration_override_applies_on_top_of_defaults(tmp_path):
    """Profile loader merges calibration overrides last, defeating both
    manifest values and defaults for the overridden keys."""
    from shared.manifest_schema import Manifest, CadConfig, MaterialProfile as MfProfile
    from agents.cad.runner import _load_material_profile

    manifest = Manifest(
        schema_version=1,
        project_name="probe",
        cad=CadConfig(material_profile=MfProfile(material="PLA")),
    )
    overrides = {"snap_clearance_mm": 0.45}
    profile, _ = _load_material_profile(manifest, calibration=overrides)
    assert profile.snap_clearance_mm == 0.45


def test_calibration_overrides_manifest_value(tmp_path):
    """Calibration overrides also win over an explicit manifest value."""
    from shared.manifest_schema import Manifest, CadConfig, MaterialProfile as MfProfile
    from agents.cad.runner import _load_material_profile

    manifest = Manifest(
        schema_version=1,
        project_name="probe",
        cad=CadConfig(
            material_profile=MfProfile(material="PLA", snap_clearance_mm=0.32),
        ),
    )
    overrides = {"snap_clearance_mm": 0.55}
    profile, _ = _load_material_profile(manifest, calibration=overrides)
    assert profile.snap_clearance_mm == 0.55
