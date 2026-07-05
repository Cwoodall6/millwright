"""Tests for manifest schema v2 (named-part registry)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from shared.manifest_schema import (
    CadAgentRecord,
    Manifest,
    PartRecord,
    migrate,
)


def _v1_manifest_dict():
    return {
        "schema_version": 1,
        "project_name": "demo",
        "agents": {
            "cad": {
                "last_run": "model-20260520-123000",
                "status": "ok",
                "exports": {"model_stl": "cad/runs/foo/model.stl"},
                "warnings": [],
            }
        },
    }


def test_migrate_v1_lifts_cad_record_and_bumps_to_current():
    raw = _v1_manifest_dict()
    upgraded = migrate(raw)
    assert upgraded["schema_version"] == 3
    cad = upgraded["agents"]["cad"]
    assert cad["last_run"] == "model-20260520-123000"
    assert cad["status"] == "ok"
    assert cad["exports"] == {"model_stl": "cad/runs/foo/model.stl"}
    assert cad["parts"] == {}
    assert cad["assembly"] == {}


def test_migrate_v2_is_identity():
    raw = _v1_manifest_dict()
    upgraded_once = migrate(raw)
    upgraded_twice = migrate(upgraded_once)
    assert upgraded_twice == upgraded_once


def test_migrate_unknown_version_raises():
    with pytest.raises(ValueError, match="unsupported manifest schema_version"):
        migrate({"schema_version": 99})


def test_v2_manifest_validates_with_part_record():
    upgraded = migrate(_v1_manifest_dict())
    upgraded["agents"]["cad"]["parts"] = {
        "body": {
            "stl": "cad/runs/x/parts/body/model.stl",
            "step": "cad/runs/x/parts/body/model.step",
            "png": "cad/runs/x/parts/body/preview.png",
            "bbox_mm": [10.0, 20.0, 5.0],
            "parent": None,
            "regenerated": True,
        }
    }
    manifest = Manifest.model_validate(upgraded)
    cad = manifest.agents["cad"]
    assert isinstance(cad, CadAgentRecord)
    body = cad.parts["body"]
    assert isinstance(body, PartRecord)
    assert body.bbox_mm == [10.0, 20.0, 5.0]
    assert body.regenerated is True


def test_v2_manifest_rejects_extra_part_fields():
    upgraded = migrate(_v1_manifest_dict())
    upgraded["agents"]["cad"]["parts"] = {
        "body": {
            "stl": "x", "step": "y", "png": "z",
            "bbox_mm": [1.0, 1.0, 1.0],
            "parent": None,
            "regenerated": True,
            "what_is_this": "noise",
        }
    }
    with pytest.raises(ValidationError):
        Manifest.model_validate(upgraded)
