"""Minimum wall-thickness check via OCCT ray casting.

For each face of the part, sample a UV grid and cast a ray from just
inside the surface along the inward normal; the distance to the first
exit is the local material thickness. A spot is a violation only when
at least two nearby samples (within the adjacency radius) are both
under the threshold — single grazing rays at fillets, chamfers, and
face borders are noise, a real thin wall is locally consistent.

Rejected alternative: negative-offset ``BRepOffsetAPI_MakeThickSolid``
(offset collapses ⇒ wall thinner than offset). It yields only a binary
signal with no location, and OCCT offset robustness on filleted bodies
is poor — frequent Standard_Failure on real parts. Ray casting degrades
gracefully instead.

Spec keys for ``min_wall``:
    part: build123d Part/Solid/Compound   (required)
    min_mm: float                          (required)
    max_samples: int = 400                 total sample budget per part
    skip_faces_below_mm2: float = 4.0      ignore slivers
"""
from __future__ import annotations

import math

from agents.cad.checks.types import CheckResult

_EPS_MM = 1e-3
_WORST_N = 5


def _sample_grid(n: int) -> list[tuple[float, float]]:
    """n-ish interior UV samples, away from face borders."""
    side = max(2, round(math.sqrt(n)))
    return [((i + 0.5) / side, (j + 0.5) / side)
            for i in range(side) for j in range(side)]


def min_wall(spec: dict) -> CheckResult:
    from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
    from OCP.gp import gp_Dir, gp_Lin, gp_Pnt

    part = spec["part"]
    min_mm = float(spec["min_mm"])
    max_samples = int(spec.get("max_samples", 400))
    skip_area = float(spec.get("skip_faces_below_mm2", 4.0))

    intersector = IntCurvesFace_ShapeIntersector()
    intersector.Load(part.wrapped, 1e-6)
    # Only thicknesses below the threshold matter; capping the ray keeps
    # the scan fast on bulky parts.
    cap = min_mm * 2.0

    faces = [f for f in part.faces() if f.area >= skip_area]
    total_area = sum(f.area for f in faces) or 1.0

    thin: list[tuple[float, float, float, float]] = []  # (x, y, z, thickness)
    n_sampled = 0
    grid_steps: list[float] = []

    for face in faces:
        n_face = max(4, int(max_samples * face.area / total_area))
        uvs = _sample_grid(n_face)
        grid_steps.append(math.sqrt(face.area / len(uvs)))
        for u, v in uvs:
            try:
                p = face.position_at(u, v)
                n = face.normal_at(u, v)
            except Exception:
                continue
            length = math.sqrt(n.X * n.X + n.Y * n.Y + n.Z * n.Z)
            if length < 1e-9:
                continue
            nx, ny, nz = n.X / length, n.Y / length, n.Z / length
            start = gp_Pnt(p.X - nx * _EPS_MM, p.Y - ny * _EPS_MM, p.Z - nz * _EPS_MM)
            try:
                line = gp_Lin(start, gp_Dir(-nx, -ny, -nz))
                intersector.Perform(line, 0.0, cap)
            except Exception:
                continue
            n_sampled += 1
            hits = sorted(
                intersector.WParameter(i + 1) for i in range(intersector.NbPnt())
                if intersector.WParameter(i + 1) > _EPS_MM
            )
            if not hits:
                continue  # thicker than cap
            thickness = hits[0] + _EPS_MM
            if thickness < min_mm:
                thin.append((p.X, p.Y, p.Z, thickness))

    # Adjacency filter: a violation needs a corroborating neighbor.
    adj_radius = max(2.0, 2.5 * (max(grid_steps) if grid_steps else 1.0))
    confirmed: list[tuple[float, float, float, float]] = []
    for i, a in enumerate(thin):
        for j, b in enumerate(thin):
            if i == j:
                continue
            d = math.dist(a[:3], b[:3])
            if d <= adj_radius:
                confirmed.append(a)
                break

    confirmed.sort(key=lambda t: t[3])
    worst = [
        {"point_mm": [round(x, 2), round(y, 2), round(z, 2)],
         "thickness_mm": round(t, 3)}
        for x, y, z, t in confirmed[:_WORST_N]
    ]

    return CheckResult(
        label=spec.get("label", "min_wall"),
        kind="min_wall",
        severity=spec.get("severity", "warn"),
        passed=not confirmed,
        evidence={"min_mm": min_mm, "n_samples": n_sampled,
                  "n_thin_samples": len(thin),
                  "n_confirmed": len(confirmed),
                  "adjacency_radius_mm": round(adj_radius, 2),
                  "worst": worst},
        threshold=min_mm,
    )
