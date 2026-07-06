"""manifest schema accepts cad.material_profile additively."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from shared.manifest_schema import Manifest



def test_existing_dice_manifest_still_parses():
    manifest_path = Path("projects/dice/manifest.json")
    if not manifest_path.exists():
        pytest.skip("split Millwright checkout does not include projects/dice fixture")
    # Schema-additive guarantee: the dice manifest parses without error.
    # The cad block is optional; whether it's populated yet is a project
    # choice, not a schema concern.
    raw = json.loads(manifest_path.read_text())
    m = Manifest.model_validate(raw)
    assert m.project_name == "dice"
    assert hasattr(m, "cad")


def test_manifest_accepts_cad_material_profile():
    raw = {
        "schema_version": 1,
        "project_name": "test",
        "agents": {},
        "contract": None,
        "cad": {
            "material_profile": {
                "material": "PETG",
                "layer_mm": 0.2,
                "slip_per_side_mm": 0.2,
                "press_per_side_mm": -0.1,
            }
        },
    }
    m = Manifest.model_validate(raw)
    assert m.cad.material_profile.material == "PETG"
    assert m.cad.material_profile.layer_mm == 0.2
    # Unspecified fields stay None and are filled at runtime from defaults.
    assert m.cad.material_profile.max_overhang_deg is None


def test_manifest_round_trip():
    raw = {
        "schema_version": 1,
        "project_name": "t",
        "agents": {},
        "contract": None,
        "cad": {"material_profile": {"material": "PETG"}},
    }
    m1 = Manifest.model_validate(raw)
    dumped = m1.model_dump(mode="json")
    m2 = Manifest.model_validate(dumped)
    assert m1 == m2


def test_manifest_rejects_unknown_field_under_cad():
    raw = {
        "schema_version": 1,
        "project_name": "t",
        "agents": {},
        "contract": None,
        "cad": {"junk": 1},
    }
    with pytest.raises(Exception):
        Manifest.model_validate(raw)
