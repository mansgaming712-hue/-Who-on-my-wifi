"""Shareable "WiFi Report Card" as SVG.

Privacy by default: no IPs, no MACs, no hostnames, no labels. Just counts,
device types and a grade, so it's safe to post.
"""

from __future__ import annotations

from collections import Counter
from xml.sax.saxutils import escape

from .classify import ICONS
from .i18n import T
from .models import ScanResult
from .render import status_of

REPO_URL = "github.com/mansgaming712-hue/whos-on-my-wifi"

TEXT = {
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

GRADE_COLORS = {"A": "#22c55e", "B": "#84cc16", "C": "#eab308", "D": "#f97316", "F": "#ef4444"}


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


def report_svg(result: ScanResult, t: T) -> str:
    tx = TEXT.get(t.lang, TEXT["en"])
    devs = result.devices
    unknown = sum(1 for d in devs if status_of(d, t)[0] == "unknown")
    new = sum(1 for d in devs if d.is_new)
    g = grade(unknown, new)
    types = Counter(d.device_type for d in devs if not d.is_gateway)
    hog = max((d for d in devs if d.rx_bps), key=lambda d: d.rx_bps or 0, default=None)

    W, H = 1080, 1350
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        "<defs><linearGradient id='bg' x1='0' y1='0' x2='1' y2='1'>"
        "<stop offset='0' stop-color='#0b1020'/><stop offset='1' stop-color='#1e1b4b'/></linearGradient></defs>",
        f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
        '<g font-family="Inter, Segoe UI, Roboto, Helvetica, Arial, sans-serif" fill="#e2e8f0">',
        '<text x="80" y="140" font-size="40" fill="#94a3b8" font-weight="600">Who\'s On My WiFi</text>',
        f'<text x="80" y="220" font-size="76" font-weight="800">{escape(tx["title"])}</text>',
        f'<circle cx="860" cy="200" r="120" fill="{GRADE_COLORS[g]}" opacity="0.18"/>',
        f'<circle cx="860" cy="200" r="120" fill="none" stroke="{GRADE_COLORS[g]}" stroke-width="10"/>',
        f'<text x="860" y="250" font-size="150" font-weight="900" text-anchor="middle" fill="{GRADE_COLORS[g]}">{g}</text>',
        f'<text x="80" y="330" font-size="38" fill="{GRADE_COLORS[g]}" font-weight="700">{escape(tx["verdict"][g])}</text>',
    ]
    stats = [(len(devs), tx["devices"], "#e2e8f0"), (unknown, tx["unknown"], "#facc15"), (new, tx["new"], "#f87171")]
    for i, (num, label, col) in enumerate(stats):
        x = 80 + i * 320
        parts.append(f'<rect x="{x}" y="400" width="290" height="200" rx="28" fill="#ffffff" fill-opacity="0.06"/>')
        parts.append(f'<text x="{x + 30}" y="510" font-size="96" font-weight="800" fill="{col}">{num}</text>')
        parts.append(f'<text x="{x + 30}" y="565" font-size="32" fill="#94a3b8">{escape(label)}</text>')
    y = 700
    for dtype, count in types.most_common(6):
        bar = min(400, 70 * count)
        parts.append(f'<text x="80" y="{y}" font-size="44">{ICONS.get(dtype, "?")}</text>')
        parts.append(f'<text x="150" y="{y - 4}" font-size="34">{escape(t.type_label(dtype))}</text>')
        parts.append(f'<rect x="540" y="{y - 36}" width="{bar}" height="40" rx="20" fill="#818cf8"/>')
        parts.append(f'<text x="{550 + bar}" y="{y - 4}" font-size="32" fill="#c7d2fe" dx="14">{count}</text>')
        y += 72
    if hog is not None:
        parts.append(
            f'<text x="80" y="{H - 210}" font-size="34" fill="#fbbf24">🏆 {escape(tx["hog"])}: '
            f"{escape(t.type_label(hog.device_type))} ({(hog.rx_bps or 0) / 1e6:.1f} Mbps)</text>"
        )
    parts.append(f'<text x="80" y="{H - 120}" font-size="32" fill="#a5b4fc" font-weight="700">#WhosOnMyWiFi</text>')
    parts.append(f'<text x="80" y="{H - 70}" font-size="28" fill="#64748b">{REPO_URL}</text>')
    parts.append("</g></svg>")
    return "\n".join(parts)
