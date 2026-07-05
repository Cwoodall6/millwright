"""Load fab profiles from TOML files in this package."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


PROFILES_DIR = Path(__file__).resolve().parent
BomStrictness = Literal["strict", "permissive"]


class UnknownFabError(ValueError):
    """Raised when no TOML file matches the requested fab."""


@dataclass(frozen=True)
class DrcRules:
    trace_width_min_mm: float
    clearance_min_mm: float
    hole_diameter_min_mm: float
    annular_ring_min_mm: float
    board_thickness_mm_options: list[float]
    default_board_thickness_mm: float


@dataclass(frozen=True)
class Pricing:
    small_board_usd: float
    extra_per_part_assembled_usd: float


@dataclass(frozen=True)
class FabProfile:
    name: str
    homepage: str
    default_bom_strictness: BomStrictness
    drc: DrcRules
    pricing: Pricing
    parts_standard: frozenset[str] = field(default_factory=frozenset)
    parts_extended: frozenset[str] = field(default_factory=frozenset)


def load_fab_profile(fab: str) -> FabProfile:
    path = PROFILES_DIR / f"{fab}.toml"
    if not path.exists():
        raise UnknownFabError(f"no profile for fab={fab!r} (looked at {path})")
    raw = tomllib.loads(path.read_text())
    return FabProfile(
        name=raw["fab"]["name"],
        homepage=raw["fab"]["homepage"],
        default_bom_strictness=raw["fab"]["default_bom_strictness"],
        drc=DrcRules(**raw["drc"]),
        pricing=Pricing(**raw["pricing"]),
        parts_standard=frozenset(raw["parts_library"].get("standard", [])),
        parts_extended=frozenset(raw["parts_library"].get("extended", [])),
    )


def is_part_in_library(profile: FabProfile, lcsc: str) -> bool:
    return lcsc in profile.parts_standard or lcsc in profile.parts_extended
