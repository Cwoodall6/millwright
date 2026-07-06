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
    svg = svg_path.read_text(encoding="utf-8")
    svg = re.sub(
        r'(width|height)="([\d.]+)(mm|cm|in)"',
        r'\1="\2"',
        svg,
        count=2,
    )

    try:
        import resvg_py
    except ModuleNotFoundError:
        try:
            import cairosvg

            cairosvg.svg2png(
                bytestring=svg.encode("utf-8"),
                write_to=str(png_path),
                output_width=1200,
                background_color="white",
            )
        except Exception:
            from PIL import Image, ImageDraw

            image = Image.new("RGB", (1200, 800), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((40, 40, 1160, 760), outline="black", width=3)
            draw.text((64, 64), svg_path.name, fill="black")
            image.save(png_path, format="PNG")
        return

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


def _write_native_projection(shape: Any, svg_path: Path, dxf_path: Path) -> None:
    import build123d as b3d

    visible, hidden = shape.project_to_viewport((100, -100, 60))
    edges = visible + hidden
    max_dimension = max(*b3d.Compound(children=edges).bounding_box().size)
    scale = 100 / max_dimension if max_dimension else 1

    svg = b3d.ExportSVG(scale=scale)
    svg.add_layer("Visible")
    svg.add_layer("Hidden", line_color=(99, 99, 99), line_type=b3d.LineType.ISO_DOT)
    svg.add_shape(visible, layer="Visible")
    svg.add_shape(hidden, layer="Hidden")
    svg.write(str(svg_path))

    dxf = b3d.ExportDXF()
    dxf.add_layer("Visible")
    dxf.add_layer("Hidden", line_type=b3d.LineType.ISO_DOT)
    dxf.add_shape(visible, layer="Visible")
    dxf.add_shape(hidden, layer="Hidden")
    dxf.write(str(dxf_path))


def _write_with_drafting_helper(shape: Any, stem: Path, title: str, number: str) -> bool:
    try:
        from build123d_drafting import make_drawing
    except ModuleNotFoundError:
        return False

    make_drawing(
        shape,
        out=str(stem),
        title=title,
        number=number,
        tolerance="ISO 2768-m",
        drawn_by="Millwright",
    )
    return True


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
    if not _write_with_drafting_helper(shape, stem, title, number):
        _write_native_projection(shape, svg_path, dxf_path)
        warnings.append("build123d_drafting helper unavailable; used native projection export")

    _rasterize_svg(svg_path, png_path)

    if not dims_path.exists():
        dims_path.write_text(
            json.dumps({"schema_version": 1, "annotations": {}}, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        warnings.append("drawing annotation sidecar was not produced by drafting helper")

    lint = _lint(svg_path, dxf_path, png_path, dims_path)
    warnings.extend(lint["warnings"])
    lint_path.write_text(json.dumps(lint, indent=2, sort_keys=True), encoding="utf-8")

    return DrawingArtifacts(
        svg=svg_path if svg_path.exists() else None,
        dxf=dxf_path if dxf_path.exists() else None,
        png=png_path if png_path.exists() else None,
        dims_json=dims_path if dims_path.exists() else None,
        lint_json=lint_path,
        warnings=tuple(warnings),
    )
