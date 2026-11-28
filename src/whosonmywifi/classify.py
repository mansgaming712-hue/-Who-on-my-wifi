"""Guess what a device is from vendor + hostname + DHCP vendor class + open ports.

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

W_HOSTNAME, W_DHCP, W_PORT, W_VENDOR = 3, 3, 2, 1


def _load(raw: str) -> list[dict]:
    data = json.loads(raw)
    rules = []
    for r in data.get("rules", []):
        if r.get("type") not in DEVICE_TYPES:
            continue
        r = dict(r)
        r["_hostname_re"] = [re.compile(p, re.I) for p in r.get("hostname", [])]
        r["_dhcp_re"] = [re.compile(p, re.I) for p in r.get("dhcp_class", [])]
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


def _score(device: Device, rules: list[dict] | None = None) -> dict[str, tuple[int, list[str], set[str]]]:
    rules = load_rules() if rules is None else rules
    vendor = (device.vendor or "").lower()
    # The device's own UPnP model string counts like a name: "Samsung QE55" says TV as well as a hostname does.
    host = " ".join(p for p in (device.hostname, device.model) if p).lower()
    ports = set(device.open_ports)
    totals: dict[str, tuple[int, list[str], set[str]]] = {}
    for r in rules:
        w = int(r.get("weight", 1))
        pts, why, kinds = 0, [], set()
        if host:
            for rx in r["_hostname_re"]:
                if rx.search(host):
                    pts += W_HOSTNAME * w
                    why.append(f"hostname~{rx.pattern}")
                    kinds.add("name")
                    break
        if device.vendor_class:
            # DHCP option 60 is written by the device's own operating system, so it says what software it runs.
            for rx in r["_dhcp_re"]:
                if rx.search(device.vendor_class):
                    pts += W_DHCP * w
                    why.append(f"dhcp class~{rx.pattern}")
                    kinds.add("dhcp")
                    break
        hit_ports = ports.intersection(r.get("ports", []))
        if hit_ports:
            pts += W_PORT * w
            why.append("port " + ",".join(str(p) for p in sorted(hit_ports)))
            kinds.add("port")
        if vendor:
            for v in r.get("vendor", []):
                if v.lower() in vendor:
                    pts += W_VENDOR * w
                    why.append(f"vendor {v}")
                    kinds.add("vendor")
                    break
        if pts:
            cur = totals.get(r["type"], (0, [], set()))
            totals[r["type"]] = (cur[0] + pts, cur[1] + [f"{r.get('id', '?')}: {', '.join(why)}"], cur[2] | kinds)
    return totals


def score(device: Device, rules: list[dict] | None = None) -> dict[str, tuple[int, list[str]]]:
    """Return {type: (points, [reasons])}."""
    return {k: (v[0], v[1]) for k, v in _score(device, rules).items()}


def confidence(kinds: set[str], best: int, runner_up: int) -> str:
    """How sure a rule-based guess is. Several independent signals that agree: high. One name or port signal: medium.
    Vendor alone (Xiaomi makes phones, lamps and TVs), or a near tie with another type: low."""
    if best - runner_up <= 1:
        return "low"
    if len(kinds) >= 2:
        return "high"
    if kinds & {"name", "port", "dhcp"}:
        return "medium"
    return "low"


def guess(device: Device, rules: list[dict] | None = None) -> tuple[str, str, str]:
    """Return (device_type, human-readable reason, confidence)."""
    if device.is_gateway:
        return "router", "default gateway", "high"
    totals = _score(device, rules)
    if totals:
        ranked = sorted(totals.items(), key=lambda kv: kv[1][0], reverse=True)
        best_type, (best, reasons, kinds) = ranked[0]
        runner_up = ranked[1][1][0] if len(ranked) > 1 else 0
        return best_type, "; ".join(reasons), confidence(kinds, best, runner_up)
    if device.randomized_mac:
        # iOS, Android and Windows use random "private" MACs; on home WiFi that's usually a phone, but only usually.
        return "phone", "private (randomized) MAC", "low"
    return "unknown", "", ""


def classify(device: Device, rules: list[dict] | None = None) -> tuple[str, str]:
    """Return (device_type, human-readable reason). See guess() for the confidence too."""
    dtype, reason, _conf = guess(device, rules)
    return dtype, reason
