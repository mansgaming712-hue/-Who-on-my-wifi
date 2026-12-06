"""Fake devices for demos, screenshots, the promo video and tests.

Every MAC here uses a locally administered or documentation-style prefix
except where a real vendor prefix is needed to show vendor detection.
No real network data.
"""

from __future__ import annotations

import random
import time

from .classify import guess
from .models import Device, ScanResult
from .oui import is_randomized, lookup_vendor

_DEMO = [
    # ip, mac, hostname, ports, label, rx_mbps, tx_mbps
    ("192.168.88.1", "48:8f:5a:11:22:01", "MikroTik-hAP", [53, 80, 8291, 8728], "", 0.0, 0.0),
    ("192.168.88.10", "f0:2f:74:aa:bb:10", "DESKTOP-ARSYA", [445], ("Arsya's laptop", "Laptop Arsya"), 2.1, 0.4),
    ("192.168.88.11", "8c:85:90:33:44:11", "Ayu-MacBook-Air", [22, 7000], "", 4.8, 0.9),
    ("192.168.88.21", "9c:2e:a1:5a:6b:21", "Redmi-Note-13", [], ("Mom's phone", "HP Mama"), 1.2, 0.2),
    ("192.168.88.22", "3a:91:c4:7d:e2:22", "iPhone", [62078], "", 6.4, 1.1),
    ("192.168.88.23", "34:be:00:12:34:23", "galaxy-a55", [], ("Little bro's phone", "HP Adik"), 0.8, 0.1),
    ("192.168.88.30", "c8:08:e9:10:20:30", "LG-webOS-TV", [3000, 8080], ("Living room TV", "TV Ruang Tamu"), 18.5, 0.6),
    ("192.168.88.31", "f4:f5:d8:66:77:31", "Chromecast", [8008, 8009], "", 0.0, 0.0),
    ("192.168.88.40", "24:62:ab:ee:40:40", "ESP-Lampu-Teras", [80, 1883], ("Porch light", "Lampu Teras"), 0.0, 0.0),
    ("192.168.88.41", "bc:ad:28:88:99:41", "IPC-Halaman", [554, 80], ("Front camera", "CCTV Depan"), 0.9, 2.7),
    ("192.168.88.50", "64:eb:8c:50:50:50", "EPSON-L3250", [631, 9100], "", 0.0, 0.0),
    ("192.168.88.66", "de:ad:be:ef:66:66", "", [], "", 27.3, 3.9),
    ("192.168.88.77", "0c:fe:45:77:77:77", "PS5-Kamar", [], "", 12.2, 0.8),
]

# DHCP option 60, as a MikroTik lease would show it. Apple devices and most IoT gear send none.
_DEMO_VENDOR_CLASS = {"192.168.88.10": "MSFT 5.0", "192.168.88.21": "android-dhcp-14", "192.168.88.23": "android-dhcp-15"}


# Ping times in ms as a scan would measure them. None: this device doesn't answer ping (iPhones and many IoT parts).
_DEMO_RTT = {
    "192.168.88.1": 1.4, "192.168.88.11": 4.2, "192.168.88.21": 38.0, "192.168.88.22": None, "192.168.88.23": 61.0,
    "192.168.88.30": 3.1, "192.168.88.31": 5.6, "192.168.88.40": 24.0, "192.168.88.41": 7.9, "192.168.88.50": 2.7,
    "192.168.88.66": 18.0, "192.168.88.77": 6.3,
}  # fmt: skip

# Kos preset: which room each device belongs to. Room 6 has nothing online, to show an empty room.
_DEMO_ROOMS = {
    "192.168.88.10": 1, "192.168.88.11": 2, "192.168.88.22": 2, "192.168.88.21": 3,
    "192.168.88.23": 4, "192.168.88.77": 4, "192.168.88.66": 5,
}  # fmt: skip
DEMO_EMPTY_ROOMS = (6,)


def room_name(n: int, lang: str) -> str:
    return f"Kamar {n}" if lang == "id" else f"Room {n}"


def _pick(label, lang: str) -> str:
    if isinstance(label, tuple):
        return label[1] if lang == "id" else label[0]
    return label


def _demo_evidence(d: Device, at: float) -> None:
    """What a real scan would record, marked "demo" so the UI can say these sources are examples."""
    d.add_evidence("ip", d.ip, "arp", "demo", at)
    d.add_evidence("mac", d.mac, "arp", "demo", at)
    if not d.is_self:
        d.add_evidence("ip", d.ip, "ping", "demo", at)
    if d.randomized_mac:
        d.add_evidence("vendor", "", "macbit", "demo", at)
    elif d.vendor:
        d.add_evidence("vendor", d.vendor, "oui", "demo", at)
    if d.hostname:
        d.add_evidence("name", d.hostname, d.name_source or "mdns", "demo", at)
    if d.vendor_class:
        d.add_evidence("vendor_class", d.vendor_class, "router", "demo", at)
    if d.open_ports:
        d.add_evidence("ports", d.open_ports, "tcp", "demo", at)
    if d.device_type != "unknown":
        d.add_evidence("type", d.device_type, "rules", d.type_reason, at)
    if d.is_gateway:
        d.add_evidence("role", "gateway", "route", "demo", at)
    if d.is_self:
        d.add_evidence("ip", d.ip, "self", "demo", at)
    if d.label:
        d.add_evidence("name", d.label, "label", "demo", at)


def demo_result(lang: str = "en", seed: int | None = None, with_bandwidth: bool = True, preset: str = "home") -> ScanResult:
    rnd = random.Random(seed)
    now = time.time()
    devices = []
    for ip, mac, host, ports, label, rx, tx in _DEMO:
        d = Device(ip=ip, mac=mac, hostname=host, open_ports=list(ports), label=_pick(label, lang), sources=["demo"])
        d.vendor = lookup_vendor(mac)
        d.randomized_mac = is_randomized(mac)
        d.vendor_class = _DEMO_VENDOR_CLASS.get(ip, "")
        d.is_gateway = ip.endswith(".1")
        d.is_self = ip.endswith(".10")
        d.device_type, d.type_reason, d.type_confidence = guess(d)
        d.name_source = "mdns" if host else ""
        d.first_seen = now - rnd.randint(3600, 86400 * 30)
        d.last_seen = now
        if ip.endswith(".66"):
            d.is_new = True
            d.first_seen = now - 90
        if ip.endswith(".77"):
            d.back_after_days = 12
        if with_bandwidth:
            jitter = 0.7 + rnd.random() * 0.6
            d.rx_bps = rx * 1_000_000 * jitter
            d.tx_bps = tx * 1_000_000 * jitter
        rtt = _DEMO_RTT.get(ip)
        if rtt is not None:
            d.rtt_ms = round(rtt * (0.8 + rnd.random() * 0.5), 1)
        if preset == "kos" and ip in _DEMO_ROOMS:
            d.room = room_name(_DEMO_ROOMS[ip], lang)
        _demo_evidence(d, now - rnd.randint(1, 40))
        if d.rtt_ms is not None:
            d.add_evidence("latency", f"{d.rtt_ms:g} ms", "ping", "demo", now - rnd.randint(1, 40))
        devices.append(d)
    return ScanResult(
        network="192.168.88.0/24",
        interface_ip="192.168.88.10",
        gateway="192.168.88.1",
        devices=devices,
        started_at=now,
        duration=4.2,
        lang=lang,
        bandwidth_source="demo" if with_bandwidth else "",
        bandwidth_seconds=3 if with_bandwidth else 0,
        demo=True,
        gone=[{"mac": "02:00:5e:00:00:99", "name": "Laptop Papa" if lang == "id" else "Dad's laptop"}],
    )


# Which demo devices are home at which hour (0-23), for the History view. Everything else is always on.
_AWAY = {
    "192.168.88.10": range(8, 17),  # laptop goes to the office
    "192.168.88.11": range(7, 15),
    "192.168.88.21": range(9, 12),
    "192.168.88.23": range(7, 14),  # school
    "192.168.88.77": range(0, 15),  # console only on in the evening
}


_SITES = {
    "en": ("Head office", "Bandung branch", "Warehouse"),
    "id": ("Kantor pusat", "Cabang Bandung", "Gudang"),
}


def demo_sites(lang: str = "en") -> tuple[str, ...]:
    return _SITES.get(lang, _SITES["en"])


def demo_db(lang: str = "en", hours: int = 24, step_minutes: int = 10, preset: str = "home"):
    """A day of made-up scans run through the real History code, so the History (and, for the office preset, Sites)
    views show what a monitor would record. Marked demo throughout. Returns an in-memory History."""
    from .history import Event, History

    rnd = random.Random(7)
    hist = History(":memory:")
    now = time.time()
    steps = max(1, hours * 60 // step_minutes)
    sites = demo_sites(lang) if preset == "office" else ("demo",)
    states: dict = {}
    for si, site in enumerate(sites):
        for i in range(steps, 0, -1):
            if si == 2 and i < 18:
                continue  # the warehouse agent stopped reporting three hours ago
            at = now - i * step_minutes * 60
            hour = time.localtime(at).tm_hour
            res = demo_result(lang, seed=i + 1000 * si, with_bandwidth=True, preset="home" if preset == "office" else preset)
            res.started_at = at
            keep = []
            for n, d in enumerate(res.devices):
                if si and n % (si + 1) and not d.is_gateway:
                    continue  # the branches are smaller
                if d.ip.endswith(".66") and i > 2:
                    continue  # the unknown device only just showed up
                if hour in _AWAY.get(d.ip, ()) or (d.ip.endswith(".41") and 3 <= hour < 4):
                    continue
                if d.is_gateway and (i in (51, 52) or (si == 1 and i in range(30, 36))):
                    continue
                if d.rtt_ms is not None and d.is_gateway and 19 <= hour < 21:
                    d.rtt_ms = round(d.rtt_ms * (6 + rnd.random() * 4), 1)  # an evening slowdown on the router
                keep.append(d)
            res.devices = keep
            if si:  # each branch has its own private network
                pre = f"10.{20 + si}.0."
                for d in res.devices:
                    d.ip = pre + d.ip.rsplit(".", 1)[1]
                res.network, res.interface_ip, res.gateway = pre + "0/24", pre + res.interface_ip.rsplit(".", 1)[1], pre + "1"
            hist.record_scan(site, res)
            if si == 0:
                _demo_sensor_round(hist, site, at, hour, lang, rnd, states)
        if si == 0:
            hist.add_event(Event("new", "de:ad:be:ef:66:66", "192.168.88.66", "", "", now - 2 * step_minutes * 60, site))
    return hist


def demo_sensors(lang: str = "en"):
    """Made-up sensors for --demo: what a [sensor:...] section would configure. Never checked over the network."""
    from .sensors import make

    en = lang == "en"
    return [
        make("Router web page" if en else "Halaman router", "http", "http://192.168.88.1/", warn_ms=300),
        make("Front camera" if en else "Kamera depan", "ping", "192.168.88.41", warn_ms=50, down_after=2),
        make("Printer" if en else "Printer", "tcp", "192.168.88.50", port=9100, warn_ms=100),
        make("Internet DNS" if en else "DNS internet", "dns", "example.com", server="1.1.1.1", warn_ms=80),
        make("Shop website" if en else "Website toko", "http", "https://example.com/", warn_ms=250),
    ]


_DEMO_SENSOR_MS = {"http://192.168.88.1/": 18.0, "192.168.88.41": 4.0, "192.168.88.50": 6.0, "example.com": 21.0,
                   "https://example.com/": 240.0}  # fmt: skip


def demo_check(hour_fn=lambda: time.localtime().tm_hour, rnd: random.Random | None = None):
    """A stand-in for sensors.run_check: made-up times, the camera off between 03:00 and 04:00 like in the demo scans,
    and the website slow in the evening. Never touches the network."""
    from .sensors import Check

    rnd = rnd or random.Random(5)

    def check(s) -> Check:
        hour = hour_fn()
        if s.target == "192.168.88.41" and 3 <= hour < 4:
            return Check(False, None, "no reply")
        base = _DEMO_SENSOR_MS.get(s.target, 20.0)
        if s.target.startswith("https://") and 19 <= hour < 21:
            base *= 2.2
        return Check(True, round(base * (0.8 + rnd.random() * 0.4), 1), "HTTP 200" if s.kind == "http" else "")

    return check


def _demo_sensor_round(hist, site: str, at: float, hour: int, lang: str, rnd: random.Random, states: dict) -> None:
    from .history import Event
    from .sensors import State, next_state, worth_alert

    check = demo_check(lambda: hour, rnd)
    rows = []
    for s in demo_sensors(lang):
        c = check(s)
        prev = states.get(s.name, State())
        new = next_state(s, prev, c, at)
        states[s.name] = new
        rows.append({"ts": at, "name": s.name, "kind": s.kind, "target": s.describe(), "status": new.status,
                     "latency_ms": new.latency_ms, "detail": new.detail, "fails": new.fails})  # fmt: skip
        if worth_alert(prev.status, new.status):
            detail = f"{prev.status}>{new.status}" + (f" {new.detail}" if new.detail else "")
            hist.add_event(Event("sensor", "", s.describe(), s.name, detail, at, site))
    hist.record_checks(site, rows, demo=True)


def demo_history(lang: str = "en", hours: int = 24, step_minutes: int = 10, preset: str = "home", site: str = "") -> dict:
    hist = demo_db(lang, hours, step_minutes, preset)
    out = hist.overview(time.time() - hours * 3600 - step_minutes * 30, site=site or None)  # half a step of slack
    hist.close()
    return out


def demo_switch(lang: str = "en") -> dict:
    """A made-up managed switch for ``wifiwho snmp --demo``: the shape ``snmp.read_switch`` returns, demo devices' MACs."""
    macs = {ip: mac for ip, mac, *_ in _DEMO}
    ports = [
        (2, ["192.168.88.10"]),
        (3, ["192.168.88.11", "192.168.88.21", "192.168.88.22", "192.168.88.23", "192.168.88.66"]),
        (5, ["192.168.88.50"]),
        (7, ["192.168.88.30", "192.168.88.31"]),
        (8, ["192.168.88.77"]),
        (12, ["192.168.88.41"]),
        (24, ["192.168.88.1", "192.168.88.40"]),
    ]
    return {
        "host": "192.168.88.2",
        "name": "SW-Lantai-1",
        "description": "Demo managed switch, 24 ports" if lang == "en" else "Switch demo, 24 port",
        "uptime_s": 19 * 86400 + 4 * 3600,
        "neighbours": [
            {"local_port": "Port 3", "name": "AP-Lantai-1", "port": "eth0", "chassis": "02:00:5e:10:00:03"},
            {"local_port": "Port 24", "name": "MikroTik-hAP", "port": "ether2", "chassis": macs["192.168.88.1"]},
        ],
        "ports": [{"port": p, "name": f"Port {p}", "macs": sorted(macs[ip] for ip in ips)} for p, ips in ports],
        "demo": True,
    }


def demo_topology(lang: str = "en") -> list[dict]:
    """Two made-up switches linked by LLDP for the Topology view in --demo: what ``topology.crawl`` would return."""
    macs = {ip: mac for ip, mac, *_ in _DEMO}
    first = demo_switch(lang)
    first["ok"] = True
    # Port 20 goes to the second floor's switch: it carries that switch's devices too.
    floor2 = ["192.168.88.30", "192.168.88.31"]
    first["ports"] = [p for p in first["ports"] if p["port"] != 7]
    first["ports"].append({"port": 20, "name": "Port 20", "macs": sorted(macs[ip] for ip in floor2)})
    first["neighbours"] = [
        *first["neighbours"],
        {"local_port": "Port 20", "name": "SW-Lantai-2", "port": "ge1", "chassis": "02:00:5e:10:00:22", "mgmt": "192.168.88.3"},
    ]
    second = {
        "host": "192.168.88.3",
        "name": "SW-Lantai-2",
        "description": "Demo managed switch, 8 ports" if lang == "en" else "Switch demo, 8 port",
        "uptime_s": 6 * 86400 + 11 * 3600,
        "neighbours": [
            {
                "local_port": "ge1",
                "name": "SW-Lantai-1",
                "port": "Port 20",
                "chassis": "02:00:5e:10:00:02",
                "mgmt": "192.168.88.2",
            }
        ],
        "ports": [
            {"port": 1, "name": "ge1", "macs": sorted([macs["192.168.88.1"], *(macs[ip] for ip in floor2)])},
            {"port": 4, "name": "ge4", "macs": [macs["192.168.88.30"]]},
            {"port": 6, "name": "ge6", "macs": [macs["192.168.88.31"]]},
        ],
        "demo": True,
        "ok": True,
    }
    return [first, second]


# Made-up live ping for --demo and screenshots: a typical spread for a home line, with the odd lost try.
_DEMO_PING = {
    "one.one.one.one": (9.0, 0.0),
    "dns.google": (14.0, 0.0),
    "www.microsoft.com": (23.0, 0.0),
    "dns.quad9.net": (11.0, 0.0),
    "doh.opendns.com": (27.0, 0.06),
    "aws.amazon.com": (31.0, 0.0),
    "www.akamai.com": (12.0, 0.0),
    "github.com": (34.0, 0.04),
}


def demo_probe(seed: int | None = None):
    """A stand-in for pingwatch.Prober: fake times around each service's base, never touches the network."""
    rnd = random.Random(seed)

    def probe(host: str) -> float | None:
        base, loss = _DEMO_PING.get(host, (20.0, 0.0))
        if rnd.random() < loss:
            return None
        spike = rnd.random() < 0.05
        return round(base * (0.85 + rnd.random() * 0.3) + (base * 1.5 if spike else 0.0), 2)

    return probe


def demo_pingwatch(seed: int = 11, prefill: int = 56):
    """A PingWatch with fake samples already in it, so the demo chart isn't empty. Marked demo for the dashboard."""
    from .pingwatch import PingWatch

    probe = demo_probe(seed)
    watch = PingWatch(probe=probe, demo=True)
    for t in watch.targets:
        for _ in range(prefill):
            watch.record(t.key, probe(t.host))
    return watch
