"""Tests for manifest schema v3 (feature dimensioner output on PartRecord)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from shared.manifest_schema import (
    CadAgentRecord,
    FilletSummary,
    HoleSummary,
    Manifest,
    PartRecord,
    migrate,
)


def _v2_manifest_dict() -> dict:
    return {
        "schema_version": 2,
        "project_name": "demo",
        "agents": {
            "cad": {
                "last_run": "model-20260520-123000",
                "status": "ok",
                "exports": {"model_stl": "cad/runs/foo/model.stl"},
                "warnings": [],
                "parts": {
                    "body": {
                        "stl": "cad/runs/x/parts/body/model.stl",
                        "step": "cad/runs/x/parts/body/model.step",
                        "png": "cad/runs/x/parts/body/preview.png",
                        "bbox_mm": [10.0, 20.0, 5.0],
                        "parent": None,
                        "regenerated": True,
                    },
                },
                "assembly": {},
            }
        },
    }


def test_migrate_v2_to_v3_bumps_version_and_keeps_parts():
    raw = _v2_manifest_dict()
    upgraded = migrate(raw)
    assert upgraded["schema_version"] == 3
    body = upgraded["agents"]["cad"]["parts"]["body"]
    # v2 fields preserved verbatim.
    assert body["stl"] == "cad/runs/x/parts/body/model.stl"
    assert body["bbox_mm"] == [10.0, 20.0, 5.0]


def test_migrate_v3_is_identity():
    raw = _v2_manifest_dict()
    once = migrate(raw)
    twice = migrate(once)
    assert twice == once


def test_v3_manifest_validates_with_empty_feature_lists():
    upgraded = migrate(_v2_manifest_dict())
    manifest = Manifest.model_validate(upgraded)
    cad = manifest.agents["cad"]
    assert isinstance(cad, CadAgentRecord)
    body = cad.parts["body"]
    assert isinstance(body, PartRecord)
    assert body.holes == []
    assert body.fillets == []
    assert body.features_json is None


def test_v3_manifest_validates_with_populated_features():
    upgraded = migrate(_v2_manifest_dict())
    body = upgraded["agents"]["cad"]["parts"]["body"]
    body["holes"] = [{"diameter_mm": 3.0, "count": 4}, {"diameter_mm": 5.0, "count": 1}]
    body["fillets"] = [{"radius_mm": 1.5, "count": 8}]
    body["features_json"] = "cad/runs/x/parts/body/features.json"
    manifest = Manifest.model_validate(upgraded)
    rec = manifest.agents["cad"].parts["body"]
    assert rec.holes == [HoleSummary(diameter_mm=3.0, count=4),
                         HoleSummary(diameter_mm=5.0, count=1)]
    assert rec.fillets == [FilletSummary(radius_mm=1.5, count=8)]
    assert rec.features_json == "cad/runs/x/parts/body/features.json"

def test_part_record_accepts_drawing_and_inspection_artifacts():
    from shared.manifest_schema import PartRecord

    rec = PartRecord(
        stl="cad/current/parts/body/model.stl",
        step="cad/current/parts/body/model.step",
        png="cad/current/parts/body/preview.png",
        png_shaded="cad/current/parts/body/preview-shaded.png",
        bbox_mm=[10.0, 20.0, 3.0],
        parent=None,
        regenerated=True,
        features_json="cad/current/parts/body/features.json",
        inspection_json="cad/current/parts/body/inspection.json",
        drawing_svg="cad/current/parts/body/drawing.svg",
        drawing_dxf="cad/current/parts/body/drawing.dxf",
        drawing_png="cad/current/parts/body/drawing.png",
        drawing_dims_json="cad/current/parts/body/drawing.dims.json",
        drawing_lint_json="cad/current/parts/body/drawing-lint.json",
    )

    assert rec.inspection_json == "cad/current/parts/body/inspection.json"
    assert rec.drawing_svg == "cad/current/parts/body/drawing.svg"
    assert rec.drawing_dxf == "cad/current/parts/body/drawing.dxf"
    assert rec.drawing_png == "cad/current/parts/body/drawing.png"
    assert rec.drawing_dims_json == "cad/current/parts/body/drawing.dims.json"
    assert rec.drawing_lint_json == "cad/current/parts/body/drawing-lint.json"


def test_v3_roundtrip_dump_load_equality():
    upgraded = migrate(_v2_manifest_dict())
    body = upgraded["agents"]["cad"]["parts"]["body"]
    body["holes"] = [{"diameter_mm": 3.0, "count": 4}]
    body["fillets"] = [{"radius_mm": 1.5, "count": 8}]
    body["features_json"] = "p.json"
    manifest = Manifest.model_validate(upgraded)
    dumped = manifest.model_dump(mode="json")
    reloaded = Manifest.model_validate(dumped)
    assert reloaded == manifest


def test_v3_partrecord_rejects_unknown_field():
    upgraded = migrate(_v2_manifest_dict())
    upgraded["agents"]["cad"]["parts"]["body"]["mystery"] = "x"
    with pytest.raises(ValidationError):
        Manifest.model_validate(upgraded)
