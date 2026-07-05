"""Deterministic SVG primitive builders. All coordinates printed to 3 decimal places."""
from __future__ import annotations

from html import escape as _xml_escape
from typing import Iterable


def _fmt(n: float) -> str:
    return f"{float(n):.3f}"


def _attrs(items: Iterable[tuple[str, str | None]]) -> str:
    parts = []
    for k, v in items:
        if v is None:
            continue
        parts.append(f'{k}="{v}"')
    return (" " + " ".join(parts)) if parts else ""


def rect(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    stroke: str | None = None,
    fill: str | None = None,
    stroke_dasharray: str | None = None,
) -> str:
    return (
        f'<rect x="{_fmt(x)}" y="{_fmt(y)}" '
        f'width="{_fmt(w)}" height="{_fmt(h)}"'
        f"{_attrs([('stroke', stroke), ('fill', fill), ('stroke-dasharray', stroke_dasharray)])}"
        "/>"
    )


def circle(
    cx: float,
    cy: float,
    r: float,
    *,
    stroke: str | None = None,
    fill: str | None = None,
) -> str:
    return (
        f'<circle cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="{_fmt(r)}"'
        f"{_attrs([('stroke', stroke), ('fill', fill)])}"
        "/>"
    )


def polyline(
    points: list[tuple[float, float]],
    *,
    stroke: str | None = None,
    stroke_dasharray: str | None = None,
) -> str:
    points_str = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in points)
    return (
        f'<polyline points="{points_str}" fill="none"'
        f"{_attrs([('stroke', stroke), ('stroke-dasharray', stroke_dasharray)])}"
        "/>"
    )


def text(x: float, y: float, content: str, *, font_size: float | None = None) -> str:
    fs = f'{_fmt(font_size)}' if font_size is not None else None
    return (
        f'<text x="{_fmt(x)}" y="{_fmt(y)}"'
        f"{_attrs([('font-size', fs)])}>"
        f"{_xml_escape(content)}</text>"
    )


def group(children: list[str], *, transform: str | None = None) -> str:
    open_tag = f'<g{_attrs([("transform", transform)])}>'
    return open_tag + "".join(children) + "</g>"


def svg(
    children: list[str],
    *,
    width: int,
    height: int,
    view_box: tuple[float, float, float, float],
) -> str:
    vb = " ".join(_fmt(v) for v in view_box)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="{vb}" width="{width}" height="{height}">'
        + "".join(children)
        + "</svg>"
    )
