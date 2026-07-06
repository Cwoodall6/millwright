"""Engineering drawing artifact generation for CAD runs."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from defusedxml.ElementTree import parse as parse_xml


@dataclass(frozen=True, slots=True)
class DrawingArtifacts:
    svg: Path | None
    dxf: Path | None
    png: Path | None
    dims_json: Path | None
    lint_json: Path | None
    warnings: tuple[str, ...]


def _rasterize_svg(svg_path: Path, png_path: Path) -> None:
    import resvg_py

    svg = svg_path.read_text(encoding="utf-8")
    svg = re.sub(
        r'(width|height)="([\d.]+)(mm|cm|in)"',
        r'\1="\2"',
        svg,
        count=2,
    )
    png_bytes = bytes(
        resvg_py.svg_to_bytes(
            svg_string=svg,
            width=1200,
            background="#ffffff",
        )
    )
    png_path.write_bytes(png_bytes)


def _lint(
    svg_path: Path,
    dxf_path: Path,
    png_path: Path,
    dims_path: Path | None,
) -> dict[str, Any]:
    warnings: list[str] = []
    svg_parseable = False
    if svg_path.exists():
        try:
            parse_xml(svg_path)
            svg_parseable = True
        except Exception as exc:
            warnings.append(f"svg parse failed: {type(exc).__name__}: {exc}")
    else:
        warnings.append("drawing.svg missing")

    if not dxf_path.exists():
        warnings.append("drawing.dxf missing")
    if not png_path.exists():
        warnings.append("drawing.png missing")

    return {
        "schema_version": 1,
        "svg_exists": svg_path.exists(),
        "dxf_exists": dxf_path.exists(),
        "png_exists": png_path.exists(),
        "dims_json_exists": bool(dims_path and dims_path.exists()),
        "svg_parseable": svg_parseable,
        "svg_bytes": svg_path.stat().st_size if svg_path.exists() else 0,
        "dxf_bytes": dxf_path.stat().st_size if dxf_path.exists() else 0,
        "png_bytes": png_path.stat().st_size if png_path.exists() else 0,
        "warnings": warnings,
    }




def write_drawing(
    shape: Any,
    out_dir: Path,
    *,
    title: str,
    number: str = "",
) -> DrawingArtifacts:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / "drawing"
    svg_path = out_dir / "drawing.svg"
    dxf_path = out_dir / "drawing.dxf"
    png_path = out_dir / "drawing.png"
    dims_path = out_dir / "drawing.dims.json"
    lint_path = out_dir / "drawing-lint.json"

    warnings: list[str] = []
    from build123d_drafting import make_drawing

    make_drawing(
        shape,
        out=str(stem),
        title=title,
        number=number,
        tolerance="ISO 2768-m",
        drawn_by="Millwright",
    )

    _rasterize_svg(svg_path, png_path)

    if not dims_path.exists():
        dims_path.write_text(
            json.dumps({"schema_version": 1, "annotations": {}}, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        warnings.append("drawing annotation sidecar was not produced by drafting helper")

    lint = _lint(svg_path, dxf_path, png_path, dims_path)
    warnings.extend(lint["warnings"])
    lint["warnings"] = list(warnings)
    lint_path.write_text(json.dumps(lint, indent=2, sort_keys=True), encoding="utf-8")

    return DrawingArtifacts(
        svg=svg_path if svg_path.exists() else None,
        dxf=dxf_path if dxf_path.exists() else None,
        png=png_path if png_path.exists() else None,
        dims_json=dims_path if dims_path.exists() else None,
        lint_json=lint_path,
        warnings=tuple(warnings),
    )
