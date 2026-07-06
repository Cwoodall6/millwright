"""Structured geometry inspection for CAD run artifacts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agents.cad.dimensioner import extract_features


def _round(value: float, ndigits: int = 4) -> float:
    return round(float(value), ndigits)


def _bbox_dict(shape: Any) -> dict[str, float]:
    bbox = shape.bounding_box()
    return {
        "x": _round(bbox.size.X, 3),
        "y": _round(bbox.size.Y, 3),
        "z": _round(bbox.size.Z, 3),
    }


def _center_dict(shape: Any) -> dict[str, float]:
    bbox = shape.bounding_box()
    center = bbox.center()
    return {
        "x": _round(center.X, 3),
        "y": _round(center.Y, 3),
        "z": _round(center.Z, 3),
    }


def _topology(shape: Any) -> dict[str, int]:
    return {
        "faces": len(shape.faces()),
        "edges": len(shape.edges()),
        "vertices": len(shape.vertices()),
    }


def _face_inventory(shape: Any) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for face in shape.faces():
        key = str(getattr(face, "geom_type", None) or type(face).__name__)
        area = _round(getattr(face, "area", 0.0), 4)
        entry = grouped.setdefault(key, {"type": key, "count": 0, "area_mm2": 0.0})
        entry["count"] += 1
        entry["area_mm2"] = _round(entry["area_mm2"] + area, 4)
    return sorted(grouped.values(), key=lambda item: item["type"])


def _features(shape: Any) -> tuple[dict[str, Any], list[str]]:
    features = extract_features(shape)
    return (
        {
            "holes": [
                {
                    "diameter_mm": h.diameter_mm,
                    "depth_mm": h.depth_mm,
                    "center": list(h.center),
                    "axis": list(h.axis),
                }
                for h in features.holes
            ],
            "fillets": [
                {"radius_mm": f.radius_mm, "edge_length_mm": f.edge_length_mm}
                for f in features.fillets
            ],
            "holes_summary": [
                {"diameter_mm": h.diameter_mm, "count": h.count}
                for h in features.holes_summary
            ],
            "fillets_summary": [
                {"radius_mm": f.radius_mm, "count": f.count}
                for f in features.fillets_summary
            ],
        },
        list(features.warnings),
    )


def inspect_shape(shape: Any, *, label: str = "model") -> dict[str, Any]:
    feature_report, warnings = _features(shape)
    return {
        "schema_version": 1,
        "label": label,
        "measure": {
            "volume_mm3": _round(shape.volume, 4),
            "area_mm2": _round(shape.area, 4),
            "bbox_mm": _bbox_dict(shape),
            "center_mm": _center_dict(shape),
            "topology": _topology(shape),
            "face_inventory": _face_inventory(shape),
        },
        "features": feature_report,
        "warnings": warnings,
    }


def write_inspection(
    shape: Any,
    path: Path,
    *,
    label: str = "model",
) -> tuple[dict[str, Any], list[str]]:
    report = inspect_shape(shape, label=label)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report, list(report.get("warnings", []))
