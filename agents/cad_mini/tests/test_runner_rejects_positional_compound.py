"""Integration: positional Compound([a, b]) is rejected with a clear hint."""
from __future__ import annotations

import json
from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def _write_positional_model(project_root: Path) -> None:
    (project_root / "cad" / "model.py").write_text(
        "from build123d import Box, Compound, Part\n"
        "def _body() -> Part:\n"
        "    p = Box(20, 20, 5); p.label = 'body'; return p\n"
        "def _lid() -> Part:\n"
        "    p = Box(20, 20, 2); p.label = 'lid'; return p\n"
        "result = _body()\n"
        "def assemble() -> Compound:\n"
        "    return Compound([_body(), _lid()])\n"  # WRONG: strips .label
    )


def test_positional_compound_rejected_with_build_assembly_hint(multi_part_project: Path):
    _write_positional_model(multi_part_project)
    report = run_cad_mini(multi_part_project)
    assert report["status"] == "error"
    all_error_text = " ".join(report["errors"])
    assert "build_assembly" in all_error_text, (
        "error text must point at agents.cad.parts.build_assembly"
    )
