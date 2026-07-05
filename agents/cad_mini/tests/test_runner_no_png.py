"""Regression guard: cad-mini must never write PNG or GIF artifacts.

PNG/GIF rendering belongs to agents/cad/runner.py only. If anyone
re-introduces a render call into agents/cad_mini/runner.py, this test
catches it before the local-model context budget breaks.
"""
from __future__ import annotations

from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def _assert_no_image_artifacts(run_dir: Path) -> None:
    for ext in ("png", "gif", "jpg", "jpeg", "svg"):
        matches = list(run_dir.rglob(f"*.{ext}"))
        assert not matches, f"unexpected {ext} artifact(s): {matches}"


def test_single_part_writes_no_images(single_part_project: Path):
    report = run_cad_mini(single_part_project)
    _assert_no_image_artifacts(Path(report["run_dir"]))


def test_multi_part_writes_no_images(multi_part_project: Path):
    report = run_cad_mini(multi_part_project)
    _assert_no_image_artifacts(Path(report["run_dir"]))
