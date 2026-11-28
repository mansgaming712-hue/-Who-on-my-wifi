"""Guess what a device is from vendor + hostname + open ports.

Rules live in ``data/fingerprints.json`` (community-editable). You can add
your own on top in ``<config dir>/fingerprints.json`` with the same format.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources

from .models import Device
from .store import config_dir

DEVICE_TYPES = [
    "router",
    "ap",
    "phone",
    "tablet",
    "computer",
    "tv",
    "media",
    "speaker",
    "iot",
    "camera",
    "printer",
    "console",
    "nas",
    "unknown",
]

ICONS = {
    "router": "📡",
    "ap": "📶",
    "phone": "📱",
    "tablet": "📲",
    "computer": "💻",
    "tv": "📺",
    "media": "🎬",
    "speaker": "🔊",
    "iot": "💡",
    "camera": "📷",
    "printer": "🖨️",
    "console": "🎮",
    "nas": "🗄️",
    "unknown": "❓",
}

W_HOSTNAME, W_PORT, W_VENDOR = 3, 2, 1


def _load(raw: str) -> list[dict]:
    data = json.loads(raw)
    rules = []
    for r in data.get("rules", []):
        if r.get("type") not in DEVICE_TYPES:
            continue
        r = dict(r)
        r["_hostname_re"] = [re.compile(p, re.I) for p in r.get("hostname", [])]
        rules.append(r)
    return rules


@lru_cache(maxsize=1)
def load_rules() -> list[dict]:
    text = (resources.files("whosonmywifi") / "data" / "fingerprints.json").read_text(encoding="utf-8")
    rules = _load(text)
    user = config_dir() / "fingerprints.json"
    if user.exists():
        try:
            rules = _load(user.read_text(encoding="utf-8")) + rules
        except (OSError, ValueError):
            pass
    return rules


def score(device: Device, rules: list[dict] | None = None) -> dict[str, tuple[int, list[str]]]:
    """Return {type: (points, [reasons])}."""
    rules = load_rules() if rules is None else rules
    vendor = (device.vendor or "").lower()
    host = (device.hostname or "").lower()
    ports = set(device.open_ports)
    totals: dict[str, tuple[int, list[str]]] = {}
    for r in rules:
        w = int(r.get("weight", 1))
        pts, why = 0, []
        if host:
            for rx in r["_hostname_re"]:
                if rx.search(host):
                    pts += W_HOSTNAME * w
                    why.append(f"hostname~{rx.pattern}")
                    break
        hit_ports = ports.intersection(r.get("ports", []))
        if hit_ports:
            pts += W_PORT * w
            why.append("port " + ",".join(str(p) for p in sorted(hit_ports)))
        if vendor:
            for v in r.get("vendor", []):
                if v.lower() in vendor:
                    pts += W_VENDOR * w
                    why.append(f"vendor {v}")
                    break
        if pts:
            cur = totals.get(r["type"], (0, []))
            totals[r["type"]] = (cur[0] + pts, cur[1] + [f"{r.get('id', '?')}: {', '.join(why)}"])
    return totals


def classify(device: Device, rules: list[dict] | None = None) -> tuple[str, str]:
    """Return (device_type, human-readable reason)."""
    if device.is_gateway:
        return "router", "default gateway"
    totals = score(device, rules)
    if totals:
        best = max(totals.items(), key=lambda kv: kv[1][0])
        return best[0], "; ".join(best[1][1])
    if device.randomized_mac:
        # iOS, Android and Windows use random "private" MACs; on home WiFi that's nearly always a phone.
        return "phone", "private (randomized) MAC"
    return "unknown", ""
