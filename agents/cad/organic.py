"""Organic-shape helpers — pure build123d / OCP NURBS wrappers.

v1 ships sweep/loft/BSpline wrappers only. An SDF->Solid bridge is
deferred to a follow-up spec; see refs/organic-shapes.md.

Spec: docs/superpowers/specs/2026-05-23-cad-system-nova3d-update-design.md sec 6
"""

from __future__ import annotations

import build123d as b3d


def ridge_blend(
    profile_a: b3d.Wire,
    profile_b: b3d.Wire,
    *,
    tangent_a: b3d.Vector | None = None,
    tangent_b: b3d.Vector | None = None,
) -> b3d.Face:
    """Return a single Face that ruled-blends profile_a to profile_b.

    Tangent vectors, when given, would control the surface slope at each
    rail endpoint. They are reserved for a follow-up; pass None for v1.
    """
    if tangent_a is not None or tangent_b is not None:
        raise NotImplementedError(
            "ridge_blend tangent control is reserved for a follow-up; "
            "pass tangent_a=tangent_b=None for v1"
        )
    result = b3d.Face.make_surface_from_curves(profile_a, profile_b)
    # build123d 0.10.0 returns a Shell wrapping a single Face when given
    # multi-edge wires; unwrap to a Face for a consistent return type.
    if isinstance(result, b3d.Face):
        return result
    faces = result.faces()
    if not faces:
        raise ValueError("ridge_blend produced no faces")
    if len(faces) > 1:
        raise ValueError(
            f"ridge_blend produced {len(faces)} faces; expected exactly one"
        )
    return faces[0]


def swept_skin(rail: b3d.Wire, sections: list[b3d.Wire]) -> b3d.Solid:
    """Sweep `sections` along `rail`, returning a Solid.

    `rail` defines the centerline path; the caller is responsible for
    placing each section wire at the correct location along the rail.
    Wire sections are converted to planar Faces so the result is a solid.
    """
    if len(sections) < 2:
        raise ValueError("swept_skin needs at least 2 sections")
    face_sections = [
        s if isinstance(s, b3d.Face) else b3d.Face(s) for s in sections
    ]
    swept = b3d.sweep(sections=face_sections, path=rail, multisection=True)
    if isinstance(swept, b3d.Solid):
        return swept
    solids = swept.solids() if hasattr(swept, "solids") else []
    if not solids:
        raise ValueError(
            f"swept_skin produced no solids (got {type(swept).__name__})"
        )
    return solids[0]


def control_grid_surface(
    grid: list[list[b3d.Vector]],
) -> b3d.Face:
    """Build a Bezier-surface Face from a 2D control grid of Vectors.

    `grid` is row-major: grid[v][u] is the control point at (u, v). The
    Bezier degree along each axis is implicitly (N - 1) where N is the
    number of control points along that axis. For a bicubic patch, pass
    a 4x4 grid.

    Note: build123d 0.10.0's `Face.make_bezier_surface` does not accept
    explicit degree parameters; the surface degree is implicitly N-1 on
    each axis (N = control-points-per-row/column).
    """
    n_v = len(grid)
    if n_v == 0:
        raise ValueError("control_grid_surface: empty grid")
    n_u = len(grid[0])
    if any(len(row) != n_u for row in grid):
        raise ValueError("control_grid_surface: rows have inconsistent length")
    if n_u < 2 or n_v < 2:
        raise ValueError(
            f"control_grid_surface: grid {n_v}x{n_u} too small; "
            f"each axis needs >= 2 control points"
        )
    return b3d.Face.make_bezier_surface(grid)
