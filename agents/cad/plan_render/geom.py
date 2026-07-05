"""Loaders for project.toml + manifest.json and 2D projection helpers."""
from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class MountingHole:
    id: str
    xy_mm: tuple[float, float]
    diameter_mm: float


@dataclass(frozen=True)
class Connector:
    id: str
    side: str
    xy_mm: tuple[float, float]
    footprint_size_mm: tuple[float, float]
    max_height_mm: float


@dataclass(frozen=True)
class ProjectGeometry:
    name: str
    bbox_mm: tuple[float, float, float]
    mounting_holes: list[MountingHole] = field(default_factory=list)
    connectors: list[Connector] = field(default_factory=list)
    board_outline_dxf: str | None = None


@dataclass(frozen=True)
class TopView:
    """Top projection (looking down +Z). XY plane, centred at origin."""
    width_mm: float
    height_mm: float
    origin_xy: tuple[float, float]  # top-left of the bbox in viewBox coords


def load_project(project_dir: Path) -> ProjectGeometry:
    project_dir = Path(project_dir)
    toml_path = project_dir / "project.toml"
    if not toml_path.exists():
        raise FileNotFoundError(f"missing project.toml at {toml_path}")
    with toml_path.open("rb") as fh:
        toml_data = tomllib.load(fh)
    name = toml_data["project"]["name"]
    dims = toml_data["hardware"]["target_dimensions_mm"]
    bbox = (float(dims[0]), float(dims[1]), float(dims[2]))

    manifest_path = project_dir / "manifest.json"
    holes: list[MountingHole] = []
    connectors: list[Connector] = []
    outline: str | None = None
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        contract = manifest.get("contract") or {}
        for h in contract.get("mounting_holes", []) or []:
            holes.append(
                MountingHole(
                    id=h["id"],
                    xy_mm=(float(h["xy_mm"][0]), float(h["xy_mm"][1])),
                    diameter_mm=float(h["diameter_mm"]),
                )
            )
        for c in contract.get("connectors", []) or []:
            connectors.append(
                Connector(
                    id=c["id"],
                    side=c["side"],
                    xy_mm=(float(c["xy_mm"][0]), float(c["xy_mm"][1])),
                    footprint_size_mm=(
                        float(c["footprint_size_mm"][0]),
                        float(c["footprint_size_mm"][1]),
                    ),
                    max_height_mm=float(c["max_height_mm"]),
                )
            )
        outline = contract.get("board_outline_dxf")

    return ProjectGeometry(
        name=name,
        bbox_mm=bbox,
        mounting_holes=holes,
        connectors=connectors,
        board_outline_dxf=outline,
    )


def project_top(pg: ProjectGeometry) -> TopView:
    w, h, _ = pg.bbox_mm
    return TopView(width_mm=w, height_mm=h, origin_xy=(-w / 2.0, -h / 2.0))
