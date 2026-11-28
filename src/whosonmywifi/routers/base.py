from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class HostInfo:
    mac: str = ""
    hostname: str = ""
    name_from: str = ""  # "dhcp" (the device sent it) or "comment" (someone typed it on the router)
    vendor_class: str = ""  # DHCP option 60 the device sent, e.g. "android-dhcp-14" or "MSFT 5.0"
    rx_bps: float | None = None  # router -> device (download)
    tx_bps: float | None = None  # device -> router (upload)
    rx_bytes: int | None = None
    tx_bytes: int | None = None


@dataclass
class RouterData:
    hosts: dict[str, HostInfo] = field(default_factory=dict)  # keyed by IP
    bandwidth_source: str = ""  # e.g. "torch", "queue"; "" = no traffic data
    bandwidth_seconds: int = 0
    notes: list[str] = field(default_factory=list)


class RouterSource:
    """Base class for a router plugin.

    A plugin must be **read-only**: it may list leases, ARP entries and traffic
    counters, and must never change configuration, kick clients or log in to
    anything except the router the user pointed it at.
    """

    name = "base"

    def __init__(self, host: str, user: str = "", password: str = "", **options):
        self.host = host
        self.user = user
        self.password = password
        self.options = options

    def collect(self, sample_seconds: int = 3) -> RouterData:  # pragma: no cover - interface
        raise NotImplementedError


def _builtin() -> dict[str, Callable[..., RouterSource]]:
    from .mikrotik import MikroTikSource

    return {"mikrotik": MikroTikSource}


def available() -> dict[str, Callable[..., RouterSource]]:
    plugins = _builtin()
    try:
        from importlib.metadata import entry_points

        eps = entry_points()
        if hasattr(eps, "select"):
            group = eps.select(group="whosonmywifi.routers")
        else:  # Python 3.9: a dict of lists
            group = eps.get("whosonmywifi.routers", [])  # type: ignore[attr-defined,arg-type,unused-ignore]
        for ep in group:
            try:
                plugins.setdefault(ep.name, ep.load())
            except Exception as exc:  # a broken plugin must not break the tool
                print(f"[router plugin {ep.name} failed to load: {exc}]", file=sys.stderr)
    except Exception:
        pass
    return plugins


def get(name: str) -> Callable[..., RouterSource]:
    plugins = available()
    if name not in plugins:
        raise KeyError(f"unknown router plugin {name!r}; available: {', '.join(sorted(plugins))}")
    return plugins[name]
