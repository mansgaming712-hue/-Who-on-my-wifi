"""Glue: discover -> enrich -> classify -> remember."""

from __future__ import annotations

import ipaddress
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import discover, mdns, netbios, netinfo, ssdp
from .classify import guess
from .models import Device, ScanResult
from .oui import is_randomized, lookup_vendor
from .routers.base import RouterData
from .store import Store


class NotHomeNetwork(Exception):
    pass


class NoNetwork(Exception):
    pass


@dataclass
class ScanOptions:
    ports: bool = True
    names: bool = True
    upnp: bool = True  # one SSDP M-SEARCH on the local network for names/models of TVs, speakers, consoles
    workers: int = 128
    ping_timeout: float = 1.0
    router: object | None = None  # a RouterSource
    router_sample: int = 3
    ai_provider: str | None = None
    ai_model: str | None = None
    lang: str = "en"
    notes: list[str] = field(default_factory=list)


def _enrich_one(dev: Device, opts: ScanOptions, upnp: dict[str, ssdp.UpnpInfo] | None = None) -> Device:
    info = (upnp or {}).get(dev.ip)
    if info is not None and not dev.model:
        dev.model = info.model_text
    if opts.names and not dev.hostname:
        # Most trustworthy first: names a device announces about itself, then whatever the local DNS says.
        lookups = [
            ("mdns", lambda: mdns.lookup(dev.ip)),
            ("netbios", lambda: netbios.lookup(dev.ip)),
            ("upnp", lambda: info.friendly_name if info else ""),
            ("dns", lambda: discover.reverse_dns(dev.ip)),
        ]
        for source, fn in lookups:
            name = fn()
            if name:
                dev.hostname, dev.name_source = name, source
                break
    if opts.ports and not dev.is_self:
        dev.open_ports = discover.open_ports(dev.ip)
    return dev


def merge_router(devices: dict[str, Device], rd: RouterData, network: ipaddress.IPv4Network) -> None:
    for ip, info in rd.hosts.items():
        try:
            if ipaddress.IPv4Address(ip) not in network:
                continue
        except ValueError:
            continue
        dev = devices.get(ip)
        if dev is None:
            if not info.mac:
                continue
            dev = devices[ip] = Device(ip=ip, mac=info.mac)
        dev.sources.append("router")
        if info.mac and not dev.mac:
            dev.mac = info.mac
        if info.hostname and not dev.hostname:
            dev.hostname, dev.name_source = info.hostname, "router"
        for attr in ("rx_bps", "tx_bps", "rx_bytes", "tx_bytes"):
            val = getattr(info, attr)
            if val is not None:
                setattr(dev, attr, val)


BACK_AFTER_DAYS = 3  # "back after N days" shows up when a device was away at least this long


def finalize(devices: list[Device], store: Store | None, network: str) -> list[dict]:
    """Classify, label and remember devices. Returns the devices that were online last scan but are missing now."""
    now = time.time()
    prev_scan = store.previous_scan(network) if store else None
    for d in devices:
        if d.mac:
            d.randomized_mac = is_randomized(d.mac)
            # A private MAC is made up by the phone itself, so it says nothing about the maker: never show a vendor for it.
            d.vendor = "" if d.randomized_mac else (d.vendor or lookup_vendor(d.mac))
        d.device_type, d.type_reason, d.type_confidence = guess(d)
        if d.is_self and d.device_type == "unknown":
            d.device_type, d.type_reason, d.type_confidence = "computer", "this computer", "high"
        if store and d.mac:
            d.label = store.label_for(d.mac)
            prev_last = store.last_seen(network, d.mac)
            first, is_new = store.mark_seen(network, d.mac, now)
            d.first_seen, d.last_seen, d.is_new = first, now, is_new
            if prev_last is not None and now - prev_last >= BACK_AFTER_DAYS * 86400:
                d.back_after_days = int((now - prev_last) // 86400)
    gone: list[dict] = []
    if store:
        if prev_scan is not None:
            present = {d.mac.lower() for d in devices if d.mac}
            for mac in sorted(store.seen_at(network, prev_scan)):
                if mac not in present:
                    gone.append({"mac": mac, "name": store.label_for(mac) or lookup_vendor(mac)})
        store.finish_scan(network, now)
        store.save()
    return gone


def sort_key(d: Device):
    return (not d.is_gateway, not d.is_self, tuple(int(x) for x in d.ip.split(".")))


def run_scan(opts: ScanOptions, store: Store | None = None, local: netinfo.LocalNet | None = None) -> ScanResult:
    started = time.time()
    local = local or netinfo.detect()
    if local is None:
        raise NoNetwork()
    if not netinfo.is_home_range(local.network):
        raise NotHomeNetwork(local.cidr)

    alive = discover.sweep(local.network, workers=opts.workers, timeout_s=opts.ping_timeout)
    arp = discover.read_arp_table()

    devices: dict[str, Device] = {}
    for ip, mac in arp.items():
        try:
            if ipaddress.IPv4Address(ip) in local.network:
                devices[ip] = Device(ip=ip, mac=mac, sources=["arp"])
        except ValueError:
            continue
    # A cached ARP entry alone isn't proof a device is still here: check the ones that didn't answer ping.
    for ip in discover.unconfirmed_neighbors({ip for ip in devices if ip not in alive}):
        devices.pop(ip, None)
    for ip in alive:
        devices.setdefault(ip, Device(ip=ip, sources=["ping"]))
        if "ping" not in devices[ip].sources:
            devices[ip].sources.append("ping")

    upnp: dict[str, ssdp.UpnpInfo] = {}
    if opts.upnp:
        upnp = ssdp.discover(local.network)
        for ip in upnp:
            dev = devices.setdefault(ip, Device(ip=ip))
            dev.sources.append("ssdp")

    self_dev = devices.setdefault(local.ip, Device(ip=local.ip))
    self_dev.is_self = True
    if local.gateway and local.gateway in devices:
        devices[local.gateway].is_gateway = True

    result_notes = list(opts.notes)
    bw_source, bw_secs = "", 0
    if opts.router is not None:
        try:
            rd = opts.router.collect(sample_seconds=opts.router_sample)  # type: ignore[attr-defined]
            merge_router(devices, rd, local.network)
            bw_source, bw_secs = rd.bandwidth_source, rd.bandwidth_seconds
            result_notes.extend(rd.notes)
        except Exception as exc:
            result_notes.append(f"router: {exc}")

    with ThreadPoolExecutor(max_workers=32) as pool:
        list(pool.map(lambda d: _enrich_one(d, opts, upnp), devices.values()))

    ordered = sorted(devices.values(), key=sort_key)
    gone = finalize(ordered, store, local.cidr)

    if opts.ai_provider:
        from . import ai

        try:
            ai.enrich(ordered, opts.ai_provider, opts.ai_model)
        except Exception as exc:
            result_notes.append(f"ai: {exc}")

    return ScanResult(
        network=local.cidr,
        interface_ip=local.ip,
        gateway=local.gateway,
        devices=ordered,
        started_at=started,
        duration=time.time() - started,
        lang=opts.lang,
        bandwidth_source=bw_source,
        bandwidth_seconds=bw_secs,
        notes=result_notes,
        gone=gone,
    )
