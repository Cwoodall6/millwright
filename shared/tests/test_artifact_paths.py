from __future__ import annotations

from pathlib import Path

from shared.artifact_paths import (
    manifest_artifact_value,
    normalize_export_paths,
    resolve_artifact_path,
)


def test_resolve_project_relative_path(tmp_path: Path):
    project = tmp_path / "projects" / "demo"
    assert resolve_artifact_path(project, "cad/current/model.stl") == (
        project / "cad" / "current" / "model.stl"
    )


def test_resolve_project_uri(tmp_path: Path):
    project = tmp_path / "projects" / "demo"
    assert resolve_artifact_path(project, "project://pcb/current/outline.dxf") == (
        project / "pcb" / "current" / "outline.dxf"
    )


def test_resolve_absolute_legacy_path(tmp_path: Path):
    legacy = tmp_path / "projects" / "demo" / "mesh" / "current" / "model.stl"
    assert resolve_artifact_path(tmp_path / "projects" / "demo", legacy) == legacy


def test_manifest_value_prefers_project_relative_path(tmp_path: Path):
    project = tmp_path / "projects" / "demo"
    artifact = project / "fab" / "runs" / "pcb-1" / "gerbers.zip"
    assert manifest_artifact_value(project, artifact) == "fab/runs/pcb-1/gerbers.zip"


def test_manifest_value_preserves_external_absolute_path(tmp_path: Path):
    project = tmp_path / "projects" / "demo"
    outside = tmp_path / "cache" / "source.png"
    assert manifest_artifact_value(project, outside) == str(outside)


def test_normalize_exports_preserves_urls_and_rewrites_project_paths(tmp_path: Path):
    project = tmp_path / "projects" / "demo"
    exports = {
        "stl": str(project / "cad" / "current" / "model.stl"),
        "jlc_quote_url": "https://jlcpcb.com/quote?layers=2",
        "preview": "project://mesh/current/preview.png",
    }
    assert normalize_export_paths(project, exports) == {
        "stl": "cad/current/model.stl",
        "jlc_quote_url": "https://jlcpcb.com/quote?layers=2",
        "preview": "mesh/current/preview.png",
    }
