"""Integration: cad-mini runs the same printability checks as cad."""
from __future__ import annotations

import json
from pathlib import Path

from agents.cad_mini.tests.conftest import run_cad_mini


def test_overhang_violation_reported(single_part_project: Path):
    """A ~75° overhang exceeds the PLA default of 60°. The model must
    opt in via printability_checks(); the runner then must surface the
    failing overhang check in report["checks"]["printability"]."""
    # Explicit utf-8: VTK/f3d (loaded by render tests earlier in the
    # session) calls setlocale(), dropping the locale encoding to ASCII —
    # the °/≈ in the comment below then crash a locale-encoded write.
    (single_part_project / "cad" / "model.py").write_text(
        "from build123d import BuildPart, Cone\n"
        "from agents.cad.checks.types import PrintSpec\n"
        "with BuildPart() as bp:\n"
        "    # Inverted cone — sidewall angle ≈ arctan(19/5) ≈ 75° from vertical.\n"
        "    Cone(bottom_radius=1, top_radius=20, height=5)\n"
        "result = bp.part\n"
        "def printability_checks():\n"
        "    return [PrintSpec(\n"
        "        label='cone',\n"
        "        part=result,\n"
        "        print_orientation=(0, 0, -1),\n"
        "        checks=[{'kind': 'overhang_angles', 'label': 'cone_overhang',\n"
        "                 'severity': 'warn', 'max_deg': 60.0}],\n"
        "    )]\n",
        encoding="utf-8",
    )
    report = run_cad_mini(single_part_project)
    printability = report.get("checks", {}).get("printability", [])
    assert printability, "report must include printability check results"
    failures = [r for r in printability if not r["passed"]]
    assert failures, "expected at least one printability check to fail on a ~75° overhang"


def test_material_profile_recorded(single_part_project: Path):
    report = run_cad_mini(single_part_project)
    mat = report.get("checks", {}).get("material_profile", {})
    assert mat.get("material"), "report must record the material profile name"
    assert mat.get("layer_mm"), "report must record the layer height"


def test_current_symlink_not_updated_on_check_failure(single_part_project: Path):
    """Bug regression: cad/current must only move to successful runs."""
    # Establish a known-good baseline run first
    good_report = run_cad_mini(single_part_project)
    assert good_report["status"] in ("ok", "ok-with-warnings")
    cad_dir = single_part_project / "cad"
    baseline_target = (cad_dir / "current").resolve()

    # Now write a model that triggers a blocker check failure.
    (single_part_project / "cad" / "model.py").write_text(
        "from build123d import BuildPart, Cone\n"
        "from agents.cad.checks.types import PrintSpec\n"
        "with BuildPart() as bp:\n"
        "    Cone(bottom_radius=1, top_radius=20, height=5)\n"
        "result = bp.part\n"
        "def printability_checks():\n"
        "    return [PrintSpec(\n"
        "        label='cone',\n"
        "        part=result,\n"
        "        print_orientation=(0, 0, -1),\n"
        "        checks=[{'kind': 'overhang_angles', 'label': 'cone_overhang',\n"
        "                 'severity': 'blocker', 'max_deg': 60.0}],\n"
        "    )]\n",
        encoding="utf-8",
    )
    bad_report = run_cad_mini(single_part_project)
    assert bad_report["status"] == "error"
    # The symlink must still point at the original successful run.
    assert (cad_dir / "current").resolve() == baseline_target, (
        "cad/current must not move when checks fail"
    )


def test_unknown_material_falls_back_with_consistent_name(single_part_project: Path):
    """If manifest declares an unrecognized material, the recorded
    material name must match what the numbers actually are (PLA), not
    the unrecognized declaration. material_default_used must be True."""
    manifest_path = single_part_project / "manifest.json"
    manifest_data = json.loads(manifest_path.read_text())
    # Add top-level "cad" config with unrecognized material.
    # material_profile is at top level, not in agents.cad.
    manifest_data["cad"] = {
        "material_profile": {
            "material": "TPU",  # not in MATERIAL_DEFAULTS
            "layer_mm": None,
            "slip_per_side_mm": None,
            "press_per_side_mm": None,
            "max_overhang_deg": None,
            "max_bridge_mm": None,
            "transition_per_side_mm": None,
            "free_per_side_mm": None,
            "snap_clearance_mm": None,
            "heatset_m3_pilot_mm": None,
            "clearance_m3_diameter_mm": None,
            "heatset_vendor": None,
        }
    }
    manifest_path.write_text(json.dumps(manifest_data, indent=2))
    report = run_cad_mini(single_part_project)
    checks = report.get("checks", {})
    assert checks.get("material_default_used") is True, "fell_back must be True"
    assert checks["material_profile"]["material"] == "PLA", (
        f"material name must be PLA (the numbers' source), "
        f"got {checks['material_profile']['material']!r}"
    )
