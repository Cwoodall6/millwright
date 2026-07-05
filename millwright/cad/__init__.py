"""Compatibility aliases for the current CAD package."""

from __future__ import annotations

import importlib
import sys

_TARGET = "agents.cad"
_target = importlib.import_module(_TARGET)

for _name in (
    "checks",
    "dimensioner",
    "freecad_assembly",
    "investigation",
    "organic",
    "parts",
    "plan_render",
    "render",
    "runner",
):
    try:
        sys.modules[f"{__name__}.{_name}"] = importlib.import_module(f"{_TARGET}.{_name}")
    except ModuleNotFoundError:
        pass


def __getattr__(name: str):
    return getattr(_target, name)


__all__ = getattr(_target, "__all__", [])

