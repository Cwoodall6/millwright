"""Per-screen HTML fragment builders. Each function: (inputs, ProjectGeometry) -> str."""
from __future__ import annotations

from .geom import ProjectGeometry, project_top
from .inputs import (
    Approach,
    ApproachCardsInputs,
    DecompositionInputs,
    Fastener,
    FastenerMapInputs,
    FilletFamily,
    FilletSwatchesInputs,
    GridOverlayInputs,
    Part,
    SnapFeature,
)
from .svg import circle, polyline, rect, svg, text

# Fixed render scale so SVGs across cards are visually comparable.
# 1 mm = 2 px in the SVG viewBox → 80×60 mm bbox → 160×120 px image.
PX_PER_MM = 2
CARD_SVG_W_PX = 320
CARD_SVG_H_PX = 240

_PAD_MM = 5.0


def _bbox_view_box(pg: ProjectGeometry) -> tuple[float, float, float, float]:
    """Return viewBox (min_x, min_y, width, height) with _PAD_MM padding around project_top."""
    top = project_top(pg)
    half_w = top.width_mm / 2
    half_h = top.height_mm / 2
    return (
        -half_w - _PAD_MM,
        -half_h - _PAD_MM,
        top.width_mm + 2 * _PAD_MM,
        top.height_mm + 2 * _PAD_MM,
    )


def _bbox_children(pg: ProjectGeometry, half_w: float, half_h: float) -> list[str]:
    """Return SVG child element strings for bbox rect + mounting holes + connectors (no wrapper)."""
    children: list[str] = []
    # Bbox outline.
    children.append(rect(-half_w, -half_h, half_w * 2, half_h * 2, stroke="#222", fill="#f8f8f8"))
    # Manifest mounting holes, sorted by id.
    for h in sorted(pg.mounting_holes, key=lambda x: x.id):
        children.append(circle(h.xy_mm[0], h.xy_mm[1], h.diameter_mm / 2.0, stroke="#555", fill="#fff"))
    # Manifest connectors, sorted by id.
    for c in sorted(pg.connectors, key=lambda x: x.id):
        cw, ch = c.footprint_size_mm
        children.append(rect(c.xy_mm[0] - cw / 2, c.xy_mm[1] - ch / 2, cw, ch, stroke="#a00", fill="#fdd"))
    return children


def _bbox_outline_svg(
    pg: ProjectGeometry,
    *,
    width: int = CARD_SVG_W_PX,
    height: int = CARD_SVG_H_PX,
) -> str:
    """Full <svg> containing the bbox outline, mounting holes, and connectors.

    Later tasks (Task 8 fastener-map, Task 10 grid-overlay) call this directly
    with custom width/height; card rendering uses the defaults.
    """
    top = project_top(pg)
    half_w = top.width_mm / 2
    half_h = top.height_mm / 2
    vb = _bbox_view_box(pg)
    children = _bbox_children(pg, half_w, half_h)
    return svg(children, width=width, height=height, view_box=vb)


def _card_svg(approach: Approach, pg: ProjectGeometry) -> str:
    """Single composite SVG per card: bbox + manifest markers + split-line overlay."""
    top = project_top(pg)
    half_w = top.width_mm / 2
    half_h = top.height_mm / 2
    vb = _bbox_view_box(pg)

    children = _bbox_children(pg, half_w, half_h)
    # Split-line overlay appended after bbox children.
    for s in approach.split_lines:
        if s.axis == "x":
            x = s.at_mm
            children.append(polyline([(x, -half_h), (x, half_h)], stroke="#d33", stroke_dasharray="4,2"))
        elif s.axis == "y":
            y = s.at_mm
            children.append(polyline([(-half_w, y), (half_w, y)], stroke="#d33", stroke_dasharray="4,2"))
        elif s.axis == "z":
            # Z splits aren't visible in top projection — annotate with a corner label.
            children.append(text(-half_w, -half_h - 1, f"split z @ {s.at_mm:.1f}mm", font_size=3))

    return svg(children, width=CARD_SVG_W_PX, height=CARD_SVG_H_PX, view_box=vb)


def _card(approach: Approach, pg: ProjectGeometry) -> str:
    card_svg = _card_svg(approach, pg)
    trade_off_lis = "".join(f"<li>{t}</li>" for t in approach.trade_offs)
    return (
        f'<div class="card" data-choice="{approach.id}" onclick="toggleSelect(this)">'
        f'<div class="card-image">{card_svg}</div>'
        f'<div class="card-body">'
        f'<h3>{approach.name}</h3>'
        f'<ul>{trade_off_lis}</ul>'
        f'</div>'
        f'</div>'
    )


def render_approach_cards(inputs: ApproachCardsInputs, pg: ProjectGeometry) -> str:
    cards = "".join(_card(a, pg) for a in inputs.approaches)
    return (
        '<h2>Architectural approach</h2>'
        '<p class="subtitle">Click a card to pick the decomposition. '
        "Each diagram shows a top projection with the approach's split lines overlaid.</p>"
        f'<div class="cards">{cards}</div>'
    )


def _part_panel(part: Part, pg: ProjectGeometry) -> str:
    body_svg = _bbox_outline_svg(pg)
    show_faces = ", ".join(part.show_faces)
    fasteners = ", ".join(part.fasteners) if part.fasteners else "(none)"
    return (
        '<div class="mockup">'
        f'<div class="mockup-header">{part.id}</div>'
        f'<div class="mockup-body">{body_svg}'
        f'<p><span class="label">show faces</span> {show_faces}</p>'
        f'<p><span class="label">fasteners</span> {fasteners}</p>'
        f'</div>'
        '</div>'
    )


def render_decomposition(inputs: DecompositionInputs, pg: ProjectGeometry) -> str:
    panels = "".join(_part_panel(p, pg) for p in inputs.parts)
    steps = "".join(f"<li>{s}</li>" for s in inputs.assembly_order)
    return (
        '<h2>Decomposition review</h2>'
        f'<p class="subtitle">Chosen approach: <strong>{inputs.chosen_approach_id}</strong>. '
        'Confirm in the terminal once the parts and assembly order look right.</p>'
        f'<div class="split">{panels}</div>'
        '<h3>Assembly order</h3>'
        f'<ol>{steps}</ol>'
    )


def _fastener_dot(f: Fastener, *, show_face: str) -> str:
    # Visible if the fastener's head_face equals the show_face_overlay.
    visible = f.head_face == show_face
    cls = "fastener-visible" if visible else "fastener-hidden"
    colour = "#d33" if visible else "#3a3"
    return (
        f'<g class="{cls}">'
        + circle(f.xy_mm[0], f.xy_mm[1], 1.5, stroke=colour, fill=colour)
        + text(f.xy_mm[0] + 2.0, f.xy_mm[1], f"{f.id} ({f.reach})", font_size=2.5)
        + "</g>"
    )


def render_fastener_map(inputs: FastenerMapInputs, pg: ProjectGeometry) -> str:
    top = project_top(pg)
    half_w = top.width_mm / 2
    half_h = top.height_mm / 2
    pad_mm = 5.0
    vb = (-half_w - pad_mm, -half_h - pad_mm, top.width_mm + 2 * pad_mm, top.height_mm + 2 * pad_mm)
    children: list[str] = []
    children.append(rect(-half_w, -half_h, top.width_mm, top.height_mm, stroke="#222", fill="#f8f8f8"))
    for h in sorted(pg.mounting_holes, key=lambda x: x.id):
        children.append(circle(h.xy_mm[0], h.xy_mm[1], h.diameter_mm / 2.0, stroke="#555", fill="#fff"))
    for f in sorted(inputs.fasteners, key=lambda x: x.id):
        children.append(_fastener_dot(f, show_face=inputs.show_face_overlay))
    svg_str = svg(children, width=480, height=360, view_box=vb)
    return (
        f'<h2>Fastener map (show face <code>{inputs.show_face_overlay}</code>)</h2>'
        '<p class="subtitle">Red = fastener visible on the show face. Green = hidden. '
        'Reach annotation is the post-assembly accessibility class.</p>'
        f'<div class="mockup"><div class="mockup-body">{svg_str}</div></div>'
    )


def _fillet_cross_section_svg(radius_mm: float, edge_len_mm: float) -> str:
    """2D inside-corner cross-section: an L-shape with the inside corner filleted."""
    import math

    pad = 1.0
    vb = (-pad, -pad, edge_len_mm + 2 * pad, edge_len_mm + 2 * pad)
    # Build a polyline that traces the outer L and arcs across the inside corner.
    # Simplified rendering: outer L as straight segments, inside corner as a quarter-circle.
    # We approximate the quarter-circle with a polyline of 8 segments for determinism.

    arc_pts: list[tuple[float, float]] = []
    segments = 8
    cx = radius_mm
    cy = radius_mm
    for i in range(segments + 1):
        theta = math.pi + (math.pi / 2.0) * (i / segments)  # 180 deg -> 270 deg
        arc_pts.append((cx + radius_mm * math.cos(theta), cy + radius_mm * math.sin(theta)))

    # Trace the L: start at top-left, down to inside corner top, around fillet, right to outside, up.
    pts: list[tuple[float, float]] = []
    pts.append((0.0, edge_len_mm))
    pts.append((0.0, radius_mm))
    pts.extend(arc_pts)
    pts.append((edge_len_mm, radius_mm))
    pts.append((edge_len_mm, 0.0))
    pts.append((edge_len_mm, edge_len_mm))
    pts.append((0.0, edge_len_mm))

    body = polyline(pts, stroke="#222")
    label = text(edge_len_mm / 2.0, -pad / 2.0, f"r={radius_mm:g}", font_size=3)
    return svg([body, label], width=120, height=120, view_box=vb)


def _fillet_card(family: FilletFamily, edge_len_mm: float) -> str:
    swatches = "".join(_fillet_cross_section_svg(r, edge_len_mm) for r in family.radii_mm)
    radii_str = ", ".join(f"{r:g}" for r in family.radii_mm)
    return (
        f'<div class="card" data-choice="{family.id}" onclick="toggleSelect(this)">'
        f'<div class="card-image">{swatches}</div>'
        f'<div class="card-body">'
        f'<h3>{family.id}</h3>'
        f'<p>radii: {radii_str} mm</p>'
        f'</div>'
        f'</div>'
    )


def render_fillet_swatches(inputs: FilletSwatchesInputs, pg: ProjectGeometry) -> str:
    del pg  # signature-uniform; geometry not consumed by this screen
    cards = "".join(_fillet_card(f, inputs.preview_edge_length_mm) for f in inputs.families)
    return (
        '<h2>Fillet / chamfer family</h2>'
        "<p class=\"subtitle\">Click the family that matches the project's cosmetic register. "
        'Every cosmetic exterior edge will be filleted with a value from the chosen family.</p>'
        f'<div class="cards">{cards}</div>'
    )


def _snap_to_grid(value: float, pitch: float) -> float:
    return round(value / pitch) * pitch


def _grid_panel(pitch_mm: float, snap_features: list[SnapFeature], pg: ProjectGeometry) -> str:
    top = project_top(pg)
    half_w = top.width_mm / 2
    half_h = top.height_mm / 2
    pad_mm = 5.0
    vb = (-half_w - pad_mm, -half_h - pad_mm, top.width_mm + 2 * pad_mm, top.height_mm + 2 * pad_mm)
    children: list[str] = []
    children.append(rect(-half_w, -half_h, top.width_mm, top.height_mm, stroke="#222", fill="#fafafa"))
    # Grid lines
    x = -half_w
    while x <= half_w + 1e-9:
        children.append(polyline([(x, -half_h), (x, half_h)], stroke="#ddd"))
        x += pitch_mm
    y = -half_h
    while y <= half_h + 1e-9:
        children.append(polyline([(-half_w, y), (half_w, y)], stroke="#ddd"))
        y += pitch_mm
    # Functional holes from manifest (override grid)
    for h in sorted(pg.mounting_holes, key=lambda x: x.id):
        children.append(circle(h.xy_mm[0], h.xy_mm[1], h.diameter_mm / 2.0, stroke="#555", fill="#fff"))
    # Snap-target markers — green = on-grid; red = off-grid
    for s in sorted(snap_features, key=lambda x: x.id):
        sx = _snap_to_grid(s.xy_mm[0], pitch_mm)
        sy = _snap_to_grid(s.xy_mm[1], pitch_mm)
        delta = ((sx - s.xy_mm[0]) ** 2 + (sy - s.xy_mm[1]) ** 2) ** 0.5
        colour = "#3a3" if delta < 1e-6 else "#d33"
        children.append(circle(sx, sy, 1.0, stroke=colour, fill=colour))
        children.append(text(sx + 1.5, sy, s.id, font_size=2.5))
    svg_str = svg(children, width=240, height=180, view_box=vb)
    return (
        f'<div class="card" data-choice="{pitch_mm:g}" onclick="toggleSelect(this)">'
        f'<div class="card-image">{svg_str}</div>'
        f'<div class="card-body"><h3>{pitch_mm:g} mm pitch</h3></div>'
        f'</div>'
    )


def render_grid_overlay(inputs: GridOverlayInputs, pg: ProjectGeometry) -> str:
    panels = "".join(_grid_panel(p, inputs.snap_features, pg) for p in inputs.grid_pitches_mm)
    return (
        '<h2>Alignment grid pitch</h2>'
        '<p class="subtitle">Green markers land on the grid; red markers are off-grid at this pitch. '
        'Functional holes (from manifest) override the grid.</p>'
        f'<div class="cards">{panels}</div>'
    )
