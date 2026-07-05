"""STL loading with volume-aware Solid output.

build123d 0.10's ``b3d.import_stl()`` returns a Face with ``volume=0`` that
segfaults when used in boolean operations with Solids.  This helper loads an
STL as a proper build123d Solid by reconstructing the B-rep from the
triangulation:

1. Read the STL into an OCCT Poly_Triangulation via RWStl.
2. Build one planar triangular face per triangle using
   BRepBuilderAPI_MakePolygon + BRepBuilderAPI_MakeFace.
3. Sew all faces into a single TopoDS_Shell with BRepBuilderAPI_Sewing.
4. Wrap the shell in a Solid via BRepBuilderAPI_MakeSolid.
5. Return the result as a build123d Solid (volume and boolean ops work).

Determinism: OCCT sewing on a fixed triangulation is bit-stable given the
same input STL.
"""
from __future__ import annotations

from pathlib import Path

import build123d as b3d
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_MakeSolid,
    BRepBuilderAPI_Sewing,
)
from OCP.RWStl import RWStl
from OCP.TopoDS import TopoDS
from OCP.TopAbs import TopAbs_SHELL
from OCP.gp import gp_Pnt


def load_stl_as_part(stl_path: Path | str) -> b3d.Solid:
    """Load an STL file and return it as a build123d Solid with usable
    ``.volume`` and boolean operators.

    Each triangle in the STL is turned into a planar OCCT face; all faces are
    sewn into a closed shell; the shell is wrapped in a Solid.  The result
    supports ``+``, ``&``, ``-``, ``.volume``, ``.bounding_box()``, and
    ``.moved()``.

    Raises:
        ValueError: If the STL cannot be read or the shell/solid cannot be
            constructed.
    """
    triangulation = RWStl.ReadFile_s(str(stl_path))
    if triangulation is None:
        raise ValueError(f"Failed to read STL file: {stl_path}")

    sewer = BRepBuilderAPI_Sewing(1e-3)  # 1 µm tolerance, fixed
    for i in range(1, triangulation.NbTriangles() + 1):
        tri = triangulation.Triangle(i)
        n1, n2, n3 = tri.Get()
        p1 = triangulation.Node(n1)
        p2 = triangulation.Node(n2)
        p3 = triangulation.Node(n3)
        poly = BRepBuilderAPI_MakePolygon(
            gp_Pnt(p1.X(), p1.Y(), p1.Z()),
            gp_Pnt(p2.X(), p2.Y(), p2.Z()),
            gp_Pnt(p3.X(), p3.Y(), p3.Z()),
            True,  # close the polygon
        )
        sewer.Add(BRepBuilderAPI_MakeFace(poly.Wire()).Face())

    sewer.Perform()
    result = sewer.SewedShape()

    if result.ShapeType() != TopAbs_SHELL:
        raise ValueError(
            f"Sewing did not produce a shell (got {result.ShapeType()}): {stl_path}"
        )

    shell = TopoDS.Shell_s(result)
    solid_maker = BRepBuilderAPI_MakeSolid(shell)
    solid_maker.Build()
    if not solid_maker.IsDone():
        raise ValueError(f"BRepBuilderAPI_MakeSolid failed for: {stl_path}")

    return b3d.Solid(solid_maker.Solid())
