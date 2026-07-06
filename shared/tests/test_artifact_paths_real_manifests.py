from __future__ import annotations

import json
from pathlib import Path


import pytest
from shared.artifact_paths import normalize_export_paths, resolve_artifact_path


REPO_ROOT = Path(__file__).resolve().parents[2]


def _manifest(project: str) -> tuple[Path, dict]:
    root = REPO_ROOT / "projects" / project
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        pytest.skip(f"split Millwright checkout does not include projects/{project} fixture")
    return root, json.loads(manifest_path.read_text())


def test_dice_absolute_cad_exports_can_normalize_to_project_relative():
    project, manifest = _manifest("dice")
    cad_exports = manifest["agents"]["cad"]["exports"]

    normalized = normalize_export_paths(project, cad_exports)

    assert normalized["stl"].startswith("cad/runs/")
    assert not Path(normalized["stl"]).is_absolute()
    assert resolve_artifact_path(project, normalized["stl"]).is_absolute()


def test_flashlight_contract_outline_absolute_path_can_normalize():
    project, manifest = _manifest("aa-emergency-flashlight")
    outline = manifest["contract"]["board_outline_dxf"]

    normalized = normalize_export_paths(project, {"outline": outline})

    assert normalized["outline"].startswith("pcb/runs/")
    assert normalized["outline"].endswith("outline.dxf")


def test_penguin_mesh_exports_can_normalize_to_project_relative():
    project, manifest = _manifest("penguin-demo")
    mesh_exports = manifest["agents"]["mesh"]["exports"]

    normalized = normalize_export_paths(project, mesh_exports)

    assert normalized["stl"].startswith("mesh/runs/")
    assert normalized["stats"].endswith("stats.json")
