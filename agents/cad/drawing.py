"""Engineering drawing artifact generation for CAD runs."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from defusedxml.ElementTree import parse as parse_xml

_DRAWABLE_SVG_TAGS = frozenset({"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"})
_MIN_DXF_BYTES = 64
_MIN_PNG_BYTES = 64


def _local_tag_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()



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
    svg_drawable_elements = 0
    svg_exists = svg_path.exists()
    dxf_exists = dxf_path.exists()
    png_exists = png_path.exists()
    svg_bytes = svg_path.stat().st_size if svg_exists else 0
    dxf_bytes = dxf_path.stat().st_size if dxf_exists else 0
    png_bytes = png_path.stat().st_size if png_exists else 0

    if svg_exists:
        try:
            svg_tree = parse_xml(svg_path)
            svg_parseable = True
            svg_drawable_elements = sum(
                1
                for element in svg_tree.iter()
                if _local_tag_name(element.tag) in _DRAWABLE_SVG_TAGS
            )
            if svg_drawable_elements == 0:
                warnings.append("drawing.svg has no drawable elements")
        except Exception as exc:
            warnings.append(f"svg parse failed: {type(exc).__name__}: {exc}")
    else:
        warnings.append("drawing.svg missing")

    if not dxf_exists:
        warnings.append("drawing.dxf missing")
    elif dxf_bytes < _MIN_DXF_BYTES:
        warnings.append(f"drawing.dxf too small: {dxf_bytes} bytes")
    if not png_exists:
        warnings.append("drawing.png missing")
    elif png_bytes < _MIN_PNG_BYTES:
        warnings.append(f"drawing.png too small: {png_bytes} bytes")

    return {
        "schema_version": 1,
        "svg_exists": svg_exists,
        "dxf_exists": dxf_exists,
        "png_exists": png_exists,
        "dims_json_exists": bool(dims_path and dims_path.exists()),
        "svg_parseable": svg_parseable,
        "svg_drawable_elements": svg_drawable_elements,
        "svg_bytes": svg_bytes,
        "dxf_bytes": dxf_bytes,
        "png_bytes": png_bytes,
        "warnings": warnings,
    }


def _projectable_shape(shape: Any) -> Any:
    if hasattr(shape, "project_to_viewport"):
        return shape
    part = getattr(shape, "part", None)
    if part is not None and hasattr(part, "project_to_viewport"):
        return part
    raise TypeError("shape must provide project_to_viewport() or a .part that does")


def _bbox_dict(bbox: Any) -> dict[str, float]:
    return {
        "min_x": float(bbox.min.X),
        "min_y": float(bbox.min.Y),
        "min_z": float(bbox.min.Z),
        "max_x": float(bbox.max.X),
        "max_y": float(bbox.max.Y),
        "max_z": float(bbox.max.Z),
        "width": float(bbox.size.X),
        "depth": float(bbox.size.Y),
        "height": float(bbox.size.Z),
    }


def _label_bbox(label_bbox: tuple[float, float, float, float] | None) -> dict[str, float] | None:
    if label_bbox is None:
        return None
    min_x, min_y, max_x, max_y = label_bbox
    return {
        "min_x": float(min_x),
        "min_y": float(min_y),
        "max_x": float(max_x),
        "max_y": float(max_y),
        "width": float(max_x - min_x),
        "height": float(max_y - min_y),
    }


def _lint_warning(issue: Any) -> str:
    severity = getattr(issue, "severity", "warning")
    code = getattr(issue, "code", "")
    message = getattr(issue, "message", str(issue))
    return f"{severity}: {code}: {message}" if code else f"{severity}: {message}"

def _is_expected_2d_projection_gap(issue: Any) -> bool:
    """Ignore Z-dimension warnings caused by linting a 2D projected view."""
    code = getattr(issue, "code", "")
    message = getattr(issue, "message", str(issue))
    return code == "missing_principal_dimension" and "Z extent (0 mm)" in message


def write_drawing(
    shape: Any,
    out_dir: Path,
    *,
    title: str,
    number: str = "",
) -> DrawingArtifacts:
    out_dir.mkdir(parents=True, exist_ok=True)
    svg_path = out_dir / "drawing.svg"
    dxf_path = out_dir / "drawing.dxf"
    png_path = out_dir / "drawing.png"
    dims_path = out_dir / "drawing.dims.json"
    lint_path = out_dir / "drawing-lint.json"

    from build123d import Compound, Draft, ExportDXF, ExportSVG, LineType, Location, Unit, Vector
    from build123d_drafting import Dimension, TitleBlock, lint_drawing

    model = _projectable_shape(shape)
    model_bbox = model.bounding_box()
    center = model_bbox.center()
    max_span = max(float(model_bbox.size.X), float(model_bbox.size.Y), float(model_bbox.size.Z), 1.0)
    viewport_origin = (center.X, center.Y, center.Z + max_span * 4.0)
    viewport_up = (0.0, 1.0, 0.0)
    look_at = (center.X, center.Y, center.Z)

    visible, hidden = model.project_to_viewport(
        viewport_origin=viewport_origin,
        viewport_up=viewport_up,
        look_at=look_at,
    )
    view_edges = list(visible) + list(hidden)
    if not view_edges:
        raise ValueError("project_to_viewport produced no drawable edges")

    view_shape = Compound(children=view_edges)
    view_bbox = view_shape.bounding_box()
    draft = Draft(font_size=2.5, decimal_precision=2)
    dim_distance = max(draft.font_size * 4.0, 8.0)

    dim_width = Dimension(
        (view_bbox.min.X, view_bbox.min.Y, 0.0),
        (view_bbox.max.X, view_bbox.min.Y, 0.0),
        "below",
        dim_distance,
        draft,
    )
    dim_depth = Dimension(
        (view_bbox.max.X, view_bbox.min.Y, 0.0),
        (view_bbox.max.X, view_bbox.max.Y, 0.0),
        "right",
        dim_distance,
        draft,
    )

    title_block_width = max(170.0, float(view_bbox.size.X) + 2.0 * dim_distance)
    title_block = TitleBlock(
        part_name=title,
        drawing_number=number,
        general_tolerance="ISO 2768-m",
        designed_by="Millwright",
        width=title_block_width,
        draft=draft,
    )
    title_block_x = float(view_bbox.min.X)
    title_block_y = float(view_bbox.min.Y) - dim_distance - float(title_block.block_bbox["height"]) - draft.font_size * 4.0
    title_block_shape = title_block.moved(Location(Vector(title_block_x, title_block_y, 0.0)))

    svg = ExportSVG(unit=Unit.MM, margin=5.0)
    svg.add_layer("Visible", line_weight=0.18)
    svg.add_layer("Hidden", line_color=(99, 99, 99), line_type=LineType.DOT, line_weight=0.12)
    svg.add_layer("Annotations", line_weight=0.15)
    svg.add_shape(visible, layer="Visible")
    if hidden:
        svg.add_shape(hidden, layer="Hidden")
    svg.add_shape([dim_width, dim_depth, title_block_shape], layer="Annotations")
    svg.write(svg_path)

    dxf = ExportDXF(unit=Unit.MM)
    dxf.add_layer("VISIBLE", line_weight=0.18)
    dxf.add_layer("HIDDEN", line_type=LineType.DOT, line_weight=0.13)
    dxf.add_layer("ANNOTATIONS", line_weight=0.15)
    dxf.add_shape(visible, layer="VISIBLE")
    if hidden:
        dxf.add_shape(hidden, layer="HIDDEN")
    dxf.add_shape([dim_width, dim_depth, title_block_shape], layer="ANNOTATIONS")
    dxf.write(dxf_path)

    drawing_issues = lint_drawing(
        [dim_width, dim_depth],
        part_bbox=view_bbox,
        view_shapes=[view_shape],
    )
    warnings = [
        _lint_warning(issue)
        for issue in drawing_issues
        if not _is_expected_2d_projection_gap(issue)
    ]

    dims_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "units": "mm",
                "view": {
                    "name": "top",
                    "viewport_origin": list(viewport_origin),
                    "viewport_up": list(viewport_up),
                    "look_at": list(look_at),
                    "model_bbox": _bbox_dict(model_bbox),
                    "projected_bbox": _bbox_dict(view_bbox),
                },
                "annotations": {
                    "title_block": {
                        "helper": TitleBlock.__name__,
                        "title": title,
                        "drawing_number": number,
                        "general_tolerance": "ISO 2768-m",
                        "designed_by": "Millwright",
                        "bbox": dict(title_block.block_bbox),
                        "placement": {"x": title_block_x, "y": title_block_y},
                    },
                    "dim_width": {
                        "helper": Dimension.__name__,
                        "label": dim_width.label,
                        "measured_length_mm": float(dim_width.measured_length),
                        "label_bbox": _label_bbox(dim_width.label_bbox),
                    },
                    "dim_depth": {
                        "helper": Dimension.__name__,
                        "label": dim_depth.label,
                        "measured_length_mm": float(dim_depth.measured_length),
                        "label_bbox": _label_bbox(dim_depth.label_bbox),
                    },
                },
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    _rasterize_svg(svg_path, png_path)

    lint = _lint(svg_path, dxf_path, png_path, dims_path)
    warnings.extend(lint["warnings"])
    lint["warnings"] = warnings
    lint_path.write_text(json.dumps(lint, indent=2, sort_keys=True), encoding="utf-8")

    return DrawingArtifacts(
        svg=svg_path if svg_path.exists() else None,
        dxf=dxf_path if dxf_path.exists() else None,
        png=png_path if png_path.exists() else None,
        dims_json=dims_path if dims_path.exists() else None,
        lint_json=lint_path,
        warnings=tuple(warnings),
    )
