from agents.cad.plan_render.svg import (
    circle,
    group,
    polyline,
    rect,
    svg,
    text,
)


def test_rect_basic():
    assert rect(0, 0, 10, 5) == '<rect x="0.000" y="0.000" width="10.000" height="5.000"/>'


def test_rect_with_stroke_and_fill():
    assert rect(0, 0, 10, 5, stroke="black", fill="none") == (
        '<rect x="0.000" y="0.000" width="10.000" height="5.000" stroke="black" fill="none"/>'
    )


def test_circle_basic():
    assert circle(1.5, 2.5, 0.75) == '<circle cx="1.500" cy="2.500" r="0.750"/>'


def test_polyline_basic():
    assert polyline([(0, 0), (10, 0), (10, 10)]) == (
        '<polyline points="0.000,0.000 10.000,0.000 10.000,10.000" fill="none"/>'
    )


def test_polyline_dashed():
    assert polyline([(0, 0), (10, 0)], stroke_dasharray="4,2") == (
        '<polyline points="0.000,0.000 10.000,0.000" fill="none" stroke-dasharray="4,2"/>'
    )


def test_text_basic():
    assert text(5, 5, "M2") == '<text x="5.000" y="5.000">M2</text>'


def test_text_escapes_xml():
    assert "&amp;" in text(0, 0, "Tom & Jerry")
    assert "&lt;" in text(0, 0, "<tag>")


def test_group_wraps_children():
    out = group(["<rect/>", "<circle/>"], transform="translate(5,5)")
    assert out.startswith('<g transform="translate(5,5)">')
    assert "<rect/>" in out
    assert "<circle/>" in out
    assert out.endswith("</g>")


def test_svg_root_renders_viewbox():
    out = svg(["<rect/>"], width=100, height=50, view_box=(0, 0, 100, 50))
    assert out.startswith('<svg xmlns="http://www.w3.org/2000/svg" ')
    assert 'viewBox="0.000 0.000 100.000 50.000"' in out
    assert 'width="100"' in out
    assert 'height="50"' in out
    assert "<rect/>" in out
    assert out.endswith("</svg>")


def test_deterministic_ordering():
    # Same inputs → identical output, every time.
    a = svg([rect(0, 0, 1, 1), circle(0, 0, 1)], width=10, height=10, view_box=(0, 0, 10, 10))
    b = svg([rect(0, 0, 1, 1), circle(0, 0, 1)], width=10, height=10, view_box=(0, 0, 10, 10))
    assert a == b
