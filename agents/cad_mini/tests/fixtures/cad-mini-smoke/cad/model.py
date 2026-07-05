"""cad-mini smoke fixture — a single fillet-edged Box.

Used by tests and as a hand-runnable end-to-end example.
"""
from build123d import Axis, BuildPart, Box, fillet

with BuildPart() as bp:
    Box(20, 20, 5)
    edges = bp.edges().filter_by(Axis.Z)
    fillet(edges, radius=1.0)

result = bp.part
