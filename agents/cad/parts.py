"""Labeled-part walker for assemble() return values.

Supports two shapes returned from `assemble()`:
- A single `Part` or `Solid` (treated as a one-part assembly; .label required).
  A `Part` is build123d's wrapper for a single conceptual part and is allowed
  even when it internally holds multiple non-fused TopoDS_Solids — common
  output from a `BuildPart()` context with adjacent (but not overlapping)
  features.
- A bare Compound built with the canonical assembly-tree form
  `Compound(label=..., children=[...])`, whose .children is non-empty.

The positional `Compound([body, lid])` form is rejected: build123d 0.10.0's
TopoDS_Compound copy path strips `.label` from inner shapes, making the
labels unrecoverable. Use the canonical form or the `build_assembly([...])`
helper below.

Spec: docs/superpowers/specs/2026-05-23-cad-system-nova3d-update-design.md §3.1
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import build123d as b3d


LABEL_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
RESERVED_LABELS = frozenset({"current"})


class LabelError(ValueError):
    """Raised when a labeled-part contract is violated."""


@dataclass(frozen=True)
class LabeledPart:
    name: str
    shape: object


def validate_label(label: str) -> None:
    """Raise LabelError if the label is missing, reserved, or malformed."""
    if not label:
        raise LabelError("part is missing a label (.label is empty)")
    if label.startswith("_"):
        raise LabelError(
            f"label {label!r} starts with underscore (reserved for internal use)"
        )
    if label in RESERVED_LABELS:
        raise LabelError(f"label {label!r} is reserved")
    if not LABEL_RE.fullmatch(label):
        raise LabelError(
            f"label {label!r} does not match regex {LABEL_RE.pattern}"
        )


def build_assembly(parts: list, *, root_label: str = "root") -> b3d.Compound:
    """Wrap `parts` in a canonical Compound(label=root_label, children=parts).

    Use this in `assemble()` instead of `Compound([body, lid])`; the
    positional form strips child labels in build123d 0.10.0.
    """
    return b3d.Compound(label=root_label, children=parts)


def _label_of(shape) -> str:
    return getattr(shape, "label", "") or ""


def collect_parts(shape) -> list[LabeledPart]:
    """Walk one level of `shape` and return [LabeledPart, ...].

    Raises LabelError on missing labels, duplicates, reserved names,
    labels that fail LABEL_RE, or on a Compound built with the
    label-stripping positional form.
    """
    # `Part` is a build123d wrapper for a single conceptual part. It IS a
    # Compound subclass but may contain multiple TopoDS_Solids inside when
    # BuildPart features did not fully fuse (touching faces, adjacent volumes).
    # Treat it as single-part regardless of internal solid count.
    if isinstance(shape, b3d.Part):
        label = _label_of(shape)
        validate_label(label)
        return [LabeledPart(name=label, shape=shape)]
    # A bare Solid is unambiguously single-part.
    if isinstance(shape, b3d.Solid):
        label = _label_of(shape)
        validate_label(label)
        return [LabeledPart(name=label, shape=shape)]
    if isinstance(shape, b3d.Compound):
        kids = list(shape.children)
        if not kids:
            # No anytree children. If the Compound was built with the
            # positional form `Compound([body, lid])`, OCCT's TopoDS_Compound
            # copy stripped child labels — we cannot recover them. If it is
            # a labeled wrapper around a single solid, accept as single-part.
            solids = list(shape.solids())
            if len(solids) > 1:
                raise LabelError(
                    "assemble() returned a positional Compound([...]); labels are "
                    "stripped by build123d's TopoDS_Compound copy. Use "
                    "`Compound(label='root', children=[...])` or "
                    "`agents.cad.parts.build_assembly([...])` instead."
                )
            label = _label_of(shape)
            validate_label(label)
            return [LabeledPart(name=label, shape=shape)]
        seen: set[str] = set()
        out: list[LabeledPart] = []
        for child in kids:
            label = _label_of(child)
            validate_label(label)
            if label in seen:
                raise LabelError(f"duplicate label {label!r}")
            seen.add(label)
            out.append(LabeledPart(name=label, shape=child))
        return out
    # Anything else: require a label and treat as single-part.
    label = _label_of(shape)
    validate_label(label)
    return [LabeledPart(name=label, shape=shape)]
