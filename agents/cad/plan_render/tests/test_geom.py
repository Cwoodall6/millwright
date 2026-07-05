from pathlib import Path

import pytest

from agents.cad.plan_render.geom import (
    ProjectGeometry,
    load_project,
    project_top,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_with_contract():
    pg = load_project(FIXTURES / "proj_with_contract")
    assert pg.bbox_mm == (80.0, 60.0, 30.0)
    assert len(pg.mounting_holes) == 4
    assert pg.mounting_holes[0].id == "h1"
    assert pg.mounting_holes[0].xy_mm == (-30.0, -20.0)
    assert pg.mounting_holes[0].diameter_mm == 2.2
    assert len(pg.connectors) == 1
    assert pg.connectors[0].id == "usb"
    assert pg.connectors[0].footprint_size_mm == (10.0, 6.5)
    assert pg.board_outline_dxf == "fake_outline.dxf"


def test_load_no_contract():
    pg = load_project(FIXTURES / "proj_no_contract")
    assert pg.bbox_mm == (50.0, 50.0, 10.0)
    assert pg.mounting_holes == []
    assert pg.connectors == []
    assert pg.board_outline_dxf is None


def test_load_missing_project_toml_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_project(tmp_path)


def test_load_missing_manifest_is_fine(tmp_path: Path):
    (tmp_path / "project.toml").write_text(
        '[project]\nname = "x"\n[hardware]\ntarget_dimensions_mm = [10, 10, 10]\n'
    )
    pg = load_project(tmp_path)
    assert pg.mounting_holes == []
    assert pg.connectors == []


def test_project_top_returns_xy_view():
    pg = load_project(FIXTURES / "proj_with_contract")
    view = project_top(pg)
    # Top view: width = bbox_x, height = bbox_y; origin centred at (0,0)
    assert view.width_mm == 80.0
    assert view.height_mm == 60.0
    assert view.origin_xy == (-40.0, -30.0)
