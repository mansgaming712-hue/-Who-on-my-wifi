"""Topology for the dashboard: switches read over SNMP (read-only), linked by LLDP, with the devices on each port.

``crawl()`` reads the configured switches and, when allowed, the LLDP neighbours that announce a management address
inside the networks this site may look at (``[site] network``, this computer's network, or the /24 of a configured
switch). ``build()`` turns those readings and the latest scan into nodes and links for the Topology view.

Nothing is guessed. A neighbour that wasn't read is "unknown", a switch that didn't answer is "down", and a device
that sits in a switch's MAC table but wasn't in the last scan is "unknown", not "online".
"""

from __future__ import annotations

import ipaddress
import time
from typing import Callable, Iterable

from . import netinfo, snmp
from .models import safe_text

GROUP_AT = 6  # more devices than this behind one port are drawn as one "N devices" node
DEADLINE = 90.0  # seconds for one whole read, however many switches

Reader = Callable[[str], dict]


def allowed_networks(site_network: str = "", local_cidr: str = "", switches: Iterable[str] = ()) -> list[ipaddress.IPv4Network]:
    """The private networks LLDP may lead to: the site's network, this computer's, and each configured switch's /24."""
    nets: list[ipaddress.IPv4Network] = []
    for cidr in [site_network, local_cidr, *(f"{h}/24" for h in switches)]:
        if not cidr:
            continue
        try:
            net = ipaddress.IPv4Network(cidr, strict=False)
        except ValueError:
            continue
        if netinfo.is_home_range(net) and net not in nets:
            nets.append(net)
    return nets


def inside(ip: str, nets: list[ipaddress.IPv4Network]) -> bool:
    try:
        addr = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return any(addr in n for n in nets)


def _reason(exc: Exception) -> str:
    msg = str(exc)
    if msg.startswith("no answer"):
        return "noanswer"
    if "timed out" in msg:
        return "timeout"
    return "error"


def crawl(
    seeds: Iterable[str],
    read: Reader,
    nets: list[ipaddress.IPv4Network],
    follow: bool = True,
    max_switches: int = 16,
    deadline: float = DEADLINE,
    clock: Callable[[], float] = time.monotonic,
) -> list[dict]:
    """Read each configured switch, then (if ``follow``) the LLDP neighbours whose management address is in ``nets``.

    Returns one dict per switch: what ``snmp.read_switch`` returned plus ``ok: True``, or ``{"host", "ok": False,
    "error"}`` with error one of timeout, noanswer, error. Every address is checked again by snmp.check_host.
    """
    end = clock() + deadline
    queue: list[str] = []
    for host in seeds:
        try:
            queue.append(snmp.check_host(host))
        except snmp.SnmpError:
            continue
    seen: set[str] = set()
    out: list[dict] = []
    while queue and len(out) < max_switches:
        host = queue.pop(0)
        if host in seen:
            continue
        seen.add(host)
        if clock() > end:
            out.append({"host": host, "ok": False, "error": "timeout"})
            continue
        try:
            info = dict(read(host))
        except (snmp.SnmpError, OSError) as exc:
            out.append({"host": host, "ok": False, "error": _reason(exc)})
            continue
        info["ok"] = True
        out.append(info)
        if not follow:
            continue
        for n in info.get("neighbours", []):
            ip = n.get("mgmt", "")
            if ip and ip not in seen and ip not in queue and inside(ip, nets):
                try:
                    queue.append(snmp.check_host(ip))
                except snmp.SnmpError:
                    continue
    return out


# building the picture ----------------------------------------------------------------------------------------------
def _same(a: str, b: str) -> bool:
    return bool(a) and a.strip().lower() == b.strip().lower()


def build(switches: list[dict], result: dict | None, demo: bool = False) -> dict:
    """Nodes and links for the Topology view from ``crawl()`` output and the latest scan (``ScanResult.to_dict()``)."""
    devices = {d["mac"]: d for d in (result or {}).get("devices", []) if d.get("mac")}
    gateway = (result or {}).get("gateway", "")
    router = next((d for d in devices.values() if d.get("is_gateway") or (gateway and d.get("ip") == gateway)), None)
    nodes: dict[str, dict] = {}
    links: dict[frozenset, dict] = {}

    def node(nid: str, **fields) -> str:
        if nid not in nodes:
            nodes[nid] = {"id": nid, **fields}
        return nid

    def link(a: str, b: str, a_port: str = "", b_port: str = "", via: str = "lldp") -> None:
        key = frozenset((a, b))
        if a == b:
            return
        if key in links:
            ln = links[key]
            # The other end reports the same cable: fill in its port name.
            if ln["from"] == b and not ln["to_port"]:
                ln["to_port"] = a_port
            elif ln["from"] == a and not ln["from_port"]:
                ln["from_port"] = a_port
            return
        links[key] = {"from": a, "to": b, "from_port": a_port, "to_port": b_port, "via": via}

    def device_node(d: dict) -> str:
        status = "warn" if d.get("is_new") else "ok"
        return node(
            "dev:" + d["mac"],
            kind="device",
            label=d.get("label") or d.get("hostname") or d.get("vendor") or d.get("ip", ""),
            status=status,
            ip=d.get("ip", ""),
            mac=d["mac"],
            type=d.get("device_type", "unknown"),
        )

    if router is not None:
        node(
            "router",
            kind="router",
            label=router.get("label") or router.get("hostname") or "",
            status="ok",
            ip=router.get("ip", ""),
            mac=router.get("mac", ""),
            type="router",
        )
    elif gateway:
        node("router", kind="router", label="", status="unknown", ip=gateway, mac="", type="router")

    by_host = {s["host"]: s for s in switches}
    for s in switches:
        ok = bool(s.get("ok"))
        node(
            "sw:" + s["host"],
            kind="switch",
            label=s.get("name", ""),
            status="ok" if ok else "down",
            ip=s["host"],
            mac="",
            type="switch",
            detail={
                "description": s.get("description", ""),
                "uptime_s": s.get("uptime_s"),
                "ports": len(s.get("ports", [])),
                "neighbours": len(s.get("neighbours", [])),
                "error": s.get("error", ""),
            },
        )

    def target_of(n: dict) -> str:
        mgmt, name, chassis = n.get("mgmt", ""), n.get("name", ""), n.get("chassis", "")
        if mgmt in by_host:
            return "sw:" + mgmt
        for host, other in by_host.items():
            if other.get("ok") and _same(other.get("name", ""), name):
                return "sw:" + host
        if router is not None and (chassis == router.get("mac") or (mgmt and mgmt == router.get("ip"))):
            return "router"
        if chassis in devices:
            return device_node(devices[chassis])
        nid = "nb:" + (chassis or name or mgmt)
        return node(nid, kind="neighbour", label=name or chassis or mgmt, status="unknown", ip=mgmt, mac=chassis, type="ap")

    # Links between boxes, from LLDP. Remember which local ports lead where.
    port_target: dict[tuple[str, str], str] = {}
    for s in switches:
        if not s.get("ok"):
            continue
        sid = "sw:" + s["host"]
        for n in s.get("neighbours", []):
            tid = target_of(n)
            link(sid, tid, n.get("local_port", ""), n.get("port_desc") or n.get("port", ""))
            port_target[(sid, n.get("local_port", "").strip().lower())] = tid

    # Devices from each switch's MAC table. A device seen on several ports is placed where its port has the fewest
    # MACs (the edge port, not an uplink).
    best: dict[str, tuple[int, str, str]] = {}
    for s in switches:
        if not s.get("ok"):
            continue
        sid = "sw:" + s["host"]
        for p in s.get("ports", []):
            macs = p.get("macs", [])
            via_tid = port_target.get((sid, p.get("name", "").strip().lower()))
            if via_tid and nodes[via_tid]["kind"] == "switch":
                continue  # devices behind another switch are drawn at that switch
            parent = via_tid or sid
            for mac in macs:
                if router is not None and mac == router.get("mac"):
                    if via_tid is None:
                        link(sid, "router", p.get("name", ""), "", via="fdb")
                    continue
                if parent == "dev:" + mac:
                    continue
                cand = (len(macs), parent, p.get("name", "") if parent == sid else "")
                if mac not in best or cand[0] < best[mac][0]:
                    best[mac] = cand

    behind: dict[tuple[str, str], list[str]] = {}
    for mac, (_, parent, port) in sorted(best.items()):
        behind.setdefault((parent, port), []).append(mac)
    for (parent, port), macs in behind.items():
        if len(macs) > GROUP_AT:
            members = []
            status = "ok"
            for mac in macs:
                d = devices.get(mac)
                members.append(
                    {"mac": mac, "name": (d or {}).get("label") or (d or {}).get("hostname") or "", "ip": (d or {}).get("ip", "")}
                )
                if d is None:
                    status = "unknown" if status == "ok" else status
                elif d.get("is_new"):
                    status = "warn"
            gid = node(f"grp:{parent}:{port}", kind="group", label=str(len(macs)), status=status, ip="", mac="", type="unknown",
                       detail={"members": members})  # fmt: skip
            link(parent, gid, port, "", via="fdb")
            continue
        for mac in macs:
            d = devices.get(mac)
            if d is not None:
                did = device_node(d)
            else:
                did = node("dev:" + mac, kind="device", label="", status="unknown", ip="", mac=mac, type="unknown")
            link(parent, did, port, "", via="fdb")

    root = "router" if "router" in nodes else next((nid for nid in nodes if nid.startswith("sw:")), "")
    for nd in nodes.values():
        nd["label"] = safe_text(nd.get("label", ""), 60)
    return {
        "root": root,
        "nodes": list(nodes.values()),
        "links": list(links.values()),
        "switches": [
            {"host": s["host"], "name": safe_text(s.get("name", ""), 60), "ok": bool(s.get("ok")), "error": s.get("error", "")}
            for s in switches
        ],
        "demo": demo,
    }
