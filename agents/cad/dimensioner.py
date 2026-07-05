"""Extract semantic features (holes, fillets) from a build123d shape.

The public entry point `extract_features(shape) -> Features` walks the
shape's faces and edges via the public build123d API and returns
immutable summary data. Failures are total: any internal exception is
caught and surfaced as a warning string in `Features.warnings`; the
function never raises.

`build123d` is imported lazily inside `extract_features` and its
helpers so that this module can be imported (and partially exercised)
without the heavy CAD dependency on the import path.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import math


# ── public types ──────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Hole:
    diameter_mm: float
    depth_mm: float
    center: tuple[float, float, float]
    axis: tuple[float, float, float]


@dataclass(frozen=True, slots=True)
class Fillet:
    radius_mm: float
    edge_length_mm: float


@dataclass(frozen=True, slots=True)
class HoleSummary:
    diameter_mm: float
    count: int


@dataclass(frozen=True, slots=True)
class FilletSummary:
    radius_mm: float
    count: int


@dataclass(frozen=True, slots=True)
class Features:
    holes: tuple[Hole, ...]
    fillets: tuple[Fillet, ...]
    holes_summary: tuple[HoleSummary, ...]
    fillets_summary: tuple[FilletSummary, ...]
    warnings: tuple[str, ...] = ()


EMPTY_FEATURES = Features((), (), (), ())


# ── tunables ──────────────────────────────────────────────────────

ROUND_DECIMALS = 2
"""Decimals retained when rounding diameter/radius/depth values."""

MIN_HOLE_DEPTH_MM = 0.05
"""Cylindrical faces shorter than this are treated as boolean-glitch slivers."""

MAX_FILLET_RADIUS_MM = 25.0
"""Circular edges with radius >= this are filtered out as silhouette arcs."""

FULL_REVOLUTION_TOLERANCE_RAD = 1e-3
"""How close to 2π the U-parameter span must be for a cylindrical face to
count as a full-revolution cylinder (i.e. a real hole, not a fillet arc)."""


# ── public entry point ──────────────────────────────────────────────


def extract_features(shape: Any) -> Features:
    """Return semantic features for `shape`. Never raises.

    Any unexpected exception during extraction yields `EMPTY_FEATURES`
    plus a single warning describing the failure. Per-feature failures
    drop the offending feature and append a warning while the rest of
    the extraction proceeds.
    """
    try:
        holes, hole_warnings = _holes(shape)
        fillets, fillet_warnings = _fillets(shape)
    except Exception as exc:  # noqa: BLE001  — soft fallback by design
        return Features(
            holes=(),
            fillets=(),
            holes_summary=(),
            fillets_summary=(),
            warnings=(f"dimensioner failed: {type(exc).__name__}: {exc}",),
        )
    return Features(
        holes=tuple(holes),
        fillets=tuple(fillets),
        holes_summary=_summarize_holes(holes),
        fillets_summary=_summarize_fillets(fillets),
        warnings=tuple(hole_warnings + fillet_warnings),
    )


# ── extraction helpers (filled in by later tasks) ────────────────────────


def _holes(shape: Any) -> tuple[list[Hole], list[str]]:
    """Find cylindrical faces on `shape` and return them as Hole records.

    Only full-revolution cylindrical faces are counted as holes. Partial
    cylinder surfaces — produced by filleted edges, for example — also
    have GeomType.CYLINDER but sweep less than 2π, so they are filtered
    out here.

    For each surviving face we read the cylinder's radius and axis
    direction from the geometry adaptor. Centre is the face center.
    Depth is the extent of the face's bounding box along the axis.

    Through-hole vs blind-hole is not distinguished in v1; both surface
    as `Hole` entries.
    """
    import build123d as b3d  # lazy
    from OCP.BRepTools import BRepTools  # lazy

    out: list[Hole] = []
    warnings: list[str] = []

    try:
        cyl_faces = shape.faces().filter_by(b3d.GeomType.CYLINDER)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"face walk failed: {type(exc).__name__}: {exc}")
        return out, warnings

    for idx, face in enumerate(cyl_faces):
        try:
            # Full-revolution gate: a partial cylinder (e.g. fillet sweep)
            # has the same GeomType but its U-span is < 2π.
            umin, umax, _vmin, _vmax = BRepTools.UVBounds_s(face.wrapped)
            if (umax - umin) < 2 * math.pi - FULL_REVOLUTION_TOLERANCE_RAD:
                continue

            surface = face.geom_adaptor()
            cyl = surface.Cylinder()
            radius = float(cyl.Radius())
            ax = cyl.Axis().Direction()
            axis = (float(ax.X()), float(ax.Y()), float(ax.Z()))

            center_pt = face.center()
            center = (float(center_pt.X), float(center_pt.Y), float(center_pt.Z))

            # Depth = projection of the face bbox span onto the axis.
            bb = face.bounding_box()
            span = (bb.size.X, bb.size.Y, bb.size.Z)
            depth = abs(span[0] * axis[0] + span[1] * axis[1] + span[2] * axis[2])
            if depth < MIN_HOLE_DEPTH_MM:
                continue

            out.append(Hole(
                diameter_mm=round(radius * 2, ROUND_DECIMALS),
                depth_mm=round(depth, ROUND_DECIMALS),
                center=center,
                axis=axis,
            ))
        except Exception as exc:  # noqa: BLE001
            warnings.append(
                f"hole inspect failed on face #{idx}: {type(exc).__name__}: {exc}"
            )

    return out, warnings


def _fillets(shape: Any) -> tuple[list[Fillet], list[str]]:
    """Find circular edges on `shape` and return them as Fillet records.

    Two filters apply:
      1. Closed circular edges (full circles) are skipped — those are
         hole rims, not fillets.
      2. Edges with radius >= MAX_FILLET_RADIUS_MM are skipped — those
         are usually silhouette arcs (e.g. a J-hook profile), not fillets.

    Each surviving arc becomes one Fillet; deduplication happens in
    `_summarize_fillets`.
    """
    import build123d as b3d  # lazy

    out: list[Fillet] = []
    warnings: list[str] = []

    try:
        circular = shape.edges().filter_by(b3d.GeomType.CIRCLE)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"edge walk failed: {type(exc).__name__}: {exc}")
        return out, warnings

    for idx, edge in enumerate(circular):
        try:
            if edge.is_closed:
                continue  # full circle — hole rim, not a fillet
            radius = float(edge.radius)
            if radius >= MAX_FILLET_RADIUS_MM:
                continue
            length = float(edge.length)
            out.append(Fillet(
                radius_mm=round(radius, ROUND_DECIMALS),
                edge_length_mm=round(length, ROUND_DECIMALS),
            ))
        except Exception as exc:  # noqa: BLE001
            warnings.append(
                f"fillet inspect failed on edge #{idx}: {type(exc).__name__}: {exc}"
            )

    return out, warnings


def _summarize_holes(holes: list[Hole]) -> tuple[HoleSummary, ...]:
    """Group holes by rounded diameter; sort ascending."""
    counts: dict[float, int] = {}
    for h in holes:
        key = round(h.diameter_mm, ROUND_DECIMALS)
        counts[key] = counts.get(key, 0) + 1
    return tuple(
        HoleSummary(diameter_mm=d, count=c)
        for d, c in sorted(counts.items())
    )


def _summarize_fillets(fillets: list[Fillet]) -> tuple[FilletSummary, ...]:
    """Group fillets by rounded radius; sort ascending."""
    counts: dict[float, int] = {}
    for f in fillets:
        key = round(f.radius_mm, ROUND_DECIMALS)
        counts[key] = counts.get(key, 0) + 1
    return tuple(
        FilletSummary(radius_mm=r, count=c)
        for r, c in sorted(counts.items())
    )
