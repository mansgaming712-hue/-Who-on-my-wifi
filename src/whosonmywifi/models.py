from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional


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
    ai_guess: str = ""
    label: str = ""  # user-given name from the "known devices" list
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
    sources: list[str] = field(default_factory=list)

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
