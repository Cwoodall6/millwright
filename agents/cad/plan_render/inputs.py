"""JSON input dataclasses with strict validation for each plan_render screen."""

import dataclasses
import json
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, Type, TypeVar, get_args, get_origin


class InputValidationError(ValueError):
    """Raised when an inputs.json payload fails to parse against a dataclass."""


@dataclass(frozen=True)
class SplitLine:
    axis: str  # "x" | "y" | "z"
    at_mm: float


@dataclass(frozen=True)
class Approach:
    id: str
    name: str
    split_lines: list[SplitLine]
    trade_offs: list[str]


@dataclass(frozen=True)
class ApproachCardsInputs:
    approaches: list[Approach]
    views: list[str] = field(default_factory=lambda: ["top"])


@dataclass(frozen=True)
class Part:
    id: str
    show_faces: list[str]
    fasteners: list[str]


@dataclass(frozen=True)
class DecompositionInputs:
    chosen_approach_id: str
    parts: list[Part]
    assembly_order: list[str]


@dataclass(frozen=True)
class Fastener:
    id: str
    thread: str
    type: str
    head_face: str
    xy_mm: tuple[float, float]
    reach: str  # "open" | "tight"


@dataclass(frozen=True)
class FastenerMapInputs:
    fasteners: list[Fastener]
    show_face_overlay: str


@dataclass(frozen=True)
class FilletFamily:
    id: str
    radii_mm: list[float]


@dataclass(frozen=True)
class FilletSwatchesInputs:
    families: list[FilletFamily]
    preview_edge_length_mm: float = 30.0


@dataclass(frozen=True)
class SnapFeature:
    id: str
    xy_mm: tuple[float, float]


@dataclass(frozen=True)
class GridOverlayInputs:
    grid_pitches_mm: list[float]
    snap_features: list[SnapFeature]


T = TypeVar("T")


def load_inputs(cls: Type[T], path: Path) -> T:
    """Load and strictly validate a JSON file against `cls`."""
    try:
        raw = json.loads(Path(path).read_text())
    except json.JSONDecodeError as e:
        raise InputValidationError(f"invalid JSON: {e}") from e
    return _build(cls, raw, path=str(path))


def _has_default(f: dataclasses.Field) -> bool:
    return f.default is not dataclasses.MISSING or f.default_factory is not dataclasses.MISSING


def _build(cls: Any, value: Any, *, path: str) -> Any:
    if is_dataclass(cls):
        if not isinstance(value, dict):
            raise InputValidationError(
                f"{path}: expected object for {cls.__name__}, got {type(value).__name__}"
            )
        known = {f.name for f in fields(cls)}
        unknown = set(value) - known
        if unknown:
            raise InputValidationError(
                f"{path}: unknown field(s) {sorted(unknown)} on {cls.__name__}"
            )
        kwargs: dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in value:
                if _has_default(f):
                    continue
                raise InputValidationError(
                    f"{path}: missing required field '{f.name}' on {cls.__name__}"
                )
            kwargs[f.name] = _build(f.type, value[f.name], path=f"{path}.{f.name}")
        return cls(**kwargs)

    origin = get_origin(cls)
    if origin is list:
        (inner,) = get_args(cls)
        if not isinstance(value, list):
            raise InputValidationError(f"{path}: expected list, got {type(value).__name__}")
        return [_build(inner, v, path=f"{path}[{i}]") for i, v in enumerate(value)]
    if origin is tuple:
        args = get_args(cls)
        if not isinstance(value, list) or len(value) != len(args):
            raise InputValidationError(f"{path}: expected list of {len(args)} elements")
        return tuple(_build(a, v, path=f"{path}[{i}]") for i, (a, v) in enumerate(zip(args, value)))

    # primitive
    if cls is str:
        if not isinstance(value, str):
            raise InputValidationError(f"{path}: expected str, got {type(value).__name__}")
        return value
    if cls is float:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise InputValidationError(f"{path}: expected number, got {type(value).__name__}")
        return float(value)
    if cls is int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise InputValidationError(f"{path}: expected int, got {type(value).__name__}")
        return value
    raise InputValidationError(f"{path}: unsupported type {cls!r}")
