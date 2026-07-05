import json
from pathlib import Path

import pytest

from agents.cad.plan_render.inputs import (
    ApproachCardsInputs,
    DecompositionInputs,
    FastenerMapInputs,
    FilletSwatchesInputs,
    GridOverlayInputs,
    InputValidationError,
    load_inputs,
)


def _write(tmp_path: Path, payload: dict) -> Path:
    p = tmp_path / "inputs.json"
    p.write_text(json.dumps(payload))
    return p


def test_approach_cards_minimal(tmp_path: Path):
    payload = {
        "approaches": [
            {
                "id": "monocoque",
                "name": "Monocoque + snap lid",
                "split_lines": [{"axis": "z", "at_mm": 22.0}],
                "trade_offs": ["fewer parts"],
            }
        ],
        "views": ["top"],
    }
    inputs = load_inputs(ApproachCardsInputs, _write(tmp_path, payload))
    assert inputs.approaches[0].id == "monocoque"
    assert inputs.approaches[0].split_lines[0].axis == "z"
    assert inputs.views == ["top"]


def test_approach_cards_views_defaults_to_top(tmp_path: Path):
    payload = {
        "approaches": [
            {"id": "a", "name": "A", "split_lines": [], "trade_offs": []}
        ]
    }
    inputs = load_inputs(ApproachCardsInputs, _write(tmp_path, payload))
    assert inputs.views == ["top"]


def test_approach_cards_unknown_field_rejected(tmp_path: Path):
    payload = {
        "approaches": [
            {
                "id": "a",
                "name": "A",
                "split_lines": [],
                "trade_offs": [],
                "extra_field": 1,
            }
        ]
    }
    with pytest.raises(InputValidationError, match="extra_field"):
        load_inputs(ApproachCardsInputs, _write(tmp_path, payload))


def test_approach_cards_missing_required_field_rejected(tmp_path: Path):
    payload = {"approaches": [{"id": "a", "name": "A", "split_lines": []}]}
    with pytest.raises(InputValidationError, match="trade_offs"):
        load_inputs(ApproachCardsInputs, _write(tmp_path, payload))


def test_decomposition_minimal(tmp_path: Path):
    payload = {
        "chosen_approach_id": "two_piece",
        "parts": [{"id": "base", "show_faces": ["+z"], "fasteners": ["m2_a"]}],
        "assembly_order": ["step 1"],
    }
    inputs = load_inputs(DecompositionInputs, _write(tmp_path, payload))
    assert inputs.chosen_approach_id == "two_piece"
    assert inputs.parts[0].id == "base"


def test_fastener_map_minimal(tmp_path: Path):
    payload = {
        "fasteners": [
            {
                "id": "m2_a",
                "thread": "M2",
                "type": "self_tap",
                "head_face": "-z",
                "xy_mm": [-32.0, -25.0],
                "reach": "open",
            }
        ],
        "show_face_overlay": "-z",
    }
    inputs = load_inputs(FastenerMapInputs, _write(tmp_path, payload))
    assert inputs.fasteners[0].xy_mm == (-32.0, -25.0)
    assert inputs.show_face_overlay == "-z"


def test_fillet_swatches_minimal(tmp_path: Path):
    payload = {
        "families": [
            {"id": "default", "radii_mm": [1.0, 2.0, 4.0]},
        ],
        "preview_edge_length_mm": 30.0,
    }
    inputs = load_inputs(FilletSwatchesInputs, _write(tmp_path, payload))
    assert inputs.families[0].radii_mm == [1.0, 2.0, 4.0]
    assert inputs.preview_edge_length_mm == 30.0


def test_grid_overlay_minimal(tmp_path: Path):
    payload = {
        "grid_pitches_mm": [3.0, 5.0, 8.0],
        "snap_features": [{"id": "led", "xy_mm": [0.0, 18.0]}],
    }
    inputs = load_inputs(GridOverlayInputs, _write(tmp_path, payload))
    assert inputs.grid_pitches_mm == [3.0, 5.0, 8.0]
    assert inputs.snap_features[0].xy_mm == (0.0, 18.0)


def test_invalid_json_raises(tmp_path: Path):
    p = tmp_path / "bad.json"
    p.write_text("{not json")
    with pytest.raises(InputValidationError, match="JSON"):
        load_inputs(ApproachCardsInputs, p)
