"""Glue: discover -> enrich -> classify -> remember."""

from __future__ import annotations

import ipaddress
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import discover, mdns, netinfo
from .classify import classify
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
    workers: int = 128
    ping_timeout: float = 1.0
    router: object | None = None  # a RouterSource
    router_sample: int = 3
    ai_provider: str | None = None
    ai_model: str | None = None
    lang: str = "en"
    notes: list[str] = field(default_factory=list)


def _enrich_one(dev: Device, opts: ScanOptions) -> Device:
    if opts.names and not dev.hostname:
        dev.hostname = mdns.lookup(dev.ip) or discover.reverse_dns(dev.ip)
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
            dev.hostname = info.hostname
        for attr in ("rx_bps", "tx_bps", "rx_bytes", "tx_bytes"):
            val = getattr(info, attr)
            if val is not None:
                setattr(dev, attr, val)


def finalize(devices: list[Device], store: Store | None, network: str) -> None:
    now = time.time()
    for d in devices:
        if d.mac:
            d.vendor = d.vendor or lookup_vendor(d.mac)
            d.randomized_mac = is_randomized(d.mac)
        d.device_type, d.type_reason = classify(d)
        if d.is_self and d.device_type == "unknown":
            d.device_type, d.type_reason = "computer", "this computer"
        if store and d.mac:
            d.label = store.label_for(d.mac)
            first, is_new = store.mark_seen(network, d.mac, now)
            d.first_seen, d.last_seen, d.is_new = first, now, is_new
    if store:
        store.finish_scan(network, now)
        store.save()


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
    for ip in alive:
        devices.setdefault(ip, Device(ip=ip, sources=["ping"]))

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
        list(pool.map(lambda d: _enrich_one(d, opts), devices.values()))

    ordered = sorted(devices.values(), key=sort_key)
    finalize(ordered, store, local.cidr)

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
    )
