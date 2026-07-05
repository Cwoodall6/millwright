"""Preview rendering for the CAD runner: line-art, shaded views, sections.

All shaded rendering goes through libf3d (offscreen). Render failures are
never fatal to a run — every public function either soft-skips (returns
False) or, for line-art, lets the caller decide. The shaded renders are
the agent's primary visual-review artifact, so the defaults here are
chosen for defect visibility: light background, warm contrasting model
color, ambient occlusion, fit-to-frame camera on every view.

Per-part colors in assembly renders were investigated and rejected:
build123d's Mesher does not serialize ``shape.color`` into the 3MF
(verified by rendering a two-color assembly — all pixels came back the
single material color), so assemblies render in the same single color
as parts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import build123d as b3d

# Shaded model / background colors (0-1 RGB). Warm tan on near-white:
# silhouette, AO shading, and hole shadows all read clearly.
MODEL_COLOR = (0.72, 0.55, 0.30)
BG_COLOR = (0.97, 0.97, 0.97)

# Composite layout: three ortho tiles across the top, ISO across the
# full lower band (the ISO view is the one the visual review leans on).
_ORTHO_TILE_SIZE = (533, 400)
_ISO_TILE_SIZE = (1600, 800)
_GRID_SIZE = (1600, 1200)

_SECTION_TILE_SIZE = (800, 600)
_SECTION_GRID_SIZE = (1600, 600)

_RETAIL_SIZE = (1200, 900)

_LABEL_COLOR = (80, 80, 80)


def render_lineart(shape: Any, png_path: Path) -> None:
    """Dimensioned line-art sheet via matplotlib (no f3d dependency).

    2×2 grid: FRONT / RIGHT / TOP true-scale wireframe projections with
    overall-extent dimension lines (mm) and Ø callouts for holes whose
    axis faces the view, plus the hidden-line ISO. The ortho views are
    plotted directly in model coordinates, so dimension lines are exact.
    Annotation failures degrade to the bare wireframe — the sheet is a
    debugging aid, never a gate.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    bbox = shape.bounding_box()
    mins = (bbox.min.X, bbox.min.Y, bbox.min.Z)
    maxs = (bbox.max.X, bbox.max.Y, bbox.max.Z)
    sizes = (bbox.size.X, bbox.size.Y, bbox.size.Z)
    diag = max(*sizes) or 1.0

    # Sample every model edge once in 3D; each ortho view re-projects the
    # same polylines by picking the axis pair that spans its screen plane.
    edges3d: list[list[tuple[float, float, float]]] = []
    for edge in shape.edges():
        n = max(2, min(64, int(edge.length * 4)))
        pts = [edge.position_at(i / (n - 1)) for i in range(n)]
        edges3d.append([(p.X, p.Y, p.Z) for p in pts])

    holes: list[Any] = []
    try:
        from agents.cad.dimensioner import extract_features
        holes = list(extract_features(shape).holes)
    except Exception:  # noqa: BLE001 — callouts are optional
        holes = []

    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5), dpi=150)
    fig.subplots_adjust(wspace=0.05, hspace=0.08,
                        left=0.02, right=0.98, top=0.98, bottom=0.05)

    # (label, horizontal axis index, vertical axis index, screen-normal index)
    ortho_views = [
        ("FRONT", 0, 2, 1),   # X across, Z up, looking along Y
        ("RIGHT", 1, 2, 0),   # Y across, Z up, looking along X
        ("TOP",   0, 1, 2),   # X across, Y up, looking along Z
    ]
    for ax, (label, hi, vi, ni) in zip(
            (axes[0][0], axes[0][1], axes[1][0]), ortho_views):
        ax.set_aspect("equal")
        ax.axis("off")
        for pts in edges3d:
            ax.plot([p[hi] for p in pts], [p[vi] for p in pts],
                    color="black", linewidth=0.5)
        try:
            _annotate_ortho(ax, label, hi, vi, ni, mins, maxs, holes)
        except Exception:  # noqa: BLE001 — keep the bare wireframe
            pass
        span = max(maxs[hi] - mins[hi], maxs[vi] - mins[vi]) or 1.0
        pad = span * 0.30
        ax.set_xlim(mins[hi] - pad, maxs[hi] + pad)
        ax.set_ylim(mins[vi] - pad, maxs[vi] + pad)
        ax.text(0.02, 0.02, label, transform=ax.transAxes,
                fontsize=8, color="#505050")

    # ISO with hidden-line removal, plus overall W/D/H dimension lines
    # projected through the same viewport so they hug the geometry.
    ax_iso = axes[1][1]
    ax_iso.set_aspect("equal")
    ax_iso.axis("off")
    cam = diag * 4
    iso_origin = (cam, -cam, cam * 0.7)
    try:
        visible, hidden = shape.project_to_viewport(
            viewport_origin=iso_origin,
            viewport_up=(0, 0, 1),
            look_at=bbox.center(),
        )

        def _draw(edges, **kwargs):
            for edge in edges:
                n = max(2, int(edge.length * 4))
                pts = [edge.position_at(i / (n - 1)) for i in range(n)]
                ax_iso.plot([p.X for p in pts], [p.Y for p in pts], **kwargs)

        if hidden:
            _draw(hidden, color="#888888", linewidth=0.5, linestyle=(0, (4, 2)))
        if visible:
            _draw(visible, color="black", linewidth=1.0)
        try:
            _annotate_iso(ax_iso, mins, maxs, sizes, iso_origin, bbox.center())
        except Exception:  # noqa: BLE001 — dims are optional on the ISO too
            pass
    except Exception:  # noqa: BLE001
        pass
    ax_iso.text(0.02, 0.02, "ISO", transform=ax_iso.transAxes,
                fontsize=8, color="#505050")

    fig.text(0.5, 0.012,
             f"bbox {sizes[0]:.1f} × {sizes[1]:.1f} × {sizes[2]:.1f} mm"
             "   (X × Y × Z, dims in mm)",
             ha="center", fontsize=8, color="#505050")
    fig.savefig(str(png_path))
    plt.close(fig)


_DIM_COLOR = "#1a6fb5"


def _annotate_ortho(ax: Any, label: str, hi: int, vi: int, ni: int,
                    mins: tuple[float, float, float],
                    maxs: tuple[float, float, float],
                    holes: list[Any]) -> None:
    """Extent dimension lines + hole-Ø callouts for one ortho view."""
    h0, h1 = mins[hi], maxs[hi]
    v0, v1 = mins[vi], maxs[vi]
    span = max(h1 - h0, v1 - v0) or 1.0
    off = span * 0.12
    fs = 7

    def _dim(p0, p1, text, tpos, rotation=0):
        ax.annotate("", xy=p0, xytext=p1,
                    arrowprops={"arrowstyle": "<->", "color": _DIM_COLOR,
                                "linewidth": 0.7, "shrinkA": 0, "shrinkB": 0})
        ax.text(*tpos, text, fontsize=fs, color=_DIM_COLOR,
                ha="center", va="center", rotation=rotation,
                bbox={"boxstyle": "round,pad=0.15", "facecolor": "white",
                      "edgecolor": "none"})

    ext_kw = {"color": _DIM_COLOR, "linewidth": 0.5}
    # Horizontal extent, dimension line below the view.
    y_dim = v0 - off
    ax.plot([h0, h0], [v0, y_dim], **ext_kw)
    ax.plot([h1, h1], [v0, y_dim], **ext_kw)
    _dim((h0, y_dim), (h1, y_dim), f"{h1 - h0:.1f}",
         ((h0 + h1) / 2, y_dim - off * 0.45))
    # Vertical extent, dimension line left of the view.
    x_dim = h0 - off
    ax.plot([h0, x_dim], [v0, v0], **ext_kw)
    ax.plot([h0, x_dim], [v1, v1], **ext_kw)
    _dim((x_dim, v0), (x_dim, v1), f"{v1 - v0:.1f}",
         (x_dim - off * 0.45, (v0 + v1) / 2), rotation=90)

    # Ø callouts for holes facing this view (axis ∥ screen normal),
    # deduped by (Ø, projected center), capped to keep the sheet legible.
    seen: set[tuple[float, float, float]] = set()
    for hole in holes:
        if abs(hole.axis[ni]) < 0.95:
            continue
        hc, vc = hole.center[hi], hole.center[vi]
        key = (round(hole.diameter_mm, 2), round(hc, 1), round(vc, 1))
        if key in seen:
            continue
        seen.add(key)
        if len(seen) > 6:
            break
        r = hole.diameter_mm / 2
        ax.annotate(f"Ø{hole.diameter_mm:.1f}",
                    xy=(hc + r * 0.7071, vc + r * 0.7071),
                    xytext=(hc + r + span * 0.08, vc + r + span * 0.08),
                    fontsize=fs, color=_DIM_COLOR, ha="left", va="bottom",
                    arrowprops={"arrowstyle": "-", "color": _DIM_COLOR,
                                "linewidth": 0.5})


def _annotate_iso(ax: Any, mins: tuple[float, float, float],
                  maxs: tuple[float, float, float],
                  sizes: tuple[float, float, float],
                  viewport_origin: tuple[float, float, float],
                  look_at: Any) -> None:
    """Overall W/D/H dimension lines on the ISO, in projected screen space.

    Three axis edges spring from the near-bottom corner of the bounding
    box; each is projected through the ISO viewport (same origin as the
    wireframe) so its screen endpoints land exactly on the rendered
    geometry. Dimension lines are then offset outward from the projected
    box center to keep them clear of the model.
    """
    import math

    corner = (mins[0], mins[1], mins[2])
    axis_tips = [
        (maxs[0], mins[1], mins[2]),  # +X → width  (sizes[0])
        (mins[0], maxs[1], mins[2]),  # +Y → depth  (sizes[1])
        (mins[0], mins[1], maxs[2]),  # +Z → height (sizes[2])
    ]

    def _project(p0, p1):
        edge = b3d.Edge.make_line(p0, p1)
        vis, hid = edge.project_to_viewport(
            viewport_origin=viewport_origin, viewport_up=(0, 0, 1),
            look_at=look_at)
        seg = (list(vis) + list(hid))[0]
        a, b = seg.position_at(0), seg.position_at(1)
        return (a.X, a.Y), (b.X, b.Y)

    # Project each axis edge; the corner shared by all three fixes the
    # screen anchor, so we align each edge's endpoints to it.
    raw = [_project(corner, tip) for tip in axis_tips]
    (a0, a1) = raw[0]
    (b0, b1) = raw[1]
    da = math.dist(a0, b0) + math.dist(a1, b1)
    db = math.dist(a0, b1) + math.dist(a1, b0)
    anchor = a0 if da <= db else a1

    def _tip(ends):
        return ends[1] if ends[0] == anchor else ends[0]

    tips = [_tip(r) for r in raw]

    xs = [anchor[0]] + [t[0] for t in tips]
    ys = [anchor[1]] + [t[1] for t in tips]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    off = span * 0.10
    fs = 7

    for tip, length in zip(tips, sizes):
        dx, dy = tip[0] - anchor[0], tip[1] - anchor[1]
        seg_len = math.hypot(dx, dy) or 1.0
        # Unit perpendicular, flipped to point away from the box center.
        px, py = -dy / seg_len, dx / seg_len
        mx, my = (anchor[0] + tip[0]) / 2, (anchor[1] + tip[1]) / 2
        if (mx + px - cx) ** 2 + (my + py - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2:
            px, py = -px, -py
        p0 = (anchor[0] + px * off, anchor[1] + py * off)
        p1 = (tip[0] + px * off, tip[1] + py * off)
        ext_kw = {"color": _DIM_COLOR, "linewidth": 0.5}
        ax.plot([anchor[0], p0[0]], [anchor[1], p0[1]], **ext_kw)
        ax.plot([tip[0], p1[0]], [tip[1], p1[1]], **ext_kw)
        ax.annotate("", xy=p0, xytext=p1,
                    arrowprops={"arrowstyle": "<->", "color": _DIM_COLOR,
                                "linewidth": 0.7, "shrinkA": 0, "shrinkB": 0})
        ax.text(mx + px * off * 1.6, my + py * off * 1.6, f"{length:.1f}",
                fontsize=fs, color=_DIM_COLOR, ha="center", va="center",
                bbox={"boxstyle": "round,pad=0.15", "facecolor": "white",
                      "edgecolor": "none"})


def _new_engine(tile_size: tuple[int, int], bg: tuple[float, float, float],
                color: tuple[float, float, float]) -> Any:
    import f3d
    engine = f3d.Engine.create(offscreen=True)
    engine.window.size = tile_size
    engine.options.update({
        "render.background.color": list(bg),
        "model.color.rgb": list(color),
        "render.effect.ambient_occlusion": True,
        "render.effect.tone_mapping": True,
        "render.grid.enable": False,
    })
    return engine


def _load_shape_into_engine(engine: Any, shape: Any, tmp_path: Path) -> None:
    mesher = b3d.Mesher()
    mesher.add_shape(shape)
    mesher.write(str(tmp_path))
    engine.scene.add(str(tmp_path))


def _view_tile(engine: Any, tile_size: tuple[int, int], center, direction,
               up: tuple[float, float, float], label: str | None) -> "Any":
    """Render one fit-to-frame view to a PIL image; label only when provided."""
    import tempfile
    from PIL import Image, ImageDraw

    try:
        engine.window.size = tile_size
        cam = engine.window.camera
        cam.position = (center[0] + direction[0], center[1] + direction[1],
                        center[2] + direction[2])
        cam.focal_point = tuple(center)
        cam.view_up = up
        # Fit-to-frame regardless of model size; zoom < 1 leaves a margin.
        cam.reset_to_bounds()
        cam.zoom(0.9)

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            engine.window.render_to_image().save(str(tmp_path))
            tile = Image.open(tmp_path).convert("RGB").copy()
        finally:
            try:
                tmp_path.unlink()
            except OSError:
                pass
        if tile.size != tile_size:
            tile = tile.resize(tile_size)
    except Exception as exc:  # noqa: BLE001
        label_text = label or "unlabeled"
        print(f"  view {label_text} failed: {type(exc).__name__}: {exc}", flush=True)
        tile = Image.new("RGB", tile_size, (240, 240, 240))

    if label is not None:
        draw = ImageDraw.Draw(tile)
        draw.text((10, tile_size[1] - 24), label, fill=_LABEL_COLOR)
    return tile


def render_shaded_views(shape: Any, png_path: Path, *,
                        color: tuple[float, float, float] = MODEL_COLOR,
                        bg: tuple[float, float, float] = BG_COLOR) -> bool:
    """Render a shaded composite: FRONT/RIGHT/TOP strip + large ISO.

    Writes a 1600×1200 PNG. Soft fallback chain:
      - f3d missing                    → log, return False.
      - 3MF write or engine init fails → log, return False.
      - Single view render raises      → that tile is blank with a label;
                                         other views proceed, return True.
      - Composite/save fails           → log, return False.
    """
    try:
        import f3d  # noqa: F401
    except ImportError:
        print("shaded render skipped: f3d Python bindings not installed", flush=True)
        return False

    import tempfile
    from PIL import Image, ImageDraw

    try:
        bbox = shape.bounding_box()
        center = (bbox.center().X, bbox.center().Y, bbox.center().Z)

        with tempfile.NamedTemporaryFile(suffix=".3mf", delete=False) as tf:
            tf_path = Path(tf.name)
        try:
            engine = _new_engine(_ORTHO_TILE_SIZE, bg, color)
            _load_shape_into_engine(engine, shape, tf_path)

            ortho_views = [
                ("FRONT", (0, -1, 0), (0, 0, 1)),
                ("RIGHT", (1, 0, 0), (0, 0, 1)),
                ("TOP",   (0, 0, 1), (0, 1, 0)),
            ]
            tiles = [
                _view_tile(engine, _ORTHO_TILE_SIZE, center, d, up, label)
                for label, d, up in ortho_views
            ]
            iso = _view_tile(engine, _ISO_TILE_SIZE, center,
                             (1.4, -1.4, 1.0), (0, 0, 1), "ISO")

            composite = Image.new("RGB", _GRID_SIZE, (255, 255, 255))
            tw, th = _ORTHO_TILE_SIZE
            for i, tile in enumerate(tiles):
                composite.paste(tile, (i * tw, 0))
            composite.paste(iso, (0, th))
            draw = ImageDraw.Draw(composite)
            for i in (1, 2):
                draw.line([(i * tw, 0), (i * tw, th)], fill=(180, 180, 180), width=1)
            draw.line([(0, th), (_GRID_SIZE[0], th)], fill=(180, 180, 180), width=1)

            composite.save(str(png_path))
            return True
        finally:
            try:
                tf_path.unlink()
            except OSError:
                pass
    except Exception as exc:
        print(f"shaded render skipped: {type(exc).__name__}: {exc}", flush=True)
        return False


def render_retail_preview(shape: Any, png_path: Path, *,
                          color: tuple[float, float, float] = MODEL_COLOR,
                          bg: tuple[float, float, float] = BG_COLOR) -> bool:
    """Render a single label-free angled shaded product preview.

    Writes a 1200 x 900 PNG with one fit-to-frame ISO view, ambient
    occlusion, no grid, and no text. Soft-skips on failure so rendering
    remains a visual-review aid rather than a run blocker.
    """
    try:
        import f3d  # noqa: F401
    except ImportError:
        print("retail render skipped: f3d Python bindings not installed", flush=True)
        return False

    import tempfile

    try:
        bbox = shape.bounding_box()
        center = (bbox.center().X, bbox.center().Y, bbox.center().Z)

        with tempfile.NamedTemporaryFile(suffix=".3mf", delete=False) as tf:
            tf_path = Path(tf.name)
        try:
            engine = _new_engine(_RETAIL_SIZE, bg, color)
            _load_shape_into_engine(engine, shape, tf_path)
            tile = _view_tile(engine, _RETAIL_SIZE, center,
                              (1.4, -1.4, 1.0), (0, 0, 1), None)
            tile.save(str(png_path))
            return True
        finally:
            try:
                tf_path.unlink()
            except OSError:
                pass
    except Exception as exc:
        print(f"retail render skipped: {type(exc).__name__}: {exc}", flush=True)
        return False


_AXIS_INDEX = {"X": 0, "Y": 1, "Z": 2}


def render_section(shape: Any, png_path: Path, *,
                   axis: str = "Y", offset_frac: float = 0.5,
                   color: tuple[float, float, float] = MODEL_COLOR,
                   bg: tuple[float, float, float] = BG_COLOR) -> bool:
    """Render a section cut: ortho view into the cut plane + ISO of the cut body.

    The half of the model on the +axis side of the cut plane is removed,
    so the camera (placed on the +axis side) looks into the exposed
    cavity. ``offset_frac`` places the plane along the axis span
    (0 = min face, 0.5 = midplane). Writes a 1600×600 PNG.

    Soft-skips (returns False) on any failure — the section is a
    visual-review aid, never a gate.
    """
    axis = axis.upper()
    if axis not in _AXIS_INDEX:
        print(f"section render skipped: bad axis {axis!r}", flush=True)
        return False
    try:
        import f3d  # noqa: F401
    except ImportError:
        print("section render skipped: f3d Python bindings not installed", flush=True)
        return False

    import tempfile
    from PIL import Image, ImageDraw

    try:
        bbox = shape.bounding_box()
        idx = _AXIS_INDEX[axis]
        mins = (bbox.min.X, bbox.min.Y, bbox.min.Z)
        sizes = (bbox.size.X, bbox.size.Y, bbox.size.Z)
        offset_frac = min(max(float(offset_frac), 0.05), 0.95)
        plane_pos = mins[idx] + sizes[idx] * offset_frac

        # Cutter: box covering everything on the +axis side of the plane,
        # padded so boolean faces never sit exactly on model faces.
        pad = max(sizes) * 0.1 + 1.0
        cut_sizes = [s + 2 * pad for s in sizes]
        cut_sizes[idx] = (mins[idx] + sizes[idx] + pad) - plane_pos
        cut_center = [mins[i] + sizes[i] / 2 for i in range(3)]
        cut_center[idx] = plane_pos + cut_sizes[idx] / 2
        cutter = b3d.Pos(*cut_center) * b3d.Box(*cut_sizes)
        cut_shape = shape - cutter
        if float(cut_shape.volume) <= 0:
            print("section render skipped: cut removed entire model", flush=True)
            return False

        cbbox = cut_shape.bounding_box()
        center = (cbbox.center().X, cbbox.center().Y, cbbox.center().Z)
        normal = [0.0, 0.0, 0.0]
        normal[idx] = 1.0
        up = (0, 1, 0) if axis == "Z" else (0, 0, 1)
        iso_dir = [1.4, -1.4, 1.0]
        # Tip the ISO toward the open side so the cavity is visible.
        iso_dir[idx] = abs(iso_dir[idx]) * 1.4

        with tempfile.NamedTemporaryFile(suffix=".3mf", delete=False) as tf:
            tf_path = Path(tf.name)
        try:
            engine = _new_engine(_SECTION_TILE_SIZE, bg, color)
            _load_shape_into_engine(engine, cut_shape, tf_path)
            cut_tile = _view_tile(engine, _SECTION_TILE_SIZE, center,
                                  tuple(normal), up, f"SECTION {axis}")
            iso_tile = _view_tile(engine, _SECTION_TILE_SIZE, center,
                                  tuple(iso_dir), (0, 0, 1), "SECTION ISO")

            composite = Image.new("RGB", _SECTION_GRID_SIZE, (255, 255, 255))
            composite.paste(cut_tile, (0, 0))
            composite.paste(iso_tile, (_SECTION_TILE_SIZE[0], 0))
            draw = ImageDraw.Draw(composite)
            draw.line([(_SECTION_TILE_SIZE[0], 0),
                       (_SECTION_TILE_SIZE[0], _SECTION_GRID_SIZE[1])],
                      fill=(180, 180, 180), width=1)
            composite.save(str(png_path))
            return True
        finally:
            try:
                tf_path.unlink()
            except OSError:
                pass
    except Exception as exc:
        print(f"section render skipped: {type(exc).__name__}: {exc}", flush=True)
        return False
