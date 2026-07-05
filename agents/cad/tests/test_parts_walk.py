"""Tests for agents/cad/parts.py — labeled-part walker."""
from __future__ import annotations

import pytest
import build123d as b3d

from agents.cad.parts import (
    LABEL_RE,
    LabelError,
    LabeledPart,
    build_assembly,
    collect_parts,
    validate_label,
)


def _box(label: str, size: float = 10.0) -> b3d.Part:
    p = b3d.Box(size, size, size)
    p.label = label
    return p


def test_label_re_accepts_snake_case():
    assert LABEL_RE.fullmatch("body")
    assert LABEL_RE.fullmatch("body_2")
    assert LABEL_RE.fullmatch("pcb_mount")


def test_label_re_rejects_bad_labels():
    bad = ["Body", "2body", "body,lid", "body-lid", "body lid", "",
           "x" * 33, "_anon", "current"]
    for label in bad:
        if label in ("current", "_anon"):
            with pytest.raises(LabelError):
                validate_label(label)
        else:
            assert not LABEL_RE.fullmatch(label), f"unexpectedly matched: {label!r}"


def test_validate_label_rejects_reserved_names():
    for reserved in ("current", "_anon", "_internal"):
        with pytest.raises(LabelError, match="reserved|underscore"):
            validate_label(reserved)


def test_collect_parts_from_single_part_with_label():
    p = _box("solo")
    result = collect_parts(p)
    assert [lp.name for lp in result] == ["solo"]
    assert isinstance(result[0], LabeledPart)


def test_collect_parts_accepts_buildpart_with_multiple_internal_solids():
    """BuildPart can return a Part whose internal TopoDS_Solids did not fuse
    (touching faces, adjacent boxes). The walker must accept that as a
    single labeled part — a Part IS a Compound subclass but semantically
    represents one conceptual part, not a multi-part assembly."""
    with b3d.BuildPart() as bp:
        b3d.Box(10, 10, 10)
        b3d.Pos(10, 0, 0) * b3d.Box(5, 5, 5)  # touches but does not overlap
    part = bp.part
    part.label = "fragmented"
    assert isinstance(part, b3d.Part)
    result = collect_parts(part)
    assert [lp.name for lp in result] == ["fragmented"]


def test_collect_parts_from_single_part_without_label_raises():
    p = b3d.Box(10, 10, 10)
    p.label = ""
    with pytest.raises(LabelError, match="missing.*label"):
        collect_parts(p)


def test_collect_parts_from_compound_children_form():
    body = _box("body")
    lid = _box("lid")
    asm = b3d.Compound(label="root", children=[body, lid])
    result = collect_parts(asm)
    names = sorted(lp.name for lp in result)
    assert names == ["body", "lid"]


def test_build_assembly_preserves_labels():
    body = _box("body")
    lid = _box("lid")
    asm = build_assembly([body, lid])
    assert asm.label == "root"
    result = collect_parts(asm)
    names = sorted(lp.name for lp in result)
    assert names == ["body", "lid"]


def test_collect_parts_rejects_positional_compound():
    """The positional Compound([...]) form strips labels in build123d 0.10.0.
    The walker must reject it with a clear error pointing at the canonical fix."""
    body = _box("body")
    lid = _box("lid")
    asm = b3d.Compound([body, lid])
    # `.children` is empty in the positional form; this is the signal.
    assert not list(asm.children)
    with pytest.raises(LabelError, match="positional|children=|build_assembly"):
        collect_parts(asm)


def test_collect_parts_rejects_duplicate_labels():
    body1 = _box("body")
    body2 = _box("body", size=5)
    asm = b3d.Compound(label="root", children=[body1, body2])
    with pytest.raises(LabelError, match="duplicate"):
        collect_parts(asm)


def test_collect_parts_rejects_missing_label_in_multipart():
    body = _box("body")
    other = b3d.Box(5, 5, 5)
    other.label = ""
    asm = b3d.Compound(label="root", children=[body, other])
    with pytest.raises(LabelError, match="missing.*label"):
        collect_parts(asm)


def test_collect_parts_rejects_bad_regex_label():
    body = _box("Body")
    asm = b3d.Compound(label="root", children=[body])
    with pytest.raises(LabelError, match="regex|format"):
        collect_parts(asm)
