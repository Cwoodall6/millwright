"""Smoke tests for the types module."""
from __future__ import annotations

import dataclasses
from typing import get_args

import pytest

from agents.cad.checks.types import (
    CheckResult,
    CheckSpec,
    MaterialProfile,
    PrintSpec,
    Severity,
    Step,
)


def test_severity_literal_values():
    # Severity is a Literal; values are these three strings exactly.
    assert get_args(Severity) == ("blocker", "warn", "info")


def test_check_result_construction_and_freeze():
    r = CheckResult(
        label="x",
        kind="min_distance",
        severity="blocker",
        passed=True,
        evidence={"actual_mm": 0.5, "required_mm": 0.4},
        threshold=0.4,
    )
    assert r.passed is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.passed = False  # frozen


def test_step_defaults():
    s = Step(
        label="insert pcb",
        actor=object(),     # any object — type is only checked at runtime by predicates
        motion=(0.0, 0.0, -5.0),
        against=[],
        checks=[],
    )
    assert s.severity == "blocker"
    assert s.transient is False


def test_print_spec_defaults():
    ps = PrintSpec(
        label="body printability",
        part=object(),
        print_orientation=(0.0, 0.0, -1.0),
        checks=[],
    )
    assert ps.show_faces is None
    assert ps.material_override is None


def test_check_spec_is_dict_alias():
    # CheckSpec is a typed dict — runtime is a plain dict.
    spec: CheckSpec = {"kind": "min_distance", "label": "x", "severity": "blocker"}
    assert spec["kind"] == "min_distance"


def test_material_profile_construction():
    mp = MaterialProfile(
        material="PETG",
        layer_mm=0.2,
        slip_per_side_mm=0.20,
        press_per_side_mm=-0.10,
        max_overhang_deg=55.0,
        max_bridge_mm=8.0,
        transition_per_side_mm=0.10,
        free_per_side_mm=0.30,
        snap_clearance_mm=0.30,
        heatset_m3_pilot_mm=4.0,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor="mcmaster_92160A130",
    )
    assert mp.material == "PETG"


def test_step_accepts_optional_joint_and_param_range():
    from agents.cad.checks.types import Step
    sentinel_joint = object()
    s = Step(
        label="t",
        actor=object(),
        motion=(0.0, 0.0, 0.0),
        against=[],
        checks=[],
        joint=sentinel_joint,
        param_range=(0.0, 10.0),
    )
    assert s.joint is sentinel_joint
    assert s.param_range == (0.0, 10.0)


def test_step_defaults_joint_fields_to_none():
    from agents.cad.checks.types import Step
    s = Step(label="t", actor=object(), motion=(0, 0, 0), against=[], checks=[])
    assert s.joint is None
    assert s.param_range is None
