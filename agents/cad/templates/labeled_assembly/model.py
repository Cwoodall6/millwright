"""Golden fixture: two-part assembly using the canonical children form."""
from build123d import Box, Compound, Part

from agents.cad.parts import build_assembly


def _body() -> Part:
    p = Box(20, 20, 5)
    p.label = "body"
    return p


def _lid() -> Part:
    p = Box(20, 20, 2)
    p.label = "lid"
    return p


result = _body()


def assemble() -> Compound:
    return build_assembly([_body(), _lid()])
