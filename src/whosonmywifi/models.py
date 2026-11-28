from __future__ import annotations

import time
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Optional


def safe_text(value: object, limit: int = 120) -> str:
    """Text that came from the network (device names, UPnP fields, router leases), made safe to print.

    Removes control and format characters, so a device can't send terminal escape codes or hide text with
    bidi overrides, collapses whitespace and caps the length.
    """
    s = "".join(" " if c.isspace() else c for c in str(value) if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(s.split())[:limit]


@dataclass
class Device:
    ip: str
    mac: str = ""
    vendor: str = ""
    hostname: str = ""
    open_ports: list[int] = field(default_factory=list)
    device_type: str = "unknown"
    type_reason: str = ""
    type_confidence: str = ""  # "high" | "medium" | "low" | "" (unknown): how sure the type guess is
    name_source: str = ""  # where the hostname came from: mdns | netbios | upnp | dns | router
    model: str = ""  # manufacturer + model the device reports about itself over UPnP, if any
    vendor_class: str = ""  # DHCP option 60 the device sent to the router ("android-dhcp-14", "MSFT 5.0"), if known
    ai_guess: str = ""
    label: str = ""  # user-given name from the "known devices" list
    room: str = ""  # kos preset: the room this device belongs to, set by the owner
    is_self: bool = False
    is_gateway: bool = False
    randomized_mac: bool = False
    first_seen: Optional[float] = None
    last_seen: Optional[float] = None
    is_new: bool = False
    back_after_days: Optional[int] = None  # set when a device shows up again after a long absence
    # Bandwidth: only filled from a router API. None means "unavailable".
    rx_bps: Optional[float] = None  # download rate (router -> device)
    tx_bps: Optional[float] = None  # upload rate (device -> router)
    rx_bytes: Optional[int] = None
    tx_bytes: Optional[int] = None
    # Round-trip time of this scan's ping, in ms. None when the device didn't answer ping (many phones don't).
    rtt_ms: Optional[float] = None
    sources: list[str] = field(default_factory=list)
    # Where each fact came from, so anyone can check it: [{"field", "value", "source", "detail", "at"}].
    # Sources: arp, ping, ssdp, router, mdns, netbios, upnp, dns, oui, macbit, rules, ai, tcp, self, route, label.
    evidence: list[dict] = field(default_factory=list)

    def add_evidence(self, fld: str, value, source: str, detail: str = "", at: float | None = None) -> None:
        value = safe_text(", ".join(str(v) for v in value) if isinstance(value, (list, tuple)) else value, 200)
        detail = safe_text(detail, 200)
        for e in self.evidence:
            if e["field"] == fld and e["source"] == source and e["value"] == value:
                return
        self.evidence.append({"field": fld, "value": value, "source": source, "detail": detail, "at": at or time.time()})

    @property
    def display_name(self) -> str:
        return self.label or self.hostname or ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["display_name"] = self.display_name
        return d


@dataclass
class ScanResult:
    network: str
    interface_ip: str
    gateway: str
    devices: list[Device]
    started_at: float
    duration: float
    lang: str = "en"
    bandwidth_source: str = ""  # "" means unavailable
    bandwidth_seconds: int = 0
    notes: list[str] = field(default_factory=list)
    demo: bool = False
    gone: list[dict] = field(default_factory=list)  # [{"mac", "name"}] online last scan, missing now

    def to_dict(self) -> dict:
        return {
            "network": self.network,
            "interface_ip": self.interface_ip,
            "gateway": self.gateway,
            "started_at": self.started_at,
            "duration": self.duration,
            "lang": self.lang,
            "bandwidth_source": self.bandwidth_source,
            "bandwidth_seconds": self.bandwidth_seconds,
            "notes": self.notes,
            "demo": self.demo,
            "gone": self.gone,
            "devices": [d.to_dict() for d in self.devices],
        }
