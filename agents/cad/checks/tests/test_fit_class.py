from __future__ import annotations

import pytest

from agents.cad.checks.types import FitClass, MaterialProfile


def _profile():
    return MaterialProfile(
        material="PLA",
        layer_mm=0.2,
        slip_per_side_mm=0.20,
        press_per_side_mm=-0.05,
        max_overhang_deg=60.0,
        max_bridge_mm=10.0,
        transition_per_side_mm=0.10,
        free_per_side_mm=0.30,
        snap_clearance_mm=0.30,
        heatset_m3_pilot_mm=4.0,
        clearance_m3_diameter_mm=3.4,
        heatset_vendor="mcmaster_92160A130",
    )


def test_fit_slide_returns_slip_per_side():
    p = _profile()
    assert p.fit(FitClass.SLIDE) == 0.20


def test_fit_press_returns_negative_clearance():
    p = _profile()
    assert p.fit(FitClass.PRESS) == -0.05


def test_fit_all_classes_resolve():
    p = _profile()
    expected = {
        FitClass.PRESS: -0.05,
        FitClass.TRANSITION: 0.10,
        FitClass.SLIDE: 0.20,
        FitClass.FREE: 0.30,
        FitClass.SNAP: 0.30,
        FitClass.HEATSET_M3: 4.0,
        FitClass.CLEARANCE_M3: 3.4,
    }
    for fc, val in expected.items():
        assert p.fit(fc) == val


def test_fit_class_string_value_round_trips():
    assert FitClass.SLIDE.value == "slide"
    assert FitClass("slide") is FitClass.SLIDE


def test_material_defaults_expose_all_fit_classes():
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS

    for material, profile in MATERIAL_DEFAULTS.items():
        # Every default must be able to answer every FitClass — no KeyError.
        for fc in FitClass:
            profile.fit(fc)
        # Heat-set vendor must be a non-empty pinned string, not a range.
        assert isinstance(profile.heatset_vendor, str) and profile.heatset_vendor


def test_pla_default_pins_mcmaster_heatset():
    from agents.cad.checks.defaults import MATERIAL_DEFAULTS
    pla = MATERIAL_DEFAULTS["PLA"]
    assert pla.heatset_vendor == "mcmaster_92160A130"
    assert pla.heatset_m3_pilot_mm == pytest.approx(4.0, abs=0.001)
