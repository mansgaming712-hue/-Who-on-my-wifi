"""Line icons for device types (24x24 viewBox, stroked), used on the Report Card.

The dashboard draws the same shapes; its copy lives in ``static/index.html`` so that page stays one file.
"""

from __future__ import annotations


def _rr(x: float, y: float, w: float, h: float, r: float) -> str:
    return (
        f"M{x + r} {y}h{w - 2 * r}a{r} {r} 0 0 1 {r} {r}v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}"
        f"h-{w - 2 * r}a{r} {r} 0 0 1 -{r} -{r}v-{h - 2 * r}a{r} {r} 0 0 1 {r} -{r}z"
    )


def _ci(x: float, y: float, r: float) -> str:
    return f"M{x - r} {y}a{r} {r} 0 1 0 {2 * r} 0a{r} {r} 0 1 0 -{2 * r} 0z"


GLYPHS = {
    "router": _rr(3, 13, 18, 7, 2) + "M7 16.5h.01M10 16.5h.01M8 13 6 5M16 13l2-8",
    "ap": _ci(12, 18, 1) + "M8.5 14.5a5 5 0 0 1 7 0M5.5 11.5a9 9 0 0 1 13 0M2.5 8.5a13 13 0 0 1 19 0",
    "phone": _rr(7, 2.5, 10, 19, 2) + "M11 18.5h2",
    "tablet": _rr(4.5, 3, 15, 18, 2) + "M11 18h2",
    "computer": _rr(4, 5, 16, 11, 1.5) + "M2 19.5h20",
    "tv": _rr(2.5, 4.5, 19, 12.5, 1.5) + "M8 21h8M12 17v4",
    "media": _rr(3.5, 7, 17, 10, 2) + "M10.5 9.8v4.4l3.8-2.2z",
    "speaker": _rr(6.5, 2.5, 11, 19, 2.5) + _ci(12, 14.5, 3) + _ci(12, 7, 1),
    "iot": _ci(12, 9.5, 5.5) + "M9.5 18h5M10.3 21h3.4M10 14.5v3.5M14 14.5v3.5",
    "camera": _rr(2.5, 7.5, 14, 10, 2) + "M16.5 11 21.5 8.5v8l-5-2.5" + _ci(9.5, 12.5, 2.3),
    "printer": "M6.5 9V3h11v6" + _rr(2.5, 9, 19, 8, 1.5) + "M6.5 14h11v7h-11z",
    "console": _rr(2.5, 7.5, 19, 10, 5) + "M6.5 12.5h4M8.5 10.5v4M15.5 11.5h.01M17.5 13.5h.01",
    "nas": _rr(4.5, 3, 15, 8, 1.5) + _rr(4.5, 13, 15, 8, 1.5) + "M8 7h.01M8 17h.01M12 7h4M12 17h4",
    "unknown": _ci(12, 12, 9) + "M9.6 9.4a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.7M12 17h.01",
}


def svg_icon(dtype: str, x: float, y: float, size: float, color: str) -> str:
    """An icon as an SVG <path> placed with its top-left corner at (x, y)."""
    s = size / 24
    return (
        f'<path d="{GLYPHS.get(dtype, GLYPHS["unknown"])}" transform="translate({x} {y}) scale({s:.3f})" fill="none" '
        f'stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>'
    )
