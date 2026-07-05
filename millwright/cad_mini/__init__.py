"""Compatibility aliases for the current CAD-mini package."""

from __future__ import annotations

import importlib
import sys

_TARGET = "agents.cad_mini"
_target = importlib.import_module(_TARGET)

for _name in ("runner",):
    sys.modules[f"{__name__}.{_name}"] = importlib.import_module(f"{_TARGET}.{_name}")


def __getattr__(name: str):
    return getattr(_target, name)


__all__ = getattr(_target, "__all__", [])

