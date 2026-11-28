"""UPnP / SSDP discovery: the standard "who's there?" that TVs, speakers, consoles and routers answer.

One M-SEARCH to the local multicast group 239.255.255.250:1900 per scan, then (optionally) one HTTP GET for
each device's own description file to read its friendly name and model. Only answers from addresses inside
the scanned network are used, and a description is only fetched from the same address that answered.
Read-only: nothing is changed on any device. The description XML is read with plain regexes, not an XML
parser, so a hostile file can't do anything clever.
"""

from __future__ import annotations

import html
import ipaddress
import re
import socket
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import __version__

GROUP = ("239.255.255.250", 1900)
MAX_DESC_BYTES = 64 * 1024


@dataclass
class UpnpInfo:
    server: str = ""
    location: str = ""
    friendly_name: str = ""
    manufacturer: str = ""
    model: str = ""

    @property
    def model_text(self) -> str:
        return " ".join(p for p in (self.manufacturer, self.model) if p).strip()


def build_msearch(mx: int = 1) -> bytes:
    return (
        "M-SEARCH * HTTP/1.1\r\n"
        f"HOST: {GROUP[0]}:{GROUP[1]}\r\n"
        'MAN: "ssdp:discover"\r\n'
        f"MX: {mx}\r\n"
        "ST: ssdp:all\r\n"
        f"USER-AGENT: whos-on-my-wifi/{__version__}\r\n\r\n"
    ).encode("ascii")


def parse_response(data: bytes) -> dict[str, str]:
    """Headers of one SSDP answer, lower-cased keys. Empty dict if it isn't an SSDP answer."""
    text = data.decode("utf-8", "replace")
    lines = text.split("\r\n") if "\r\n" in text else text.split("\n")
    if not lines or not (lines[0].startswith("HTTP/1.1 200") or lines[0].startswith("NOTIFY")):
        return {}
    headers = {}
    for line in lines[1:]:
        key, sep, val = line.partition(":")
        if sep:
            headers[key.strip().lower()] = val.strip()
    return headers


def _tag(xml: str, name: str) -> str:
    m = re.search(rf"<(?:\w+:)?{name}>\s*([^<]{{1,120}}?)\s*</(?:\w+:)?{name}>", xml)
    return html.unescape(m.group(1)).strip() if m else ""


def parse_description(xml: str) -> tuple[str, str, str]:
    """(friendlyName, manufacturer, modelName) of the first <device> in a UPnP description."""
    return _tag(xml, "friendlyName"), _tag(xml, "manufacturer"), _tag(xml, "modelName")


def location_ok(location: str, ip: str) -> bool:
    """Only follow a description URL that points back at the device that answered, over plain http."""
    try:
        u = urllib.parse.urlparse(location)
        return u.scheme == "http" and u.hostname == ip
    except ValueError:
        return False


def fetch_description(location: str, timeout_s: float = 1.5) -> tuple[str, str, str]:
    if not location.startswith("http://"):
        return "", "", ""
    req = urllib.request.Request(location, headers={"User-Agent": f"whos-on-my-wifi/{__version__}"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:  # noqa: S310 - http on the local network only
            return parse_description(r.read(MAX_DESC_BYTES).decode("utf-8", "replace"))
    except Exception:
        return "", "", ""


def collect(answers: list[tuple[str, bytes]], network: ipaddress.IPv4Network) -> dict[str, UpnpInfo]:
    """Group raw (ip, datagram) answers by device. Pure, so it can be tested."""
    out: dict[str, UpnpInfo] = {}
    for ip, data in answers:
        try:
            if ipaddress.IPv4Address(ip) not in network:
                continue
        except ValueError:
            continue
        h = parse_response(data)
        if not h:
            continue
        info = out.setdefault(ip, UpnpInfo())
        info.server = info.server or h.get("server", "")[:120]
        loc = h.get("location", "")
        if not info.location and loc and location_ok(loc, ip):
            info.location = loc
    return out


def discover(network: ipaddress.IPv4Network, wait_s: float = 2.0, describe: bool = True) -> dict[str, UpnpInfo]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    answers: list[tuple[str, bytes]] = []
    try:
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)  # never leaves the local network
        s.settimeout(0.25)
        msg = build_msearch()
        s.sendto(msg, GROUP)
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                continue
            answers.append((addr[0], data))
    except OSError:
        pass
    finally:
        s.close()
    found = collect(answers, network)
    if describe:
        for info in found.values():
            if info.location:
                info.friendly_name, info.manufacturer, info.model = fetch_description(info.location)
    return found
