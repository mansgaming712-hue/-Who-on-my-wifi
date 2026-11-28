"""Shareable "WiFi Report Card" as SVG.

Privacy by default: no IPs, no MACs, no hostnames, no labels. Just counts,
device types and a grade, so it's safe to post.
"""

from __future__ import annotations

from collections import Counter
from xml.sax.saxutils import escape

from .glyphs import svg_icon
from .i18n import T
from .models import ScanResult
from .render import status_of

REPO_URL = "github.com/mansgaming712-hue/-Who-on-my-wifi"

TEXT: dict[str, dict] = {
    "en": {
        "title": "WiFi Report Card",
        "devices": "devices",
        "unknown": "who's this?",
        "new": "new today",
        "hog": "Bandwidth hog",
        "verdict": {
            "A": "Clean. Nobody's stealing your WiFi.",
            "B": "Almost clean. One mystery device.",
            "C": "A few strangers. Time to check.",
            "D": "Suspicious. Change that password?",
            "F": "Free WiFi for the whole street?",
        },
    },
    "id": {
        "title": "Rapor WiFi",
        "devices": "perangkat",
        "unknown": "siapa nih?",
        "new": "baru hari ini",
        "hog": "Paling rakus kuota",
        "verdict": {
            "A": "Bersih. Nggak ada yang nyolong WiFi.",
            "B": "Hampir bersih. Ada 1 misterius.",
            "C": "Ada beberapa orang asing. Cek dulu.",
            "D": "Mencurigakan. Ganti password?",
            "F": "WiFi gratis buat satu RT nih?",
        },
    },
}

# Same instrument palette as the dashboard: phosphor green, amber, red. No gradients.
BG, SURFACE, LINE, TEXT_C, MUTED, FAINT = "#0a0c0b", "#0f1311", "#2b3530", "#e4e9e6", "#8b9690", "#5d6862"
GREEN, AMBER, RED = "#5fd99a", "#e9b44c", "#ff6a5c"
GRADE_COLORS = {"A": GREEN, "B": GREEN, "C": AMBER, "D": AMBER, "F": RED}
MONO = "ui-monospace, SF Mono, Menlo, Consolas, monospace"


def grade(unknown: int, new: int) -> str:
    score = unknown + 2 * new
    if score == 0:
        return "A"
    if score == 1:
        return "B"
    if score <= 3:
        return "C"
    if score <= 5:
        return "D"
    return "F"


def report_svg(result: ScanResult, t: T, story: bool = False) -> str:
    """Square-ish post (1080x1350) by default; ``story=True`` gives a 1080x1920 Instagram/TikTok/WhatsApp story."""
    tx = TEXT.get(t.lang, TEXT["en"])
    devs = result.devices
    unknown = sum(1 for d in devs if status_of(d, t)[0] == "unknown")
    new = sum(1 for d in devs if d.is_new)
    g = grade(unknown, new)
    types = Counter(d.device_type for d in devs if not d.is_gateway)
    hog = max((d for d in devs if d.rx_bps), key=lambda d: d.rx_bps or 0, default=None)

    W, H = (1080, 1920) if story else (1080, 1350)
    top = 260 if story else 0  # stories cover the top ~250 px with the app's own UI
    gap = 80 if story else 72
    gc = GRADE_COLORS[g]
    cx, cy = 870, 210 + top
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="{BG}"/>',
        f'<rect x="24" y="24" width="{W - 48}" height="{H - 48}" rx="28" fill="none" stroke="{LINE}" stroke-width="2"/>',
    ]
    # The grade sits on a small radar dial: range rings and bearing ticks, like the dashboard map.
    rings = (60, 105, 150) if not story else (60, 105, 150, 230, 310)
    for r in rings:
        parts.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GREEN}" stroke-opacity="{0.28 if r == 150 else 0.1}" stroke-width="2"/>'
        )
    for deg in range(0, 360, 10):
        long = deg % 30 == 0
        parts.append(
            f'<line x1="{cx}" y1="{cy - 150}" x2="{cx}" y2="{cy - 150 - (16 if long else 8)}" stroke="{GREEN}" '
            f'stroke-opacity="{0.45 if long else 0.2}" stroke-width="2" transform="rotate({deg} {cx} {cy})"/>'
        )
    parts += [
        f'<g font-family="Inter, Segoe UI, Roboto, Helvetica, Arial, sans-serif" fill="{TEXT_C}">',
        f'<text x="80" y="{140 + top}" font-size="34" fill="{MUTED}" font-weight="600">Who\'s On My WiFi</text>',
        f'<text x="80" y="{222 + top}" font-size="72" font-weight="700">{escape(tx["title"])}</text>',
        f'<text x="{cx}" y="{cy + 52}" font-size="150" font-weight="700" text-anchor="middle" fill="{gc}">{g}</text>',
        f'<text x="80" y="{322 + top}" font-size="36" fill="{gc}" font-weight="600">{escape(tx["verdict"][g])}</text>',
    ]
    stats = [(len(devs), tx["devices"], TEXT_C), (unknown, tx["unknown"], AMBER), (new, tx["new"], RED)]
    sy = 420 + top
    for i, (num, label, col) in enumerate(stats):
        x = 80 + i * 314
        parts.append(
            f'<rect x="{x}" y="{sy}" width="290" height="190" rx="16" fill="{SURFACE}" stroke="{LINE}" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{x + 30}" y="{sy + 108}" font-size="88" font-weight="600" fill="{col}" font-family="{MONO}">{num}</text>'
        )
        parts.append(f'<text x="{x + 30}" y="{sy + 158}" font-size="30" fill="{MUTED}">{escape(label)}</text>')
    y = 720 + top
    most = max(types.values(), default=1)
    for dtype, count in types.most_common(6 if story else 5):
        bar = max(12, round(380 * count / most))
        parts.append(svg_icon(dtype, 80, y - 38, 44, MUTED))
        parts.append(f'<text x="150" y="{y - 4}" font-size="34">{escape(t.type_label(dtype))}</text>')
        parts.append(
            f'<rect x="540" y="{y - 24}" width="380" height="14" rx="7" fill="{SURFACE}" stroke="{LINE}" stroke-width="2"/>'
        )
        parts.append(f'<rect x="540" y="{y - 24}" width="{bar}" height="14" rx="7" fill="{GREEN}"/>')
        parts.append(f'<text x="940" y="{y - 4}" font-size="32" fill="{TEXT_C}" font-family="{MONO}">{count}</text>')
        y += gap
    # The footer follows the list, so nothing overlaps; on a story it stays above the app's reply bar.
    fy = y + 16
    if hog is not None:
        parts.append(
            f'<text x="80" y="{fy}" font-size="32" fill="{MUTED}">{escape(tx["hog"])}: '
            f'<tspan fill="{TEXT_C}">{escape(t.type_label(hog.device_type))}</tspan> '
            f'<tspan fill="{AMBER}" font-family="{MONO}">{(hog.rx_bps or 0) / 1e6:.1f} Mbps</tspan></text>'
        )
        fy += 84
    parts.append(f'<text x="80" y="{fy}" font-size="30" fill="{GREEN}" font-weight="600">#WhosOnMyWiFi</text>')
    parts.append(f'<text x="80" y="{fy + 48}" font-size="26" fill="{FAINT}" font-family="{MONO}">{REPO_URL}</text>')
    parts.append("</g></svg>")
    return "\n".join(parts)
