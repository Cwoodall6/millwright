from pathlib import Path

import pytest

from agents.cad.plan_render.inputs import (
    ApproachCardsInputs,
    load_inputs,
)
from agents.cad.plan_render.geom import load_project
from agents.cad.plan_render.screens import render_approach_cards
from agents.cad.plan_render.inputs import DecompositionInputs  # noqa: E402
from agents.cad.plan_render.screens import render_decomposition  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def test_approach_cards_with_contract(assert_snapshot):
    inputs = load_inputs(ApproachCardsInputs, FIXTURES / "approach-cards-default.json")
    pg = load_project(FIXTURES / "proj_with_contract")
    html = render_approach_cards(inputs, pg)
    # Behavioural invariants first — catch regressions even if snapshot is updated.
    assert html.startswith("<")
    assert 'class="cards"' in html
    assert 'data-choice="monocoque"' in html
    assert 'data-choice="two_piece"' in html
    assert 'onclick="toggleSelect(this)"' in html
    assert "Monocoque + snap lid" in html
    assert "Two-piece bolted" in html
    assert html.count("<svg ") == 2  # one SVG per approach card
    assert_snapshot(html, "approach-cards__with_contract.html")


def test_approach_cards_no_contract(assert_snapshot):
    inputs = load_inputs(ApproachCardsInputs, FIXTURES / "approach-cards-default.json")
    pg = load_project(FIXTURES / "proj_no_contract")
    html = render_approach_cards(inputs, pg)
    # No holes/connectors but cards still render
    assert html.count("<svg ") == 2
    assert "<circle" not in html  # no mounting holes drawn
    assert_snapshot(html, "approach-cards__no_contract.html")


def test_decomposition_with_contract(assert_snapshot):
    inputs = load_inputs(DecompositionInputs, FIXTURES / "decomposition-default.json")
    pg = load_project(FIXTURES / "proj_with_contract")
    html = render_decomposition(inputs, pg)
    # Static — no click handlers
    assert "data-choice" not in html
    assert "onclick" not in html
    assert 'class="mockup"' in html
    assert "base" in html
    assert "lid" in html
    assert "PCB into base" in html
    assert "M2 self-tap" in html  # literal text from assembly_order
    assert_snapshot(html, "decomposition__with_contract.html")


from agents.cad.plan_render.inputs import FastenerMapInputs  # noqa: E402
from agents.cad.plan_render.screens import render_fastener_map  # noqa: E402


def test_fastener_map_with_contract(assert_snapshot):
    inputs = load_inputs(FastenerMapInputs, FIXTURES / "fastener-map-default.json")
    pg = load_project(FIXTURES / "proj_with_contract")
    html = render_fastener_map(inputs, pg)
    # Static
    assert "data-choice" not in html
    # show_face_overlay surfaced
    assert "-z" in html
    # Visible-on-show-face fasteners get red; hidden get green. Check both classes appear.
    assert "fastener-visible" in html
    assert "fastener-hidden" in html
    # Reach 'tight' should be labelled distinctly
    assert "tight" in html
    assert_snapshot(html, "fastener-map__with_contract.html")


from agents.cad.plan_render.inputs import FilletSwatchesInputs  # noqa: E402
from agents.cad.plan_render.screens import render_fillet_swatches  # noqa: E402


def test_fillet_swatches(assert_snapshot):
    inputs = load_inputs(FilletSwatchesInputs, FIXTURES / "fillet-swatches-default.json")
    pg = load_project(FIXTURES / "proj_with_contract")  # geometry unused, kept for uniform signature
    html = render_fillet_swatches(inputs, pg)
    assert 'class="cards"' in html
    for fam_id in ("fine", "default", "soft"):
        assert f'data-choice="{fam_id}"' in html
    # Each family has 3 radii → 3 cross-sections per card → 9 total
    assert html.count("<svg ") == 9
    assert_snapshot(html, "fillet-swatches__default.html")


from agents.cad.plan_render.inputs import GridOverlayInputs  # noqa: E402
from agents.cad.plan_render.screens import render_grid_overlay  # noqa: E402


def test_grid_overlay(assert_snapshot):
    inputs = load_inputs(GridOverlayInputs, FIXTURES / "grid-overlay-default.json")
    pg = load_project(FIXTURES / "proj_with_contract")
    html = render_grid_overlay(inputs, pg)
    # One panel per pitch (interactive)
    for pitch in (3.0, 5.0, 8.0):
        assert f'data-choice="{pitch:g}"' in html
    assert html.count('<div class="card"') == 3
    # Functional holes from manifest should appear in every panel
    assert html.count("<circle") >= 4 * 3  # 4 holes × 3 panels minimum
    assert_snapshot(html, "grid-overlay__with_contract.html")
