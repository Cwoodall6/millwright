from __future__ import annotations

import json
from pathlib import Path

import pytest


def test_inspect_shape_reports_measure_topology_and_features():
    import build123d as b3d

    from agents.cad.inspection import inspect_shape

    shape = b3d.Box(30, 20, 10) - b3d.Cylinder(radius=2.0, height=30)
    report = inspect_shape(shape, label="bracket")

    assert report["schema_version"] == 1
    assert report["label"] == "bracket"
    assert report["measure"]["volume_mm3"] > 0
    assert report["measure"]["area_mm2"] > 0
    assert report["measure"]["bbox_mm"] == pytest.approx({"x": 30.0, "y": 20.0, "z": 10.0})
    assert report["measure"]["topology"]["faces"] > 0
    assert report["measure"]["topology"]["edges"] > 0
    assert report["measure"]["topology"]["vertices"] > 0
    assert isinstance(report["measure"]["face_inventory"], list)
    assert report["features"]["holes_summary"] == [{"diameter_mm": 4.0, "count": 1}]
    assert report["features"]["holes"][0]["diameter_mm"] == pytest.approx(4.0, abs=0.01)
    assert "warnings" in report


def test_write_inspection_writes_stable_json(tmp_path: Path):
    import build123d as b3d

    from agents.cad.inspection import write_inspection

    out = tmp_path / "inspection.json"
    report, warnings = write_inspection(b3d.Box(5, 4, 3), out, label="box")

    assert warnings == []
    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded == report
    assert loaded["label"] == "box"
    assert loaded["measure"]["bbox_mm"] == {"x": 5.0, "y": 4.0, "z": 3.0}
