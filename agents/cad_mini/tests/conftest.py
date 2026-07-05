"""Shared fixtures for cad-mini runner tests."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def single_part_project(tmp_path: Path) -> Path:
    """Project with a single Box model.py and a minimal manifest."""
    root = tmp_path / "single_part_fixture"
    cad_dir = root / "cad"
    cad_dir.mkdir(parents=True)
    (cad_dir / "model.py").write_text(
        "from build123d import Box\n"
        "result = Box(20, 20, 5)\n"
    )
    (root / "manifest.json").write_text(json.dumps({
        "schema_version": 2,
        "project_name": "single_part_fixture",
        "agents": {},
    }, indent=2))
    (root / "project.toml").write_text('[project]\nname = "single_part_fixture"\n')
    return root


@pytest.fixture
def multi_part_project(tmp_path: Path) -> Path:
    """Project with a labeled two-part assembly."""
    root = tmp_path / "multi_part_fixture"
    cad_dir = root / "cad"
    cad_dir.mkdir(parents=True)
    (cad_dir / "model.py").write_text(
        "from build123d import Box, Compound, Part\n"
        "from agents.cad.parts import build_assembly\n"
        "def _body() -> Part:\n"
        "    p = Box(20, 20, 5); p.label = 'body'; return p\n"
        "def _lid() -> Part:\n"
        "    p = Box(20, 20, 2); p.label = 'lid'; return p\n"
        "result = _body()\n"
        "def assemble() -> Compound:\n"
        "    return build_assembly([_body(), _lid()])\n"
    )
    (root / "manifest.json").write_text(json.dumps({
        "schema_version": 2,
        "project_name": "multi_part_fixture",
        "agents": {},
    }, indent=2))
    (root / "project.toml").write_text('[project]\nname = "multi_part_fixture"\n')
    return root


def run_cad_mini(project_root: Path, *extra_args: str) -> dict:
    """Invoke runner.py as a subprocess; return parsed JSON report."""
    runner = REPO_ROOT / "agents" / "cad_mini" / "runner.py"
    cmd = [sys.executable, str(runner), "--project", str(project_root), *extra_args]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT)
    if not result.stdout.strip():
        raise RuntimeError(f"runner.py produced no stdout\nstderr:\n{result.stderr}")
    last = result.stdout.strip().splitlines()[-1]
    return json.loads(last)
