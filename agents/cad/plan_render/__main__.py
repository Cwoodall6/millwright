"""CLI: python -m agents.cad.plan_render <screen> --project-dir <dir> --inputs <json> --out <html>"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .geom import load_project
from .inputs import (
    ApproachCardsInputs,
    DecompositionInputs,
    FastenerMapInputs,
    FilletSwatchesInputs,
    GridOverlayInputs,
    InputValidationError,
    load_inputs,
)
from .screens import (
    render_approach_cards,
    render_decomposition,
    render_fastener_map,
    render_fillet_swatches,
    render_grid_overlay,
)


_SCREENS = {
    "approach-cards": (ApproachCardsInputs, render_approach_cards),
    "decomposition": (DecompositionInputs, render_decomposition),
    "fastener-map": (FastenerMapInputs, render_fastener_map),
    "fillet-swatches": (FilletSwatchesInputs, render_fillet_swatches),
    "grid-overlay": (GridOverlayInputs, render_grid_overlay),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agents.cad.plan_render")
    parser.add_argument("screen", choices=sorted(_SCREENS.keys()))
    parser.add_argument("--project-dir", required=True, type=Path,
                        help="Path to the project directory (containing project.toml).")
    parser.add_argument("--inputs", required=True, type=Path,
                        help="Path to the screen-specific inputs JSON file.")
    parser.add_argument("--out", required=True, type=Path,
                        help="Destination HTML file.")
    args = parser.parse_args(argv)

    cls, render = _SCREENS[args.screen]

    try:
        pg = load_project(args.project_dir)
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    try:
        inputs = load_inputs(cls, args.inputs)
    except InputValidationError as e:
        print(f"error: invalid inputs: {e}", file=sys.stderr)
        return 3

    html = render(inputs, pg)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
